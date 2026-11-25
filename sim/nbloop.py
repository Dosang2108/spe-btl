"""Lớp giao tiếp non-blocking chạy trên BkSysCoEventLoop của bkitevsim (TV1 phụ trách).

Đáp ứng các yêu cầu mục 5.1 của đề:
  - Event queue          : dùng lại hàng đợi LadderQueue của BkSysCoEventLoop.
  - Async task scheduler  : các LP và tác vụ con là asyncio Task; NBEventLoop chỉ tiến thời gian
                            mô phỏng khi MỌI tác vụ đều đang chờ (không còn việc sẵn sàng).
  - Completion notification: mỗi lần chờ tin là một asyncio.Future, được set_result khi event đến.
  - Synchronization/causality: event được giao theo thứ tự timestamp; kiểm tra không có event "lùi thời gian".
  - Task lifecycle        : tạo (spawn), hoàn tất, huỷ (cancel), timeout theo THỜI GIAN MÔ PHỎNG,
                            lỗi trong tác vụ được nổi lên chứ không bị nuốt.

Khác biệt so với code gốc (xem sim/BUGS.md):
  - recv() kiểm tra hộp thư trước khi chờ  -> không mất tín hiệu đánh thức (B2).
  - mỗi event chỉ được giao cho đúng một nơi -> không xử lý trùng (B3).
  - timeout là một event hẹn giờ trong mô phỏng, không dùng asyncio.wait_for (B4, B5).
  - lỗi trong handle_event / tác vụ được raise ra ngoài thay vì chỉ ghi log.

Không sửa file nào của bkitevsim: chỉ kế thừa.
"""
from __future__ import annotations

import asyncio
import collections
import itertools
import time

from common import bk

bk.load()

from bkitevsim.core import BkSysCoEventLoop, BkSysCoLogicalProcess, Event  # noqa: E402


class SimTimeout(Exception):
    """Hết thời gian chờ, tính theo thời gian mô phỏng."""


class CausalityError(RuntimeError):
    """Event được giao với timestamp nhỏ hơn event trước đó."""


class NBEventLoop(BkSysCoEventLoop):
    """Event loop coroutine có phát hiện 'tĩnh lặng' đúng cách.

    Code gốc chỉ nhường quyền 3 lần (asyncio.sleep(0)) rồi coi như các LP đã chạy xong bước của
    mình. Khi một LP có nhiều tác vụ con (gather, TaskGroup, as_completed) điều đó không còn đúng.
    Ở đây ta nhường quyền cho tới khi hàng 'ready' của asyncio rỗng, tức là mọi tác vụ đều đang chờ
    một future.
    """

    def __init__(self, end_time: float, bucket_width: float | None = None, max_drain: int = 1_000_000):
        super().__init__(end_time=end_time, bucket_width=bucket_width or bk.safe_bucket_width(end_time))
        self.max_drain = max_drain
        self._last_ts = 0.0
        self.stats["drain_steps"] = 0

    def add(self, *lps: "NBProcess") -> None:
        for lp in lps:
            self.register_lp(lp)
            lp.set_event_loop(self)

    async def _drain(self) -> None:
        loop = asyncio.get_running_loop()
        ready = getattr(loop, "_ready", None)  # chi tiết nội bộ của CPython asyncio
        if ready is None:
            for _ in range(256):
                await asyncio.sleep(0)
            return
        for _ in range(self.max_drain):
            await asyncio.sleep(0)
            self.stats["drain_steps"] += 1
            if not ready:
                return
        raise RuntimeError("NBEventLoop: tác vụ chạy mãi không await (vòng lặp bận?)")

    def _raise_task_errors(self) -> None:
        for task in self._lp_coroutines.values():
            if isinstance(task, asyncio.Task) and task.done() and not task.cancelled():
                exc = task.exception()
                if exc is not None:
                    raise exc
        for lp in self._lp_instances.values():
            if isinstance(lp, NBProcess):
                lp._raise_child_errors()

    def _deliver_current_events(self) -> int:
        """Giao mọi event có timestamp <= thời điểm hiện tại.

        Sửa B11: lấy hết event đang tới hạn thành một lô, sắp ổn định theo `priority` (sort của
        Python ổn định nên event cùng mức giữ thứ tự LadderQueue trả ra, tức thứ tự đưa vào), rồi
        mới giao. Event mới được hẹn vào đúng thời điểm này trong lúc giao thuộc lô kế tiếp.
        """
        n = 0
        while True:
            batch = []
            while not self._event_queue.is_empty():
                ts = self._event_queue.peek_priority()
                if ts is None or ts > self._current_time:
                    break
                batch.append(self._event_queue.pop())
            if not batch:
                break
            batch.sort(key=lambda e: (e.timestamp, getattr(e, "priority", 0)))
            for ev in batch:
                if ev.timestamp < self._last_ts - 1e-12:
                    raise CausalityError(f"event t={ev.timestamp} giao sau event t={self._last_ts}")
                self._last_ts = ev.timestamp
                lp = self._lp_instances.get(ev.receiver_id)
                if lp is None:
                    raise KeyError(f"không có LP nhận id={ev.receiver_id} ({ev})")
                lp.set_local_virt_time(ev.timestamp)
                lp.handle_event(ev)  # lỗi được raise ra ngoài, không bị nuốt như code gốc
                n += 1
        self.stats["events_processed"] += n
        return n

    async def _run_async(self, max_iterations: int | None = None) -> dict:
        self._create_lp_tasks()
        self._running = True
        t0 = time.perf_counter()
        try:
            await self._drain()
            self._raise_task_errors()
            while True:
                if self._deliver_current_events():
                    await self._drain()
                    self._raise_task_errors()
                    continue
                if not self._advance_time_to_next_event():
                    break  # hết event và hẹn giờ trước end_time
                await self._drain()
                self._raise_task_errors()
        finally:
            self._running = False
            pending = [t for t in self._lp_coroutines.values() if isinstance(t, asyncio.Task) and not t.done()]
            for lp in self._lp_instances.values():
                if isinstance(lp, NBProcess):
                    pending += lp._live_children()
            for t in pending:
                t.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            self.stats["wall_time"] = time.perf_counter() - t0
        for lp in self._lp_instances.values():
            lp.finalize()
        self.stats["final_time"] = self._current_time
        return self.get_stats()


class NBProcess(BkSysCoLogicalProcess):
    """LP non-blocking: gửi không chờ, nhận bằng future, hẹn giờ theo thời gian mô phỏng.

    API cho lớp con:
      now                      thời gian mô phỏng hiện tại
      send(to, type, payload, delay=0)   gửi KHÔNG CHỜ (non-blocking send)
      await recv(type, timeout=None)     chờ tin; timeout tính bằng thời gian mô phỏng
      await sleep(dt)          tiêu tốn dt đơn vị thời gian mô phỏng
      spawn(coro)              tạo tác vụ con (được event loop theo dõi lỗi và huỷ khi kết thúc)
      on_message(ev) -> bool   hook xử lý tin NGAY lúc đến (vd: kiểm tra sức chứa); True = đã tiêu thụ

    Độ ưu tiên (sửa B11, đề mục 5.1): mỗi event mang thêm thuộc tính `priority` (số nhỏ được giao
    trước). Event cùng timestamp được giao theo (priority, thứ tự đưa vào). Giá trị lấy từ tham số
    `priority` của send(), nếu không có thì từ bảng PRIORITY của lớp theo loại event, mặc định
    DEFAULT_PRIORITY. Khi mọi event cùng một mức (mặc định), thứ tự giao giữ nguyên như trước.
    """

    TIMER = "__TIMER__"
    PRIORITY: dict[str, int] = {}
    DEFAULT_PRIORITY = 0

    def __init__(self, lp_id: int, name: str | None = None, **kwargs):
        super().__init__(lp_id, **kwargs)
        self.name = name or f"LP{lp_id}"
        self._mailbox: dict[str, collections.deque] = collections.defaultdict(collections.deque)
        self._waiters: dict[str, collections.deque] = collections.defaultdict(collections.deque)
        self._timers: dict[int, asyncio.Future] = {}
        self._tokens = itertools.count()
        self._children: dict[asyncio.Task, None] = {}   # tác vụ con còn sống, giữ thứ tự tạo
        self._child_error: BaseException | None = None   # lỗi đầu tiên của một tác vụ con
        self.msg_delivered = 0
        self.timeouts_fired = 0

    # ---- thời gian ----
    @property
    def now(self) -> float:
        return self._event_loop.current_time

    async def sleep(self, dt: float) -> float:
        if dt < 0:
            raise ValueError("dt phải >= 0")
        return await self._event_loop.advance_time(self.lp_id, dt)

    # ---- gửi / nhận ----
    def send(self, to: int, etype: str, payload=None, delay: float = 0.0, priority: int | None = None) -> None:
        if delay < 0:
            raise ValueError("delay phải >= 0 (không gửi về quá khứ)")
        ev = Event(timestamp=self.now + delay, sender_id=self.lp_id, receiver_id=to,
                   event_type=etype, payload=payload)
        # Event gốc không có trường priority (B11) và không dùng __slots__: gắn thêm thuộc tính.
        ev.priority = priority if priority is not None else self.PRIORITY.get(etype, self.DEFAULT_PRIORITY)
        self.send_event(ev)

    def handle_event(self, event: Event) -> None:
        if event.event_type == self.TIMER:
            self._fire_timer(event.payload)
            return
        if self.on_message(event):
            return
        self.deliver(event.event_type, event)

    def on_message(self, event: Event) -> bool:  # để lớp con ghi đè
        return False

    def deliver(self, etype: str, event: Event) -> None:
        """Giao tin cho đúng MỘT tác vụ đang chờ (FIFO); nếu chưa ai chờ thì cất vào hộp thư."""
        waiters = self._waiters.get(etype)
        while waiters:
            fut, tok = waiters.popleft()
            if not fut.done():
                self._timers.pop(tok, None)
                fut.set_result(event)
                self.msg_delivered += 1
                return
        self._mailbox[etype].append(event)

    def pending(self, etype: str) -> int:
        """Số tin đang nằm trong hộp thư (chưa ai nhận)."""
        box = self._mailbox.get(etype)
        return len(box) if box else 0

    async def recv(self, etype: str, timeout: float | None = None) -> Event:
        box = self._mailbox.get(etype)
        if box:  # kiểm tra hộp thư TRƯỚC khi chờ -> không mất tín hiệu
            self.msg_delivered += 1
            return box.popleft()
        fut = asyncio.get_running_loop().create_future()
        tok = next(self._tokens)
        self._waiters[etype].append((fut, tok))
        if timeout is not None:
            if timeout < 0:
                raise ValueError("timeout phải >= 0")
            self._timers[tok] = fut
            self.send(self.lp_id, self.TIMER, payload=tok, delay=timeout)
        return await fut

    def _fire_timer(self, tok: int) -> None:
        fut = self._timers.pop(tok, None)
        if fut is not None and not fut.done():
            self.timeouts_fired += 1
            fut.set_exception(SimTimeout(f"{self.name}: timeout tại t={self.now:.6f}"))

    # ---- vòng đời tác vụ ----
    def spawn(self, coro) -> asyncio.Task:
        task = asyncio.get_running_loop().create_task(coro)
        self._children[task] = None
        task.add_done_callback(self._child_done)
        return task

    def _child_done(self, task: asyncio.Task) -> None:
        # Gọi qua call_soon khi tác vụ xong, nên chạy xong trước khi NBEventLoop._drain() kết thúc.
        # Thay cho việc quét toàn bộ danh sách tác vụ con mỗi bước (O(n^2) khi có nhiều request chờ).
        self._children.pop(task, None)
        if not task.cancelled():
            exc = task.exception()
            if exc is not None and self._child_error is None:
                self._child_error = exc

    def _raise_child_errors(self) -> None:
        if self._child_error is not None:
            raise self._child_error

    def _live_children(self) -> list[asyncio.Task]:
        return [t for t in self._children if not t.done()]

    async def coroutine_run(self) -> None:  # để lớp con ghi đè
        return None


class SimResource:
    """Tài nguyên FIFO có `capacity` đơn vị (CPU, worker, kết nối...). Thống kê mức bận theo thời gian."""

    def __init__(self, owner: NBProcess, capacity: int = 1, name: str = "res"):
        from common.stats import TimeWeighted

        if capacity < 1:
            raise ValueError("capacity phải >= 1")
        self.owner = owner
        self.capacity = capacity
        self.name = name
        self.in_use = 0
        self._waiters: collections.deque = collections.deque()
        self.busy = TimeWeighted()
        self.queue = TimeWeighted()

    async def acquire(self, timeout: float | None = None) -> None:
        """Xin một đơn vị tài nguyên, chờ FIFO nếu hết.

        timeout: thời gian chờ tối đa tính bằng THỜI GIAN MÔ PHỎNG (vd: connectionTimeout của Hikari).
        Hết giờ thì ném SimTimeout và rời hàng chờ; hẹn giờ là event __TIMER__ như NBProcess.recv.
        """
        if self.in_use < self.capacity and not self._waiters:
            self.in_use += 1
            self.busy.update(self.owner.now, self.in_use)
            return
        fut = asyncio.get_running_loop().create_future()
        self._waiters.append(fut)
        self.queue.update(self.owner.now, len(self._waiters))
        if timeout is not None:
            if timeout < 0:
                raise ValueError("timeout phải >= 0")
            tok = next(self.owner._tokens)
            self.owner._timers[tok] = fut
            self.owner.send(self.owner.lp_id, self.owner.TIMER, payload=tok, delay=timeout)
        try:
            await fut  # quyền dùng được chuyển thẳng từ release(), in_use không đổi
        except SimTimeout:
            self._leave(fut)
            raise
        except asyncio.CancelledError:
            if fut.done() and not fut.cancelled():
                self.release()  # đã được cấp nhưng bị huỷ ngay sau đó: trả lại
            else:
                self._leave(fut)
            raise

    def _leave(self, fut) -> None:
        """Bỏ một future đã hết giờ / bị huỷ khỏi hàng chờ để độ dài hàng chờ đúng."""
        try:
            self._waiters.remove(fut)
        except ValueError:
            return
        self.queue.update(self.owner.now, len(self._waiters))

    def release(self) -> None:
        while self._waiters:
            fut = self._waiters.popleft()
            self.queue.update(self.owner.now, len(self._waiters))
            if not fut.done():
                fut.set_result(None)
                return
        self.in_use -= 1
        self.busy.update(self.owner.now, self.in_use)

    async def use(self, dt: float) -> None:
        await self.acquire()
        try:
            await self.owner.sleep(dt)
        finally:
            self.release()
