"""Bằng chứng cho các lỗi của bkitevsim GỐC ghi trong sim/BUGS.md (TV1 phụ trách).

Mỗi test KHẲNG ĐỊNH lỗi còn tồn tại. Nếu thầy cập nhật bộ mô phỏng và một test ở đây THẤT BẠI,
nghĩa là lỗi đã được sửa: cập nhật sim/BUGS.md và xoá test tương ứng.
"""
import os
import subprocess
import sys
import unittest

from common import bk

bk.load()

from bkitevsim.core import BkSysCoEventLoop, BkSysCoLogicalProcess, Event  # noqa: E402
from bkitevsim.queues import LadderQueue  # noqa: E402


class TestOriginalBugs(unittest.TestCase):
    def test_B1_ladder_queue_wraps_and_misorders(self):
        q = LadderQueue(bucket_width=1.0)  # 1024 bucket -> quay vòng ở t = 1024
        for t in (500.0, 1030.0, 10.0):
            q.push(Event(t, 0, 0, "X"))
        order = [q.pop().timestamp for _ in range(3)]
        self.assertEqual(order, [1030.0, 10.0, 500.0], "B1: LadderQueue lấy event t=1030 ra TRƯỚC t=10")

    def test_B1_safe_bucket_width_keeps_order(self):
        horizon = 5000.0
        q = LadderQueue(bucket_width=bk.safe_bucket_width(horizon))
        ts = [4999.0, 0.5, 1030.0, 10.0, 2500.0]
        for t in ts:
            q.push(Event(t, 0, 0, "X"))
        self.assertEqual([q.pop().timestamp for _ in ts], sorted(ts))

    def test_B2_wait_for_misses_event_that_arrived_earlier(self):
        class Sender(BkSysCoLogicalProcess):
            async def coroutine_run(self):
                self.send_event(Event(0.0, self.lp_id, 2, "PING"))

        class Waiter(BkSysCoLogicalProcess):
            got = None

            async def coroutine_run(self):
                await self.advance_time(1.0)       # PING đến lúc t=0, khi chưa ai chờ
                ev = await self.wait_for("PING")   # code gốc không xem _pending_events
                self.got = ev

        loop = BkSysCoEventLoop(end_time=10.0)
        s, w = Sender(1), Waiter(2)
        for lp in (s, w):
            loop.register_lp(lp)
            lp.set_event_loop(loop)
        loop.run()
        self.assertIsNone(w.got, "B2: tin đã đến nhưng wait_for không bao giờ nhận được (mất tín hiệu)")
        self.assertEqual(len(w._pending_events), 1, "tin vẫn nằm trong _pending_events")

    def test_B3_event_delivered_twice(self):
        class Sender(BkSysCoLogicalProcess):
            async def coroutine_run(self):
                await self.advance_time(1.0)
                self.send_event(Event(self._event_loop.current_time, self.lp_id, 2, "PING"))

        class Waiter(BkSysCoLogicalProcess):
            async def coroutine_run(self):
                self.first = await self.wait_for("PING")
                self.second = await self.wait_for_multiple(["PING"])  # lấy lại đúng tin cũ từ buffer

        loop = BkSysCoEventLoop(end_time=10.0)
        s, w = Sender(1), Waiter(2)
        for lp in (s, w):
            loop.register_lp(lp)
            lp.set_event_loop(loop)
        loop.run()
        self.assertIs(w.first, w.second, "B3: cùng một event được giao hai lần")

    def test_B5_timeout_raises_nameerror(self):
        class Waiter(BkSysCoLogicalProcess):
            async def coroutine_run(self):
                await self.wait_for("NEVER", timeout=0.01)  # timeout tính bằng GIÂY THẬT (B4)

        class Ticker(BkSysCoLogicalProcess):
            async def coroutine_run(self):
                import time
                for _ in range(5):
                    time.sleep(0.01)  # để đồng hồ thật trôi qua timeout của Waiter
                    await self.advance_time(1.0)

        loop = BkSysCoEventLoop(end_time=10.0)
        w, t = Waiter(1), Ticker(2)
        for lp in (w, t):
            loop.register_lp(lp)
            lp.set_event_loop(loop)
        loop.run()
        exc = loop._lp_coroutines[1].exception()
        self.assertIsInstance(exc, NameError, "B5: EVENT_TIMEOUT_ERROR chưa được định nghĩa")

    def test_B11_event_has_no_priority_field(self):
        import dataclasses
        names = {f.name for f in dataclasses.fields(Event)}
        self.assertNotIn("priority", names, "B11: Event không có trường độ ưu tiên (đề mục 5.1 yêu cầu)")
        self.assertIn("timestamp", names)

    def test_B6_import_queues_first_is_circular(self):
        code = "import bkitevsim.queues"
        r = subprocess.run([sys.executable, "-c", code], cwd=bk.find_bkitevsim(), capture_output=True, text=True,
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertNotEqual(r.returncode, 0, "B6: import bkitevsim.queues trước core gây lỗi vòng import")
        self.assertIn("circular import", r.stderr)


if __name__ == "__main__":
    unittest.main()
