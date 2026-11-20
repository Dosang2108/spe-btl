"""Validation: mô phỏng phải khớp công thức giải tích ở các ca có lời giải chính xác (TV2, TV3).

Tiêu chí: sai số tương đối của trung bình qua các lần lặp <= 6% (hoặc sai số tuyệt đối nhỏ khi giá trị ~0).
Thời gian mô phỏng được chọn ngắn để test chạy nhanh; báo cáo chính thức dùng horizon dài hơn
(manage.py queue/network/channel với --reps 10 trở lên).
"""
import math
import unittest

from common.stats import mean_ci

TOL = 0.06


def close(test, sim, ref, name, tol=TOL, abs_tol=0.01):
    if math.isnan(ref):
        return
    err = abs(sim - ref)
    test.assertTrue(err <= max(tol * abs(ref), abs_tol), f"{name}: mô phỏng {sim:.5f} vs giải tích {ref:.5f}")


class TestQueues(unittest.TestCase):
    CASES = [
        ("mm1", 0.7, 1.0, None, None),
        ("mm1k", 0.9, 1.0, None, 5),
        ("mminf", 3.0, 1.0, None, None),
        ("mmnn", 3.0, 1.0, 4, None),
        ("mmc", 3.0, 1.0, 4, None),
        ("mmck", 3.0, 1.0, 4, 8),
    ]

    def test_six_models(self):
        from models.queues.run_queue import validate
        for model, lam, mu, c, K in self.CASES:
            with self.subTest(model=model):
                rows = validate(model, lam, mu, c=c, K=K, horizon=8000, warmup=500, reps=4, seed0=11)
                for r in rows:
                    close(self, r["sim_mean"], r["analytic"], f"{model}.{r['metric']}")

    def test_jackson_network(self):
        from models.network.jackson import analytic, default_network, simulate
        stations, P = default_network(0.2)
        ref = analytic(1.0, stations, P)
        runs = [simulate(1.0, stations, P, 8000, 500, 21 + i) for i in range(4)]
        close(self, mean_ci([r["T"] for r in runs])[0], ref["T"], "T toàn mạng", tol=0.08)
        for j in range(2):
            close(self, mean_ci([r["per"][j]["U"] for r in runs])[0], ref["per"][j]["U"], f"U trạm {j + 1}")


class TestScenarios(unittest.TestCase):
    def test_channel_vs_analytic(self):
        from scenarios.channel import analytic, run
        for mode in ("blocking", "nonblocking"):
            with self.subTest(mode=mode):
                ref = analytic(mode, 0.35, 1.0, 1.0, 3)
                runs = [run(mode, 0.35, 1.0, 1.0, 3, 8000, 500, 31 + i) for i in range(4)]
                for m in ("X", "latency_mean", "P_drop", "sender_holding", "receiver_util"):
                    close(self, mean_ci([r[m] for r in runs])[0], ref[m], f"{mode}.{m}", tol=0.08)

    def test_fanout_n1_all_mechanisms_identical_and_match_tandem(self):
        import asyncio
        from scenarios.fanout import MECHS, run
        mechs = [m for m in MECHS if m != "taskgroup" or hasattr(asyncio, "TaskGroup")]
        res = {m: run(m, n=1, lam=0.5, mu_s=1.0, mu_c=2.0, horizon=8000, warmup=500, seed=41) for m in mechs}
        base = res[mechs[0]]
        for m in mechs[1:]:
            self.assertEqual(res[m]["latency_mean"], base["latency_mean"], f"{m} khác {mechs[0]} khi N=1")
        runs = [run("gather", n=1, lam=0.5, mu_s=1.0, mu_c=2.0, horizon=8000, warmup=500, seed=41 + i)
                for i in range(4)]
        ref = 1 / (1.0 - 0.5) + 1 / (2.0 - 0.5)
        close(self, mean_ci([r["latency_mean"] for r in runs])[0], ref, "fanout N=1 latency", tol=0.08)


if __name__ == "__main__":
    unittest.main()
