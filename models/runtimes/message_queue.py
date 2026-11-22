"""Hàng đợi tin nhắn: request được lưu thành tin nhắn trong một buffer riêng, consumer lấy ra xử lý (TV1).

Không thuộc ba nhóm hệ thống được so sánh; dùng làm ca kiểm chứng M/M/c/K cho buffer của sim/nbloop.py.

    REQ -> on_message: buffer đầy (n >= K) thì trả "reject", ngược lại cất tin vào hộp thư "MSG"
           (NBProcess._mailbox: giữ đúng thứ tự đến, mỗi tin giao cho đúng MỘT consumer)
        -> `consumers` coroutine, mỗi cái lặp: recv("MSG") -> xử lý (cpu + io) -> trả response

Tin nhắn chỉ mô tả hành động (token, nhu cầu tài nguyên), không mang giá trị tính toán. Đây
là cùng cơ chế buffer + event queue mà sim/nbloop.py dựng trên LadderQueue của bkitevsim.

Mô hình: M/M/c/K với c = consumers, K = sức chứa (tính cả tin đang xử lý), khi thời gian xử lý là mũ
(ví dụ io=0). Ca suy biến: consumers=1, K hữu hạn => M/M/1/K.
Lưu ý: event queue của bkitevsim chưa có trường độ ưu tiên (sim/BUGS.md); buffer ở đây là FIFO.
"""
from __future__ import annotations

from common.stats import TimeWeighted
from models.runtimes.base import RuntimeServer
from sim.nbloop import Event


class MessageQueueRuntime(RuntimeServer):
    kind = "message_queue"

    def __init__(self, lp_id: int, streams, warmup: float, consumers: int = 1, K: int | None = None,
                 name: str = "mq"):
        super().__init__(lp_id, name, streams, warmup, K=K)
        if consumers < 1:
            raise ValueError("consumers phải >= 1")
        if K is not None and K < consumers:
            raise ValueError("K phải >= consumers")
        self.consumers = consumers
        self.busy_n = 0
        self.busy = TimeWeighted()

    def accept(self, req: dict) -> None:
        self.deliver("MSG", Event(self.now, self.lp_id, self.lp_id, "MSG", req))

    async def coroutine_run(self) -> None:
        for _ in range(self.consumers):
            self.spawn(self._consumer())

    async def _consumer(self) -> None:
        while True:
            ev = await self.recv("MSG")
            req = ev.payload
            self.busy_n += 1
            self.busy.update(self.now, self.busy_n)
            dt = req["cpu_pre"] + req["io"] + req["cpu_post"]
            if dt > 0:
                await self.sleep(dt)
            self.busy_n -= 1
            self.busy.update(self.now, self.busy_n)
            self.finish(req, "ok")

    def on_warmup(self) -> None:
        self.busy.reset(self.now)

    def extra_results(self, horizon: float) -> dict:
        busy = self.busy.mean(horizon)
        return {"u_cpu": busy / self.consumers, "Lq_cpu": self.N.mean(horizon) - busy}
