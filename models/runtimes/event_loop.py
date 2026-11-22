"""Event loop: Python asyncio, Node.js 1 process, Node.js cluster (TV3).

Đơn vị thời gian: ms. Nguồn của từng giả định ghi trong models/runtimes/README.md (mục "Giả định").

Một worker (một process có MỘT event loop chạy toàn bộ code ứng dụng):
    REQ -> [event loop: 1 server, FIFO, chạy tới khi xong]  chạy callback / coroutine xử lý request (cpu_pre)
        -> I/O mạng "db", "http" (socket): trạm trễ M/M/inf, event loop KHÔNG bị chặn
           (io_pool=N giới hạn số lời gọi DB đồng thời, ví dụ pool của driver; mặc định None = vô hạn)
        -> I/O "fs" (file, crypto, dns.lookup): thread pool phụ, M/M/c với c = pool_size
           Node.js: libuv thread pool, mặc định 4.
           Python asyncio: default executor (loop.run_in_executor, asyncio.to_thread), mặc định
           min(32, số CPU + 4) = 8 với máy 4 core.
        -> [event loop: 1 server, FIFO]  chạy callback hoàn tất (cpu_post), trả response

Không chia thời gian (không có tham số quantum): một callback chạy tới khi xong, request khác phải chờ
(Node.js, "Don't Block the Event Loop": "While a thread is blocked working on behalf of one client, it cannot
handle requests from any other clients"). Nên request nặng CPU gây head-of-line blocking; kernel thread
(kernel_thread.py, quantum) thì không.

Node.js cluster: `workers` process song song, mỗi process có event loop và libuv pool riêng. Request
được chia theo `dispatch`: "rr" (round-robin, cách mặc định của primary trừ trên Windows) hoặc "random".
Yêu cầu workers <= cores (mỗi worker một core); trường hợp chia sẻ core chưa được mô hình hoá ở đây
(xem mode="loop" của kernel_thread.py, nơi số thread được vượt số core).

Python asyncio và Node.js dùng CÙNG cấu trúc; khác biệt về tốc độ thực thi đưa vào bằng tham số
cpu_scale, io_scale (chỉ điền khi có số đo của hệ thống thật). Bun đã chuyển sang kernel_thread.py.

Ca suy biến: io=0, post=0, workers=1  =>  event loop là M/M/1 với tốc độ phục vụ 1/cpu_mean.
             workers=N, dispatch="random", io=0  =>  N hàng M/M/1 độc lập, mỗi hàng nhận lam/N.
"""
from __future__ import annotations

import itertools

from models.runtimes.base import RuntimeServer


class EventLoopRuntime(RuntimeServer):
    kind = "event_loop"

    def __init__(self, lp_id: int, streams, warmup: float, workers: int = 1, pool_size: int = 4,
                 io_pool: int | None = None, dispatch: str = "rr", cpu_scale: float = 1.0,
                 io_scale: float = 1.0, cores: int | None = None, K: int | None = None, name: str = "node"):
        super().__init__(lp_id, name, streams, warmup, K=K)
        if workers < 1:
            raise ValueError("workers phải >= 1")
        if cores is not None and workers > cores:
            raise ValueError("workers > cores: chia sẻ core giữa các worker chưa được mô hình hoá")
        if dispatch not in ("rr", "random"):
            raise ValueError("dispatch phải là 'rr' hoặc 'random'")
        if cpu_scale <= 0 or io_scale <= 0:
            raise ValueError("cpu_scale, io_scale phải > 0")
        self.workers, self.dispatch = workers, dispatch
        self.cpu_scale, self.io_scale = cpu_scale, io_scale
        self.loops = [self.resource("cpu", 1) for _ in range(workers)]           # event loop mỗi worker
        self.pools = [self.resource("pool", pool_size) for _ in range(workers)]  # thread pool phụ (libuv / default executor)
        self.io_pools = [self.resource("io", io_pool) for _ in range(workers)]
        self._rr = itertools.count()

    def _pick(self) -> int:
        if self.workers == 1:
            return 0
        if self.dispatch == "rr":
            return next(self._rr) % self.workers
        return min(int(self.rs.uniform(f"dispatch:{self.name}") * self.workers), self.workers - 1)

    async def handle(self, req: dict) -> str:
        w = self._pick()
        await self.hold(self.loops[w], req["cpu_pre"] * self.cpu_scale)
        io = req["io"] * self.io_scale
        if io > 0:
            if req["io_kind"] == "fs":
                await self.hold(self.pools[w], io)      # thread pool phụ (libuv / default executor)
            elif req["io_kind"] == "db":
                await self.hold(self.io_pools[w], io)   # None -> trạm trễ: chỉ chờ, không chặn loop
            else:
                await self.sleep(io)                    # http: trạm trễ
        await self.hold(self.loops[w], req["cpu_post"] * self.cpu_scale)
        return "ok"
