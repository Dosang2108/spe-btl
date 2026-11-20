"""Verification lớp non-blocking sim/nbloop.py (TV1): các yêu cầu mục 5.1 của đề."""
import asyncio
import time
import unittest

from sim.nbloop import NBEventLoop, NBProcess, SimResource, SimTimeout


def _run(*lps, end=100.0):
    loop = NBEventLoop(end_time=end)
    loop.add(*lps)
    loop.run()
    return loop


class TestNonBlocking(unittest.TestCase):
    def test_no_lost_wakeup(self):
        class A(NBProcess):
            async def coroutine_run(self):
                self.send(2, "PING", "x")  # đến lúc t=0, B chưa chờ

        class B(NBProcess):
            async def coroutine_run(self):
                await self.sleep(3.0)
                ev = await self.recv("PING")
                self.got = (self.now, ev.payload)

        b = B(2)
        _run(A(1), b)
        self.assertEqual(b.got, (3.0, "x"))

    def test_single_delivery_fifo(self):
        class A(NBProcess):
            async def coroutine_run(self):
                for i in range(3):
                    self.send(2, "M", i, delay=1.0)

        class B(NBProcess):
            async def coroutine_run(self):
                self.got = [(await self.recv("M")).payload for _ in range(3)]
                try:
                    await self.recv("M", timeout=5.0)
                    self.extra = True
                except SimTimeout:
                    self.extra = False

        b = B(2)
        _run(A(1), b)
        self.assertEqual(b.got, [0, 1, 2], "đúng thứ tự gửi")
        self.assertFalse(b.extra, "không có tin nào bị giao lần hai")

    def test_timeout_in_simulated_time(self):
        class B(NBProcess):
            async def coroutine_run(self):
                t0 = time.perf_counter()
                try:
                    await self.recv("NEVER", timeout=1000.0)  # 1000 đơn vị mô phỏng
                except SimTimeout:
                    self.at = self.now
                self.real = time.perf_counter() - t0

        b = B(1)
        _run(b, end=5000.0)
        self.assertEqual(b.at, 1000.0)
        self.assertLess(b.real, 1.0, "timeout không phụ thuộc đồng hồ thật")

    def test_reply_before_timeout_cancels_timer(self):
        class S(NBProcess):
            async def coroutine_run(self):
                ev = await self.recv("REQ")
                await self.sleep(2.0)
                self.send(ev.sender_id, "REP", "ok")

        class C(NBProcess):
            async def coroutine_run(self):
                self.send(1, "REQ")
                self.r = (await self.recv("REP", timeout=5.0)).payload
                await self.sleep(10.0)  # vượt qua thời điểm hẹn giờ cũ
                self.after = self.now

        c = C(2)
        _run(S(1), c)
        self.assertEqual(c.r, "ok")
        self.assertEqual(c.after, 12.0)
        self.assertEqual(c.timeouts_fired, 0)

    def test_gather_and_taskgroup_children(self):
        class P(NBProcess):
            async def coroutine_run(self):
                async def work(d):
                    await self.sleep(d)
                    return self.now
                self.g = await asyncio.gather(work(3), work(1), work(2))
                self.t_end = self.now

        p = P(1)
        _run(p)
        self.assertEqual(p.g, [3.0, 1.0, 2.0], "gather trả theo thứ tự truyền vào")
        self.assertEqual(p.t_end, 3.0, "chờ tác vụ chậm nhất")

    @unittest.skipUnless(hasattr(asyncio, "TaskGroup"), "cần Python >= 3.11")
    def test_taskgroup_cancels_siblings(self):
        class P(NBProcess):
            async def coroutine_run(self):
                async def slow():
                    await self.sleep(10.0)

                async def fail():
                    await self.sleep(1.0)
                    raise SimTimeout("x")
                tasks = []
                try:
                    async with asyncio.TaskGroup() as tg:
                        tasks = [tg.create_task(slow()), tg.create_task(fail())]
                except BaseException:
                    self.at = self.now
                self.cancelled = tasks[0].cancelled()

        p = P(1)
        _run(p)
        self.assertEqual(p.at, 1.0)
        self.assertTrue(p.cancelled)

    def test_resource_fifo(self):
        class P(NBProcess):
            async def coroutine_run(self):
                self.cpu = SimResource(self, 1)
                self.done = []

                async def job(i):
                    await self.cpu.use(2.0)
                    self.done.append((i, self.now))
                await asyncio.gather(job(0), job(1), job(2))

        p = P(1)
        _run(p)
        self.assertEqual(p.done, [(0, 2.0), (1, 4.0), (2, 6.0)])

    def test_errors_are_raised_not_swallowed(self):
        class Bad(NBProcess):
            def on_message(self, ev):
                raise ValueError("lỗi trong handle_event")

            async def coroutine_run(self):
                self.send(self.lp_id, "X", delay=1.0)

        with self.assertRaises(ValueError):
            _run(Bad(1))

    def test_deterministic(self):
        from scenarios.fanout import run
        a = run("as_completed", n=3, lam=0.3, p_loss=0.05, timeout=8.0, horizon=800, warmup=100, seed=7)
        b = run("as_completed", n=3, lam=0.3, p_loss=0.05, timeout=8.0, horizon=800, warmup=100, seed=7)
        for k in a:
            if k != "wall_time":
                self.assertEqual(a[k], b[k], k)


if __name__ == "__main__":
    unittest.main()
