"""Verification và validation ba cơ chế bổ sung (diễn đàn 12/11): callback, pub/sub, stream."""
import unittest

from common.stats import mean_ci
from scenarios import mechanisms as m


class TestMechanisms(unittest.TestCase):
    def test_callback_server_matches_mm1(self):
        rows = [m.run_callback(0.8, 1.0, seed=s) for s in range(1, 6)]
        mean, half = mean_ci([r["W"] for r in rows])
        self.assertLessEqual(abs(mean - 5.0), half, f"W = {mean:.3f} ± {half:.3f}, lý thuyết 5")

    def test_pubsub_complete_ordered_and_delay(self):
        r = m.run_pubsub(n_subs=3, count=200, lam=0.5, net_delay=2.0)
        self.assertTrue(r["complete"])
        self.assertTrue(r["in_order"])
        self.assertAlmostEqual(r["delay_min"], 4.0, places=9)
        self.assertAlmostEqual(r["delay_max"], 4.0, places=9)
        self.assertEqual(r["forwarded"], 600)  # 3 subscriber x 200 tin

    def test_stream_link_bound_throughput(self):
        r = m.run_stream(n_msgs=1000, size=1000, bandwidth=100.0)
        self.assertAlmostEqual(r["throughput"], r["expected"], delta=0.01 * r["expected"])
        self.assertLessEqual(r["max_unacked"], r["bound"])

    def test_stream_backpressure_slow_reader(self):
        r = m.run_stream(n_msgs=2000, size=1000, bandwidth=100.0, mu_c=0.05)
        self.assertAlmostEqual(r["throughput"], 0.05, delta=0.05 * 0.05)
        # writer bị drain() chặn lại: số byte chưa xác nhận không vượt high-water + một tin
        self.assertLessEqual(r["max_unacked"], r["bound"])


if __name__ == "__main__":
    unittest.main()
