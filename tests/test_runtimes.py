"""Verification và validation các mô hình runtime (models/runtimes) và client open-loop (scenarios/loadgen.py).

Validation: mỗi mô hình ở một ca suy biến phải khớp công thức giải tích (models/queues/analytic.py).
Verification: cùng seed cho kết quả giống hệt (giữa các cách khởi chạy, giữa các cơ chế khi calls=1,
giữa Bun 1 thread và Node.js); bảo toàn số request (đến = xong + còn dở); timeout và huỷ đúng logic.
Chia thời gian của kernel thread (quantum), chi phí tạo thread (spawn_cost) và nhu cầu CPU H2 (cpu_cv2):
mặc định phải giống hệt code cũ; ca suy biến khớp M/G/1 (Pollaczek-Khinchine), M/G/1-PS, M/M/c.
Đơn vị thời gian: ms. Horizon ngắn để test chạy nhanh; sai số cho phép 8%.
"""
import asyncio
import math
import unittest

from common.stats import mean_ci
from common.rng import Streams
from models.queues.analytic import mg1_sojourn, mmck
from models.runtimes.registry import BASELINES, COMPARED
from scenarios.loadgen import MECHS, LoadClient, run

TOL = 0.08
NOIO = dict(io_mean=0.0, p_fs=0.0, post_frac=0.0)


def close(test, sim, ref, name, tol=TOL, abs_tol=0.01):
    if math.isnan(ref):
        return
    test.assertLessEqual(abs(sim - ref), max(tol * abs(ref), abs_tol),
                         f"{name}: mô phỏng {sim:.5f} vs giải tích {ref:.5f}")


def avg(runtime, metrics, reps=4, seed0=101, **kw):
    """Chạy `reps` lần (seed khác nhau) một lần duy nhất, trả trung bình của từng metric."""
    kw.setdefault("horizon", 6000.0)
    kw.setdefault("warmup", 500.0)
    runs = [run(runtime, seed=seed0 + i, **kw) for i in range(reps)]
    return {m: mean_ci([r[m] for r in runs])[0] for m in metrics.split()}


def sim_part(res: dict) -> dict:
    return {k: v for k, v in res.items() if k != "wall_time"}


def same(test, a: dict, b: dict, what: str):
    a, b = sim_part(a), sim_part(b)
    test.assertEqual(a.keys(), b.keys(), what)
    for k in a:
        x, y = a[k], b[k]
        if isinstance(x, float) and math.isnan(x):
            test.assertTrue(isinstance(y, float) and math.isnan(y), f"{what}: {k}")
        else:
            test.assertEqual(x, y, f"{what}: {k}")


class TestEventLoop(unittest.TestCase):
    def test_node_no_io_is_mm1(self):
        lam = 0.7
        ref = mmck(lam, 1.0, 1, None)
        s = avg("node", "latency_mean u_cpu L_server", lam=lam, cpu_mean=1.0, **NOIO)
        close(self, s["latency_mean"], ref["W"], "node W")
        close(self, s["u_cpu"], ref["U"], "node U event loop")
        close(self, s["L_server"], ref["L"], "node L")

    def test_node_fs_only_is_mmc_on_libuv_pool(self):
        lam = 3.0  # cpu = 0, mọi I/O là fs => libuv pool là M/M/4
        ref = mmck(lam, 1.0, 4, None)
        s = avg("node", "latency_mean u_pool", lam=lam, cpu_mean=0.0, io_mean=1.0, p_fs=1.0,
                post_frac=0.0, pool_size=4, horizon=3000.0)
        close(self, s["latency_mean"], ref["W"], "libuv W")
        close(self, s["u_pool"], ref["U"], "libuv U")

    def test_node_network_io_is_delay_station(self):
        # cpu = 0, I/O mạng => M/M/inf: W = 1/mu, không có hàng chờ
        s = avg("node", "latency_mean", reps=3, lam=1.0, cpu_mean=0.0, io_mean=5.0, p_fs=0.0, p_db=0.5,
                horizon=3000.0)
        close(self, s["latency_mean"], 5.0, "M/M/inf W")

    def test_cluster_random_dispatch_is_n_mm1(self):
        lam, n = 1.2, 2
        ref = mmck(lam / n, 1.0, 1, None)
        s = avg("node_cluster", "latency_mean u_cpu", lam=lam, cpu_mean=1.0, **NOIO, workers=n, cores=n,
                dispatch="random")
        close(self, s["latency_mean"], ref["W"], "cluster W")
        close(self, s["u_cpu"], ref["U"], "cluster U")

    def test_cluster_rejects_more_workers_than_cores(self):
        with self.assertRaises(ValueError):
            run("node_cluster", lam=0.5, horizon=100, warmup=10, workers=8, cores=4)

    def test_asyncio_default_executor_is_mm8(self):
        lam = 5.0  # cpu = 0, mọi I/O là fs => default executor của asyncio (8 thread) là M/M/8
        ref = mmck(lam, 1.0, 8, None)
        s = avg("asyncio", "latency_mean u_pool", lam=lam, cpu_mean=0.0, io_mean=1.0, p_fs=1.0,
                post_frac=0.0, horizon=3000.0)
        close(self, s["latency_mean"], ref["W"], "asyncio executor W")
        close(self, s["u_pool"], ref["U"], "asyncio executor U")


class TestKernelThread(unittest.TestCase):
    CLIENT = "X latency_mean latency_p99 ok timeouts rejects errors arrivals"

    def test_bun_one_thread_matches_node(self):
        kw = dict(lam=0.8, cpu_mean=1.0, io_mean=10.0, p_fs=0.2, post_frac=0.3, timeout=200.0,
                  horizon=2000.0, warmup=200.0, seed=5, pool_size=4)
        node, bun = run("node", **kw), run("bun", threads=1, **kw)
        for k in self.CLIENT.split():
            self.assertEqual(node[k], bun[k], f"bun 1 thread phải trùng node: {k}")

    def test_bun_threads_share_one_core_is_mm1(self):
        lam = 0.7  # 4 thread, 1 core, không I/O: một core phục vụ, W như M/M/1
        ref = mmck(lam, 1.0, 1, None)
        s = avg("bun", "latency_mean u_cpu", lam=lam, cpu_mean=1.0, **NOIO, threads=4, cores=1)
        close(self, s["latency_mean"], ref["W"], "bun 1 core W")
        close(self, s["u_cpu"], ref["U"], "bun 1 core U")

    def test_bun_random_dispatch_unlimited_cores_is_n_mm1(self):
        lam, n = 1.2, 2
        ref = mmck(lam / n, 1.0, 1, None)
        s = avg("bun", "latency_mean u_loop", lam=lam, cpu_mean=1.0, **NOIO, threads=n, cores=None,
                dispatch="random")
        close(self, s["latency_mean"], ref["W"], "bun 2 thread W")
        close(self, s["u_loop"], ref["U"], "bun 2 thread U")

    def test_bun_allows_more_threads_than_cores(self):
        r = run("bun", lam=0.5, horizon=300.0, warmup=30.0, threads=8, cores=4)
        self.assertGreater(r["ok"], 0)

    def test_bun_cpu_scale_is_parameter(self):
        lam = 0.7  # 1 thread, cpu_scale = 0.5 => event loop là M/M/1 với mu = 2
        ref = mmck(lam, 2.0, 1, None)
        s = avg("bun", "latency_mean", lam=lam, cpu_mean=1.0, **NOIO, threads=1, cpu_scale=0.5)
        close(self, s["latency_mean"], ref["W"], "bun cpu_scale W")

    def test_python_nogil_threads_is_mmc(self):
        lam, c = 2.0, 3  # cores = None, không I/O => thread pool là M/M/3
        ref = mmck(lam, 1.0, c, None)
        s = avg("py_nogil", "latency_mean u_threads", lam=lam, cpu_mean=1.0, **NOIO, threads=c, cores=None)
        close(self, s["latency_mean"], ref["W"], "py_nogil W")
        close(self, s["u_threads"], ref["U"], "py_nogil U")

    def test_python_nogil_thread_per_request_is_mmc_on_cores(self):
        lam, cores = 1.4, 2  # mỗi request một thread, không I/O => CPU là M/M/2
        ref = mmck(lam, 1.0, cores, None)
        s = avg("py_nogil", "latency_mean u_cpu", lam=lam, cpu_mean=1.0, **NOIO, cores=cores)
        close(self, s["latency_mean"], ref["W"], "py_nogil per-request W")
        close(self, s["u_cpu"], ref["U"], "py_nogil per-request U")

    def test_python_gil_serialises_cpu_mm1(self):
        lam = 0.7  # có GIL, không I/O => mọi thread xếp hàng ở GIL: M/M/1 dù có nhiều thread và 4 core
        ref = mmck(lam, 1.0, 1, None)
        s = avg("py_gil", "latency_mean u_cpu", lam=lam, cpu_mean=1.0, **NOIO)
        close(self, s["latency_mean"], ref["W"], "py_gil W")
        close(self, s["u_cpu"], ref["U"], "py_gil U")

    def test_python_blocking_io_holds_thread_not_gil(self):
        lam, c = 1.5, 2  # cpu = 0, I/O mạng: thread bị giữ trong lúc chờ => M/M/2 trên thread, GIL rảnh
        ref = mmck(lam, 1.0, c, None)
        s = avg("py_gil", "latency_mean u_threads u_cpu", lam=lam, cpu_mean=0.0, io_mean=1.0, p_fs=0.0,
                p_db=0.0, threads=c)
        close(self, s["latency_mean"], ref["W"], "py_gil blocking I/O W")
        close(self, s["u_threads"], ref["U"], "py_gil blocking I/O U")
        self.assertEqual(s["u_cpu"], 0.0)

    def test_gil_with_loop_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            run("bun", lam=0.5, horizon=100, warmup=10, gil=True)


class TestSpring(unittest.TestCase):
    def test_spring_low_load_is_mmc(self):
        lam, c = 2.0, 3  # cores=None, không I/O => Tomcat thread pool là M/M/3
        ref = mmck(lam, 1.0, c, None)
        s = avg("spring", "latency_mean u_threads Lq_threads", lam=lam, cpu_mean=1.0, **NOIO, threads=c,
                cores=None, db_pool=None, K=None)
        close(self, s["latency_mean"], ref["W"], "spring W")
        close(self, s["u_threads"], ref["U"], "spring U")
        close(self, s["Lq_threads"], ref["Lq"], "spring Lq", tol=0.12)

    def test_spring_finite_capacity_is_mmck(self):
        lam, c, K = 2.0, 2, 4
        ref = mmck(lam, 1.0, c, K)
        s = avg("spring", "P_reject L_server", lam=lam, cpu_mean=1.0, **NOIO, threads=c, cores=None,
                db_pool=None, K=K)
        close(self, s["P_reject"], ref["P_block"], "spring P_block")
        close(self, s["L_server"], ref["L"], "spring L")

    def test_spring_hikari_timeout_gives_errors(self):
        r = run("spring", lam=0.5, cpu_mean=0.1, io_mean=10.0, p_fs=0.0, p_db=1.0, horizon=2000.0,
                warmup=200.0, seed=3, threads=50, cores=None, db_pool=1, db_timeout=5.0)
        self.assertGreater(r["errors"], 0)
        self.assertGreater(r["db_timeouts"], 0)
        self.assertLessEqual(r["u_db"], 1.0 + 1e-9)

    def test_spring_cpu_scale_is_parameter(self):
        lam, c = 2.0, 2  # cpu_scale = 0.5, không I/O => Tomcat thread pool là M/M/2 với mu = 2
        ref = mmck(lam, 2.0, c, None)
        s = avg("spring", "latency_mean u_threads", lam=lam, cpu_mean=1.0, **NOIO, threads=c, cores=None,
                db_pool=None, K=None, cpu_scale=0.5)
        close(self, s["latency_mean"], ref["W"], "spring cpu_scale W")
        close(self, s["u_threads"], ref["U"], "spring cpu_scale U")

class TestVirtualThread(unittest.TestCase):
    def test_loom_no_io_is_mmc_on_carriers(self):
        lam, cores = 1.4, 2
        ref = mmck(lam, 1.0, cores, None)
        s = avg("loom", "latency_mean u_cpu", lam=lam, cpu_mean=1.0, **NOIO, cores=cores, db_pool=None, K=None)
        close(self, s["latency_mean"], ref["W"], "loom W")
        close(self, s["u_cpu"], ref["U"], "loom U carrier")

    def test_loom_io_does_not_hold_carrier(self):
        # cpu = 0: không pin thì carrier không bị dùng và W = E[io] (trạm trễ)
        kw = dict(lam=1.5, cpu_mean=0.0, io_mean=1.0, p_fs=0.0, p_db=0.0, cores=2, db_pool=None, K=None)
        s = avg("loom", "latency_mean u_cpu", reps=3, horizon=3000.0, **kw)
        close(self, s["latency_mean"], 1.0, "loom unpinned W")
        self.assertEqual(s["u_cpu"], 0.0)

    def test_loom_full_pinning_jdk21_is_mmc_on_carriers(self):
        lam, cores = 1.5, 2  # p_pin = 1: carrier bị giữ cả lúc chờ I/O => M/M/2 với phục vụ = io
        ref = mmck(lam, 1.0, cores, None)
        s = avg("loom", "latency_mean u_cpu", lam=lam, cpu_mean=0.0, io_mean=1.0, p_fs=0.0, p_db=0.0,
                cores=cores, db_pool=None, K=None, p_pin=1.0, jdk=21)
        close(self, s["latency_mean"], ref["W"], "loom pinned W")
        close(self, s["u_cpu"], ref["U"], "loom pinned U")

    def test_loom_jdk24_has_no_pinning(self):
        kw = dict(lam=1.0, cpu_mean=0.5, io_mean=2.0, p_db=0.5, horizon=1500.0, warmup=100.0, seed=9,
                  cores=2)
        r24 = run("loom", p_pin=1.0, jdk=24, **kw)
        r0 = run("loom", p_pin=0.0, jdk=21, **kw)
        self.assertEqual(r24["pinned"], 0)
        same(self, r24, r0, "JDK 24 (JEP 491) phải như không pin")

    def test_loom_cpu_scale_is_parameter(self):
        lam, cores = 2.0, 2  # cpu_scale = 0.5, không I/O => M/M/2 trên carrier với mu = 2
        ref = mmck(lam, 2.0, cores, None)
        s = avg("loom", "latency_mean u_cpu", lam=lam, cpu_mean=1.0, **NOIO, cores=cores, db_pool=None, K=None,
                cpu_scale=0.5)
        close(self, s["latency_mean"], ref["W"], "loom cpu_scale W")
        close(self, s["u_cpu"], ref["U"], "loom cpu_scale U")

    def test_loom_io_scale_is_parameter(self):
        # cpu = 0, I/O mạng không giữ carrier => W = io_scale * E[io]
        kw = dict(lam=1.5, cpu_mean=0.0, io_mean=1.0, p_fs=0.0, p_db=0.0, cores=2, db_pool=None, K=None)
        s = avg("loom", "latency_mean", reps=3, horizon=3000.0, io_scale=2.0, **kw)
        close(self, s["latency_mean"], 2.0, "loom io_scale W")

    def test_java_scales_default_is_unchanged(self):
        # io_scale, cpu_scale = 1.0 phải cho kết quả GIỐNG HỆT khi không truyền (mặc định)
        kw = dict(lam=1.0, cpu_mean=0.5, io_mean=2.0, p_db=0.5, horizon=1500.0, warmup=100.0, seed=9, cores=2)
        for rt in ("loom", "spring"):
            same(self, run(rt, cpu_scale=1.0, io_scale=1.0, **kw), run(rt, **kw), f"{rt} scale = 1")

    def test_java_scales_must_be_positive(self):
        for rt in ("loom", "spring"):
            with self.assertRaises(ValueError):
                run(rt, lam=0.5, horizon=100, warmup=10, cpu_scale=0.0)


class TestTimeSharing(unittest.TestCase):
    """Round-robin lượng tử `quantum` ở trạm CPU của kernel thread, và nhu cầu CPU H2 `cpu_cv2`."""
    KW = dict(lam=1.0, cpu_mean=1.0, io_mean=5.0, p_fs=0.1, p_db=0.5, post_frac=0.2, horizon=1500.0,
              warmup=100.0, seed=9)

    def test_quantum_none_or_huge_is_identical(self):
        # quantum lớn hơn mọi nhu cầu => mỗi lượt CPU là acquire, sleep, release: đúng như use(): giống hệt FIFO
        for rt in ("py_nogil", "py_gil", "spring"):
            kw = dict(self.KW, cores=2) if rt == "spring" else self.KW
            base = run(rt, **kw)
            same(self, base, run(rt, quantum=None, **kw), f"{rt}: quantum=None")
            same(self, base, run(rt, quantum=1e9, **kw), f"{rt}: quantum=1e9")

    def test_cpu_cv2_one_is_identical(self):
        for rt in ("node", "loom"):
            same(self, run(rt, cpu_cv2=1.0, **self.KW), run(rt, **self.KW), f"{rt}: cpu_cv2=1")

    def test_h2_demand_moments(self):
        # H2 cân bằng: E[S] = m, E[S^2] = (1 + cv2) m^2 => cv2 đúng bằng tham số. Không cần event loop.
        cl = LoadClient(0.5, 1.0, 0.0, 0.0, 1.0, 0.0, None, 1, "gather", Streams(1), 0.0, cpu_cv2=4.0)
        xs = [cl._demand()["cpu_pre"] for _ in range(200000)]
        m = sum(xs) / len(xs)
        c2 = sum((x - m) ** 2 for x in xs) / len(xs) / (m * m)
        close(self, m, 1.0, "H2 trung bình", tol=0.02)
        close(self, c2, 4.0, "H2 cv2", tol=0.05)

    def test_fifo_hyperexp_is_mg1_pk(self):
        # node, không I/O, CPU H2 (cv2 = 4): event loop là M/G/1 FCFS; E[S^2] = (1 + cv2) E[S]^2 = 5
        s = avg("node", "latency_mean", reps=6, horizon=10000.0, lam=0.5, cpu_mean=1.0, cpu_cv2=4.0, **NOIO)
        close(self, s["latency_mean"], mg1_sojourn(0.5, 1.0, 5.0), "node H2 W (P-K)")

    def test_gil_round_robin_is_mg1_ps(self):
        # GIL là 1 server; RR với lượng tử nhỏ => M/G/1-PS: W = E[S] / (1 - rho) = 2, không phụ thuộc phân phối
        kw = dict(lam=0.5, cpu_mean=1.0, cpu_cv2=4.0, reps=4, horizon=6000.0, **NOIO)
        rr = avg("py_gil", "latency_mean u_cpu", quantum=0.1, **kw)
        fifo = avg("py_gil", "latency_mean", quantum=None, **kw)
        close(self, rr["latency_mean"], 1.0 / (1.0 - 0.5), "py_gil RR W (PS)")
        close(self, rr["u_cpu"], 0.5, "py_gil RR U")
        self.assertLess(rr["latency_mean"], fifo["latency_mean"] - 0.5, "RR phải tốt hơn FIFO khi CPU H2")

    def test_round_robin_exponential_keeps_mmc_mean(self):
        # phục vụ mũ: RR và FIFO có cùng quá trình sinh-tử => L, W, U như M/M/2
        ref = mmck(1.4, 1.0, 2, None)
        s = avg("py_nogil", "latency_mean u_cpu", lam=1.4, cpu_mean=1.0, cores=2, quantum=0.25, **NOIO)
        close(self, s["latency_mean"], ref["W"], "py_nogil RR W")
        close(self, s["u_cpu"], ref["U"], "py_nogil RR U")

    def test_round_robin_single_server_conserves_work(self):
        # 1 server: công việc còn lại theo thời gian như nhau với mọi kỷ luật bảo toàn công việc => u_cpu bằng nhau
        kw = dict(lam=0.5, cpu_mean=1.0, cpu_cv2=4.0, horizon=3000.0, warmup=300.0, seed=3, **NOIO)
        rr, fifo = run("py_gil", quantum=0.3, **kw), run("py_gil", quantum=None, **kw)
        self.assertLessEqual(abs(rr["u_cpu"] - fifo["u_cpu"]), 1e-9)
        self.assertEqual(rr["arrivals"], fifo["arrivals"])
        self.assertNotEqual(rr["latency_mean"], fifo["latency_mean"])

    def test_quantum_without_core_limit_is_noop(self):
        # cores=None: trạm CPU vô hạn, quantum không có tác dụng
        kw = dict(lam=2.0, threads=3, cores=None, db_pool=None, K=None, horizon=1500.0, warmup=100.0, seed=9,
                  **NOIO)
        same(self, run("spring", quantum=0.1, **kw), run("spring", **kw), "spring cores=None: quantum")

    def test_quantum_validation(self):
        kw = dict(lam=0.5, horizon=100, warmup=10)
        for rt in ("py_nogil", "spring"):
            for q in (0, -1):
                with self.assertRaises(ValueError):
                    run(rt, quantum=q, **kw)
        with self.assertRaises(ValueError):
            run("bun", quantum=2.25, **kw)          # Bun chạy callback tới khi xong
        for rt in ("loom", "node"):
            with self.assertRaises(TypeError):
                run(rt, quantum=1.0, **kw)          # không có tham số này
        with self.assertRaises(ValueError):
            run("node", cpu_cv2=0.5, **kw)


class TestKernelThreadCost(unittest.TestCase):
    """spawn_cost: chi phí tạo thread khi mỗi request một thread mới, cộng vào lượt CPU đầu."""

    def test_spawn_cost_zero_is_identical(self):
        for rt in ("py_nogil", "py_gil"):
            same(self, run(rt, spawn_cost=0.0, **TestTimeSharing.KW), run(rt, **TestTimeSharing.KW),
                 f"{rt}: spawn_cost=0")

    def test_spawn_cost_gil_is_mg1(self):
        # GIL phục vụ S + s, S ~ Exp(1), s = 0.2: E[S+s] = E[S] + s = 1.2; E[(S+s)^2] = E[S^2] + 2 s E[S] + s^2
        # = 2 + 0.4 + 0.04 = 2.44 => W theo P-K; u_cpu = lam (1 + s) = 0.6
        s = avg("py_gil", "latency_mean u_cpu", reps=6, horizon=10000.0, lam=0.5, cpu_mean=1.0, spawn_cost=0.2,
                **NOIO)
        close(self, s["latency_mean"], mg1_sojourn(0.5, 1.2, 2.0 + 2 * 0.2 * 1.0 + 0.2 ** 2), "py_gil spawn W")
        close(self, s["u_cpu"], 0.5 * 1.2, "py_gil spawn U")

    def test_spawn_cost_validation(self):
        kw = dict(lam=0.5, horizon=100, warmup=10)
        with self.assertRaises(ValueError):
            run("py_nogil", spawn_cost=-0.1, **kw)
        with self.assertRaises(ValueError):
            run("py_nogil", spawn_cost=0.1, threads=4, **kw)    # thread pool dùng lại thread
        with self.assertRaises(ValueError):
            run("bun", spawn_cost=0.1, **kw)
        for rt in ("spring", "loom", "node"):
            with self.assertRaises(TypeError):
                run(rt, spawn_cost=0.1, **kw)


class TestMessageQueue(unittest.TestCase):
    def test_message_queue_is_mm1k(self):
        lam, K = 0.9, 3
        ref = mmck(lam, 1.0, 1, K)
        s = avg("mq", "P_reject L_server u_cpu", lam=lam, cpu_mean=1.0, **NOIO, consumers=1, K=K)
        close(self, s["P_reject"], ref["P_block"], "mq P_block")
        close(self, s["L_server"], ref["L"], "mq L")
        close(self, s["u_cpu"], ref["U"], "mq U")


class TestClientAndLaunchers(unittest.TestCase):
    KW = dict(lam=0.6, cpu_mean=1.0, io_mean=10.0, p_fs=0.1, p_db=0.5, post_frac=0.2, timeout=60.0,
              horizon=1000.0, warmup=100.0, seed=13)

    @unittest.skipUnless(hasattr(asyncio, "Runner"), "asyncio.Runner cần Python >= 3.11")
    def test_launchers_give_identical_results(self):
        for rt in COMPARED + BASELINES:
            with self.subTest(runtime=rt):
                base = run(rt, launcher="run", **self.KW)
                same(self, base, run(rt, launcher="runner", **self.KW), f"{rt}: asyncio.Runner")
                same(self, base, run(rt, launcher="custom", **self.KW), f"{rt}: new_event_loop")

    def test_single_call_all_mechanisms_identical(self):
        mechs = [m for m in MECHS if m != "taskgroup" or hasattr(asyncio, "TaskGroup")]
        base = run("node", mech=mechs[0], **self.KW)
        for m in mechs[1:]:
            same(self, base, run("node", mech=m, **self.KW), f"calls=1: {m} khác {mechs[0]}")

    @unittest.skipUnless(hasattr(asyncio, "TaskGroup"), "cần Python >= 3.11")
    def test_taskgroup_cancels_sibling_calls(self):
        # 3 lời gọi con, server chỉ chứa K = 2: lời gọi thứ ba bị từ chối NGAY trong khi hai lời gọi kia
        # còn đang được phục vụ => TaskGroup huỷ hai lời gọi đó; gather thì chờ đủ cả ba.
        kw = dict(self.KW, lam=0.1, calls=3, timeout=None, threads=1, K=2, cores=None, db_pool=None)
        tg = run("spring", mech="taskgroup", **kw)
        ga = run("spring", mech="gather", **kw)
        self.assertGreater(tg["rejects"], 0)
        self.assertGreater(tg["cancelled_calls"], 0, "TaskGroup phải huỷ lời gọi anh em khi một lời gọi lỗi")
        self.assertEqual(ga["cancelled_calls"], 0, "gather(return_exceptions=True) không huỷ")

    def test_conservation_under_overload(self):
        # đến (sau warm-up) = ok + timeout + reject + error + còn dở lúc kết thúc
        cases = [("node", dict(lam=1.5, timeout=50.0)),
                 ("spring", dict(lam=1.5, timeout=50.0, threads=4, K=8, db_pool=2, db_timeout=5.0))]
        for rt, extra in cases:
            with self.subTest(runtime=rt):
                r = run(rt, **{**self.KW, **extra})
                self.assertEqual(r["arrivals"],
                                 r["ok"] + r["timeouts"] + r["rejects"] + r["errors"] + r["in_flight"])
                self.assertGreater(r["timeouts"] + r["rejects"] + r["errors"], 0)

    def test_timeout_uses_simulated_time(self):
        # lời gọi ok luôn về trước hẹn giờ: độ trễ của request ok không vượt timeout (ms mô phỏng)
        r = run("node", **{**self.KW, "lam": 0.6, "timeout": 20.0})
        self.assertGreater(r["timeouts"], 0)
        self.assertGreater(r["ok"], 0)
        self.assertLessEqual(r["latency_p99"], 20.0)


if __name__ == "__main__":
    unittest.main()
