"""Lớp cơ sở cho mọi mô hình runtime: nhận REQ, kiểm tra sức chứa K, phục vụ, trả kết quả.

Giao thức với client (scenarios/loadgen.py):
    client -> server : event "REQ", payload = dict(token, reply_to, t0, cpu_pre, cpu_post, io, io_kind, is_error)
                       cpu_pre/cpu_post: thời gian CPU trước/sau I/O (ms)
                       io: thời gian chờ I/O (ms); io_kind: "db" (truy vấn DB), "http" (gọi dịch vụ
                       khác qua mạng) hoặc "fs" (file, crypto...)
                       is_error: lời gọi I/O lỗi (xác suất err_p); request vẫn chạy hết CPU, I/O, CPU, rồi
                       server trả "error" thay cho "ok"
    server -> client : event có tên = token, payload = {"status": "ok" | "error" | "reject"}

Toàn bộ nhu cầu tài nguyên (cpu, io) do CLIENT lấy mẫu, nên mọi runtime nhận CÙNG workload với cùng seed
(CRN); runtime chỉ quyết định các nhu cầu đó xếp hàng ở trạm nào.

Lớp con định nghĩa `async def handle(self, req) -> str` (trả "ok" hoặc "error").
"""
from __future__ import annotations

from common.stats import TimeWeighted
from sim.nbloop import NBProcess, SimResource, SimTimeout


class RuntimeServer(NBProcess):
    kind = "runtime"

    def __init__(self, lp_id: int, name: str, streams, warmup: float, K: int | None = None):
        super().__init__(lp_id, name=name)
        if K is not None and K < 1:
            raise ValueError("K phải >= 1 hoặc None (vô hạn)")
        self.rs, self.warmup, self.K = streams, warmup, K
        self.n_in = 0                       # số request đang ở trong server (chờ + được phục vụ)
        self.N = TimeWeighted()
        self.groups: dict[str, list[SimResource]] = {}
        self.arrivals = self.rejected = 0   # đếm sau warm-up, phía server

    # ---- tài nguyên ----
    def resource(self, group: str, capacity: int | None) -> SimResource | None:
        """Tạo một trạm FIFO `capacity` server thuộc nhóm `group`. capacity=None nghĩa là vô hạn (trạm trễ)."""
        if capacity is None:
            return None
        res = SimResource(self, int(capacity), name=group)
        self.groups.setdefault(group, []).append(res)
        return res

    async def hold(self, res: SimResource | None, dt: float, quantum: float | None = None) -> None:
        """Chiếm `res` trong dt ms.

        quantum=None: FIFO, chạy tới khi xong (như cũ).
        quantum=q > 0: round-robin lượng tử q ms (chia thời gian): chạy tối đa q ms, rồi trả server và xếp
        CUỐI hàng chờ; nếu không ai chờ thì lấy lại ngay (chạy tiếp, không mất thời gian mô phỏng).
        res=None là trạm trễ M/M/inf: chỉ tốn thời gian, quantum không có tác dụng.
        """
        if dt <= 0:
            return
        if res is None:
            await self.sleep(dt)
            return
        if quantum is None:
            await res.use(dt)
            return
        rem = dt
        await res.acquire()
        held = True
        try:
            while rem > quantum:
                await self.sleep(quantum)
                rem -= quantum
                res.release()          # có người chờ: chuyển thẳng server cho người đầu hàng
                held = False
                await res.acquire()    # xếp cuối hàng; không ai chờ thì lấy lại ngay, không nhường
                held = True
            await self.sleep(rem)
        finally:
            if held:
                res.release()

    # ---- nhận request ----
    def on_message(self, ev) -> bool:
        if ev.event_type == "REQ":
            req = ev.payload
            counted = req["t0"] >= self.warmup
            if counted:
                self.arrivals += 1
            if self.K is not None and self.n_in >= self.K:
                if counted:
                    self.rejected += 1
                self.send(req["reply_to"], req["token"], {"status": "reject"})
                return True
            self.n_in += 1
            self.N.update(self.now, self.n_in)
            self.accept(req)
            return True
        if ev.event_type == "WARMUP":
            self.N.reset(self.now)
            for group in self.groups.values():
                for res in group:
                    res.busy.reset(self.now)
                    res.queue.reset(self.now)
            self.on_warmup()
            return True
        return False

    def on_warmup(self) -> None:  # lớp con ghi đè nếu có thống kê riêng
        pass

    def accept(self, req: dict) -> None:
        """Mặc định: mỗi request là một tác vụ asyncio riêng (thread, virtual thread hay chuỗi callback)."""
        self.spawn(self._serve(req))

    async def _serve(self, req: dict) -> None:
        status = await self.handle(req)
        if status == "ok" and req.get("is_error"):
            status = "error"
        self.finish(req, status)

    def finish(self, req: dict, status: str) -> None:
        self.n_in -= 1
        self.N.update(self.now, self.n_in)
        self.send(req["reply_to"], req["token"], {"status": status})

    async def handle(self, req: dict) -> str:  # lớp con ghi đè
        raise NotImplementedError

    # ---- kết quả ----
    def results(self, horizon: float) -> dict:
        out = {"L_server": self.N.mean(horizon), "server_rejected": self.rejected}
        for group, items in self.groups.items():
            cap = sum(r.capacity for r in items)
            busy = sum(r.busy.mean(horizon) for r in items)
            out[f"u_{group}"] = busy / cap
            out[f"busy_{group}"] = busy          # số server bận trung bình (tổng thời gian bận / thời gian đo)
            out[f"Lq_{group}"] = sum(r.queue.mean(horizon) for r in items)
        out.update(self.extra_results(horizon))
        return out

    def extra_results(self, horizon: float) -> dict:
        return {}


def check_scales(cpu_scale: float, io_scale: float) -> None:
    """cpu_scale, io_scale: hệ số tốc độ thực thi của hệ thống thật (chỉ điền từ số đo, mặc định 1.0)."""
    if cpu_scale <= 0 or io_scale <= 0:
        raise ValueError("cpu_scale, io_scale phải > 0")


class DbMixin:
    """Lời gọi DB qua pool kết nối (Hikari): chờ kết nối (timeout theo thời gian mô phỏng), giữ io ms rồi trả.

    Lớp dùng mixin cần có self.db (SimResource hoặc None = không giới hạn), self.db_timeout, self.db_timeouts.
    """

    async def db_call(self, io: float) -> bool:
        if self.db is None:
            await self.sleep(io)
            return True
        try:
            await self.db.acquire(timeout=self.db_timeout)
        except SimTimeout:
            self.db_timeouts += 1
            return False
        try:
            await self.sleep(io)
        finally:
            self.db.release()
        return True

    async def io_step(self, req: dict, io: float | None = None) -> bool:
        """Bước I/O của một request; False nếu lỗi (hết giờ chờ kết nối DB).

        io: thời gian I/O (ms) đã nhân io_scale; None = dùng req["io"].
        "db": qua pool kết nối; "http" và "fs": chỉ chờ io ms (không cần kết nối DB).
        Thread hay carrier có bị giữ trong lúc chờ hay không là do nơi gọi quyết định.
        """
        io = req["io"] if io is None else io
        if io <= 0:
            return True
        if req["io_kind"] == "db":
            return await self.db_call(io)
        await self.sleep(io)
        return True
