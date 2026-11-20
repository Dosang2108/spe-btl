"""Các LP đồng bộ cho mô hình hàng đợi, theo thiết kế tham chiếu mục 2.3 của đề:
    1. Arrival event   -> SourceLP sinh job theo phân phối mũ (Poisson).
    2. Server          -> StationLP có c server (None = vô hạn) và sức chứa hệ thống K (None = vô hạn).
    3. Processing event-> sự kiện DONE khi phục vụ xong; job được chuyển tiếp hoặc rời hệ thống.

Chạy trên SequentialEventDispatcher của bkitevsim (không sửa code gốc).
StationLP dùng chung cho cả 6 mô hình một hàng đợi và cho mạng hàng đợi (models/network).
"""
from __future__ import annotations

import collections
import itertools

from common import bk
from common.stats import Tally, TimeWeighted

bk.load()

from bkitevsim.core import BkSysLogicalProcess, Event  # noqa: E402


class Job:
    __slots__ = ("id", "t_sys", "t_arr", "t_start")

    def __init__(self, jid: int, t_sys: float):
        self.id = jid
        self.t_sys = t_sys      # thời điểm vào hệ thống (mạng)
        self.t_arr = t_sys      # thời điểm đến trạm hiện tại
        self.t_start = None     # thời điểm bắt đầu phục vụ ở trạm hiện tại


class _MonotonicLP(BkSysLogicalProcess):
    """Kiểm tra nhân quả: mỗi LP phải nhận event với timestamp không giảm (anti-bugging)."""

    def __init__(self, lp_id: int):
        super().__init__(lp_id)
        self._last_ts = 0.0

    def initialize(self) -> None:  # lớp gốc khai báo abstract
        pass

    def _check(self, ev: Event) -> float:
        if ev.timestamp < self._last_ts - 1e-12:
            raise RuntimeError(f"LP {self.lp_id}: event lùi thời gian {ev.timestamp} < {self._last_ts}")
        self._last_ts = ev.timestamp
        return ev.timestamp


class SourceLP(_MonotonicLP):
    def __init__(self, lp_id: int, target: int, lam: float, streams, stream: str = "arrival"):
        super().__init__(lp_id)
        self.target, self.lam, self.streams, self.stream = target, lam, streams, stream
        self._ids = itertools.count()
        self.generated = 0

    def initialize(self) -> None:
        self.send_event(Event(self.streams.expo(self.stream, self.lam), self.lp_id, self.lp_id, "GEN"))

    def handle_event(self, ev: Event) -> None:
        t = self._check(ev)
        job = Job(next(self._ids), t)
        self.generated += 1
        self.send_event(Event(t, self.lp_id, self.target, "JOB", job))
        self.send_event(Event(t + self.streams.expo(self.stream, self.lam), self.lp_id, self.lp_id, "GEN"))


class StationLP(_MonotonicLP):
    """Trạm M/M/c/K tổng quát.

    routing: danh sách (xác suất, lp_id) cho job sau khi phục vụ xong; phần xác suất còn lại
             đi tới `exit_to` (LP sink) hoặc rời hệ thống nếu exit_to=None.
    """

    def __init__(self, lp_id: int, mu: float, c: int | None, K: int | None, streams,
                 horizon: float, warmup: float = 0.0, routing=None, exit_to: int | None = None,
                 name: str = "station"):
        super().__init__(lp_id)
        if c is not None and c < 1:
            raise ValueError("c phải >= 1 hoặc None (vô hạn)")
        if K is not None and c is not None and K < c:
            raise ValueError("K phải >= c")
        self.mu, self.c, self.K = mu, c, K
        self.streams, self.horizon, self.warmup = streams, horizon, warmup
        self.routing = routing or []
        self.exit_to = exit_to
        self.name = name
        self.queue: collections.deque = collections.deque()
        self.n = 0
        self.busy = 0
        self.N, self.Nq, self.B = TimeWeighted(), TimeWeighted(), TimeWeighted()
        self.W, self.Wq = Tally(), Tally()
        self.arrivals = self.blocked = self.waited = self.completed = 0

    def initialize(self) -> None:
        if self.warmup > 0:
            self.send_event(Event(self.warmup, self.lp_id, self.lp_id, "WARMUP"))

    def handle_event(self, ev: Event) -> None:
        t = self._check(ev)
        if ev.event_type == "JOB":
            self._arrive(t, ev.payload)
        elif ev.event_type == "DONE":
            self._depart(t, ev.payload)
        elif ev.event_type == "WARMUP":
            for tw in (self.N, self.Nq, self.B):
                tw.reset(t)
        else:
            raise ValueError(f"{self.name}: event lạ {ev.event_type}")

    def _arrive(self, t: float, job: Job) -> None:
        counted = t >= self.warmup
        if counted:
            self.arrivals += 1
        if self.K is not None and self.n >= self.K:
            if counted:
                self.blocked += 1
            return  # job bị từ chối, rời hệ thống
        job.t_arr = t
        self.n += 1
        self.N.update(t, self.n)
        if self.c is None or self.busy < self.c:
            self.busy += 1
            self.B.update(t, self.busy)
            self._start(t, job)
        else:
            if counted:
                self.waited += 1
            self.queue.append(job)
            self.Nq.update(t, len(self.queue))

    def _start(self, t: float, job: Job) -> None:
        job.t_start = t
        self.send_event(Event(t + self.streams.expo(f"service:{self.name}", self.mu),
                              self.lp_id, self.lp_id, "DONE", job))

    def _depart(self, t: float, job: Job) -> None:
        self.n -= 1
        self.N.update(t, self.n)
        if job.t_arr >= self.warmup:
            self.completed += 1
            self.W.add(t - job.t_arr)
            self.Wq.add(job.t_start - job.t_arr)
        self._route(t, job)
        if self.queue:
            nxt = self.queue.popleft()
            self.Nq.update(t, len(self.queue))
            self._start(t, nxt)
        else:
            self.busy -= 1
            self.B.update(t, self.busy)

    def _route(self, t: float, job: Job) -> None:
        if self.routing:
            u = self.streams.uniform(f"route:{self.name}")
            acc = 0.0
            for prob, dest in self.routing:
                acc += prob
                if u < acc:
                    self.send_event(Event(t, self.lp_id, dest, "JOB", job))
                    return
        if self.exit_to is not None:
            self.send_event(Event(t, self.lp_id, self.exit_to, "JOB", job))

    def results(self) -> dict:
        T = self.horizon
        busy = self.B.mean(T)
        span = T - self.warmup
        return dict(
            L=self.N.mean(T), Lq=self.Nq.mean(T), W=self.W.mean(), Wq=self.Wq.mean(),
            W_p95=self.W.quantile(0.95), busy=busy,
            U=busy / self.c if self.c else float("nan"),
            P_block=self.blocked / self.arrivals if self.arrivals else 0.0,
            P_wait=self.waited / self.arrivals if self.arrivals else 0.0,
            X=self.completed / span if span > 0 else float("nan"),
            arrivals=self.arrivals, completed=self.completed,
        )


class SinkLP(_MonotonicLP):
    """Ghi thời gian lưu lại toàn hệ thống (mạng) của job rời đi."""

    def __init__(self, lp_id: int, warmup: float = 0.0):
        super().__init__(lp_id)
        self.warmup = warmup
        self.T = Tally()

    def handle_event(self, ev: Event) -> None:
        t = self._check(ev)
        job = ev.payload
        if job.t_sys >= self.warmup:
            self.T.add(t - job.t_sys)
