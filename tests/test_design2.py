"""Test cho design 2 factor (TN1, TN2): ca suy biến của 3 cơ chế, lỗi I/O err_p, t_s mới, u_core, chạy song song,
warm-up và ANOVA.

Ca suy biến (Bảng 15 của design):
    c2 = 0, w = 0          =>  EL (node) là M/M/1, VT (loom, 4 carrier) là M/M/4
    c = 0, threads = 8     =>  KT (py_nogil) là M/M/8 với thời gian phục vụ là w
Bảo toàn: đến = ok + error + timeout + reject + còn dở, có cả lỗi do err_p.
Đơn vị ms. Ca suy biến: 10 lần lặp (seed 201..210), giá trị lý thuyết phải nằm trong KTC 95% (phân phối t)
của trung bình qua các lần lặp, và nửa độ rộng KTC <= 5% trung bình (design bảng 15, mục 9.4).
"""
import csv
import json
import math
import os
import tempfile
import unittest

from common.stats import Tally, mean_ci
from models.queues.analytic import mmck
from scenarios.loadgen import run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, "experiments", "configs")


def avg(runtime, metrics, reps=4, seed0=201, **kw):
    kw.setdefault("horizon", 6000.0)
    kw.setdefault("warmup", 500.0)
    runs = [run(runtime, seed=seed0 + i, **kw) for i in range(reps)]
    return {m: mean_ci([r[m] for r in runs])[0] for m in metrics.split()}


REPS = 10            # số lần lặp của ca suy biến (design: m = 10)
MAX_REL_HW = 0.05    # nửa độ rộng KTC 95% <= 5% trung bình (tiêu chí dừng của design)


def replicate(runtime, reps=REPS, seed0=201, **kw):
    """Chạy `reps` lần với seed seed0, seed0+1, ...; trả danh sách dict kết quả."""
    kw.setdefault("horizon", 6000.0)
    kw.setdefault("warmup", 500.0)
    return [run(runtime, seed=seed0 + i, **kw) for i in range(reps)]


def assert_in_ci(test, runs, metric, ref, name, max_rel_hw=MAX_REL_HW):
    """Giá trị lý thuyết `ref` phải nằm trong KTC 95% (t) của trung bình `metric` qua các lần lặp."""
    m, h = mean_ci([r[metric] for r in runs])
    test.assertLessEqual(h, max_rel_hw * abs(m),
                         f"{name}: KTC 95% quá rộng ({m:.5f} ± {h:.5f}, > {max_rel_hw:.0%} trung bình)")
    test.assertLessEqual(abs(m - ref), h,
                         f"{name}: lý thuyết {ref:.5f} nằm ngoài KTC 95% {m:.5f} ± {h:.5f}")
    return m, h


def load_cfg(name):
    with open(os.path.join(CFG, name), encoding="utf-8") as f:
        return json.load(f)


class TestDegenerate(unittest.TestCase):
    NOIO = dict(io_mean=0.0, p_fs=0.0, p_db=0.0, post_frac=0.0, timeout=None)

    def test_el_is_mm1(self):
        lam = 0.7
        ref = mmck(lam, 1.0, 1, None)
        runs = replicate("node", lam=lam, cpu_mean=1.0, horizon=15000.0, **self.NOIO)
        assert_in_ci(self, runs, "ts_mean", ref["W"], "EL t_s = W của M/M/1")
        assert_in_ci(self, runs, "u_core", ref["U"] / 4, "EL u_core = U / 4")

    def test_vt_is_mm4(self):
        lam = 3.0
        ref = mmck(lam, 1.0, 4, None)
        runs = replicate("loom", lam=lam, cpu_mean=1.0, cores=4, db_pool=None, K=None, **self.NOIO)
        assert_in_ci(self, runs, "ts_mean", ref["W"], "VT t_s = W của M/M/4")
        assert_in_ci(self, runs, "u_core", ref["U"], "VT u_core = U của M/M/4")

    def test_kt_no_cpu_is_mm8_on_io(self):
        lam, w = 0.6, 10.0                  # rho = lam w / 8 = 0.75
        ref = mmck(lam, 1.0 / w, 8, None)
        runs = replicate("py_nogil", lam=lam, cpu_mean=0.0, io_mean=w, p_fs=0.0, p_db=0.0, post_frac=0.2,
                         timeout=None, threads=8, cores=4, quantum=None, horizon=15000.0)
        assert_in_ci(self, runs, "ts_mean", ref["W"], "KT t_s = W của M/M/8, phục vụ w")
        assert_in_ci(self, runs, "busy_threads", ref["busy"], "KT số thread bận = lam w")


class TestDesignMetrics(unittest.TestCase):
    KW = dict(cpu_mean=1.0, io_mean=10.0, p_fs=0.0, p_db=0.0, post_frac=0.2, horizon=3000.0, warmup=300.0)

    def test_err_p_zero_gives_no_error_and_ts_equals_latency(self):
        r = run("node", lam=0.4, seed=3, timeout=1000.0, **self.KW)
        self.assertEqual(r["errors"], 0)
        self.assertEqual(r["timeouts"], 0)
        self.assertAlmostEqual(r["ts_mean"], r["latency_mean"], places=9)

    def test_err_p_rate_and_full_service(self):
        lam, err_p = 0.5, 0.05
        r = avg("loom", "P_error ts_mean", reps=3, lam=lam, err_p=err_p, timeout=1000.0, db_pool=None, **self.KW)
        self.assertLessEqual(abs(r["P_error"] - err_p), 0.015, "tỉ lệ lỗi phải gần err_p")
        r0 = avg("loom", "ts_mean", reps=3, lam=lam, err_p=0.0, timeout=1000.0, db_pool=None, **self.KW)
        # request lỗi vẫn đi hết CPU, I/O, CPU và CRN giữ nguyên workload: t_s không đổi
        self.assertAlmostEqual(r["ts_mean"], r0["ts_mean"], places=9)

    def test_conservation_with_err_p(self):
        cases = [("node", dict(lam=1.5, timeout=50.0, K=50)),
                 ("py_nogil", dict(lam=0.7, timeout=100.0, threads=8, quantum=None, K=200)),
                 ("loom", dict(lam=3.0, timeout=1000.0, K=1000, db_pool=None))]
        for rt, extra in cases:
            with self.subTest(runtime=rt):
                r = run(rt, seed=5, err_p=0.01, **{**self.KW, **extra})
                self.assertEqual(r["arrivals"],
                                 r["ok"] + r["timeouts"] + r["rejects"] + r["errors"] + r["in_flight"])
                self.assertGreater(r["errors"], 0)

    def test_ts_counts_timed_out_but_finished(self):
        r = run("py_nogil", seed=7, lam=1.2, timeout=200.0, threads=8, quantum=None, K=1000, err_p=0.01,
                **self.KW)
        self.assertGreater(r["timeouts"], 0)
        self.assertGreater(r["ts_n"], r["ok"] + r["errors"], "t_s phải gồm cả response đến muộn sau timeout")
        self.assertGreater(r["ts_mean"], r["latency_mean"])
        self.assertGreater(r["ts_mean"], 200.0)

    def test_u_core_definitions(self):
        for rt, extra in [("node", {}), ("py_nogil", dict(threads=8, quantum=None)), ("loom", dict(db_pool=None))]:
            with self.subTest(runtime=rt):
                r = run(rt, seed=2, lam=0.5, **self.KW, **extra)
                cap = 1 if rt == "node" else 4
                self.assertAlmostEqual(r["u_core"], r["u_cpu"] * cap / 4, places=12)

    def test_series_bins(self):
        r = run("node", seed=1, lam=0.5, series_bin=500.0, **self.KW)
        bins = r["_series"]
        self.assertEqual(bins[0][0], 0.0)
        self.assertEqual(len(bins), 6)
        n_after = sum(n for b, _, n in bins if b >= 500.0)
        self.assertLessEqual(n_after, r["ts_n"])


class TestConfigs(unittest.TestCase):
    def test_tn_configs_follow_design(self):
        for name, lams, reps in [("tn1.json", [0.15, 0.58], 10),
                                 ("tn2.json", [0.4, 0.6, 0.7, 0.8, 0.9, 1.0, 1.2, 2.5, 3.8, 4.8], 10)]:
            with self.subTest(cfg=name):
                cfg = load_cfg(name)
                self.assertEqual(cfg["factors"]["runtime"], ["node", "py_nogil", "loom"])
                self.assertEqual(cfg["factors"]["lam"], lams)
                self.assertEqual(cfg["replications"], reps)
                fx = cfg["fixed"]
                for k, v in dict(cpu_mean=1.0, cpu_cv2=1.0, post_frac=0.2, io_mean=10.0, p_fs=0.0, p_db=0.0,
                                 err_p=0.01, timeout=1000.0, horizon=60000).items():
                    self.assertEqual(fx[k], v, k)
                rp = fx["runtime_params"]
                self.assertEqual(rp["py_nogil"]["threads"], 8)
                self.assertIsNone(rp["py_nogil"]["quantum"])
                for rt in ("node", "py_nogil", "loom"):
                    self.assertEqual(rp[rt]["K"], 1000)

    def test_kt_saturates_near_8_over_11(self):
        cfg = load_cfg("tn1.json")
        fx = {**cfg["fixed"], "horizon": 8000.0, "warmup": 1000.0}
        r = run("py_nogil", lam=1.2, seed=1, **fx)
        self.assertLessEqual(abs(r["busy_cpu"] - 8.0 / 11.0), 0.05, "KT bão hoà ở 8 / (c + w)")


class TestAnalysis(unittest.TestCase):
    def test_parallel_matrix_identical(self):
        from experiments.run_matrix import run_config
        cfg = load_cfg("tn1.json")
        cfg["fixed"] = {**cfg["fixed"], "horizon": 1500, "warmup": 200}
        cfg["replications"] = 2
        with tempfile.TemporaryDirectory() as d:
            p1 = run_config(cfg, os.path.join(d, "a.csv"), quiet=True, jobs=1)
            p2 = run_config(cfg, os.path.join(d, "b.csv"), quiet=True, jobs=2)
            rows = []
            for p in (p1, p2):
                with open(p, encoding="utf-8") as f:
                    rows.append([{k: v for k, v in r.items() if k != "run_wall_s"} for r in csv.DictReader(f)])
            self.assertEqual(rows[0], rows[1])
            self.assertTrue(os.path.exists(os.path.join(d, "a__series.csv")))
            from analysis.warmup import analyse
            wrows, l_all, _ = analyse([os.path.join(d, "a__series.csv")])
            self.assertEqual(len(wrows), 6)
            self.assertGreaterEqual(l_all, 0.0)

    def test_anova_known_effects(self):
        from analysis.anova import anova2
        # y = mu + alpha + beta + nhiễu đối xứng: không có tương tác, SSE biết trước
        alpha = {"node": 1.0, "py_nogil": 3.0, "loom": -4.0}
        beta = {0.15: -2.0, 0.58: 2.0}
        cells = {(m, l): [10 + a + b + e for e in (-0.5, 0.5)] for m, a in alpha.items() for l, b in beta.items()}
        res = anova2(cells)
        ss = {r["source"]: r["SS"] for r in res["rows"]}
        self.assertAlmostEqual(ss["M"], 2 * 2 * sum(a * a for a in alpha.values()), places=9)
        self.assertAlmostEqual(ss["lam"], 3 * 2 * 4.0 * 2, places=9)
        self.assertAlmostEqual(ss["M x lam"], 0.0, places=9)
        self.assertAlmostEqual(ss["error"], 12 * 0.25, places=9)
        self.assertAlmostEqual(sum(r["pct"] for r in res["rows"]), 100.0, places=9)

    def test_tally_std(self):
        t = Tally()
        for x in (1.0, 2.0, 3.0, 4.0):
            t.add(x)
        self.assertAlmostEqual(t.std(), math.sqrt(5.0 / 3.0), places=12)


if __name__ == "__main__":
    unittest.main()
