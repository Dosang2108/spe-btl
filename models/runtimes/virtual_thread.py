"""Multi virtual thread: Spring + Loom (spring.threads.virtual.enabled=true) (TV2).

Đơn vị thời gian: ms. Nguồn của từng giả định ghi trong models/runtimes/README.md (mục "Giả định").

    REQ -> mỗi request một virtual thread (không giới hạn số lượng, chỉ giới hạn K của Tomcat)
           CPU chạy trên carrier (kernel thread, c = cores, FIFO, KHÔNG chia thời gian); chờ I/O KHÔNG
           giữ carrier (virtual thread unmount khỏi carrier)
    Không chia thời gian (không có tham số quantum): JEP 444 viết "The scheduler does not currently implement
           time sharing for virtual threads" và scheduler là "a work-stealing ForkJoinPool that operates in
           FIFO mode". Virtual thread đã mount chạy tới khi xong lượt CPU (hoặc tới khi tự unmount vì I/O).
           Đây là khác biệt so với SpringPlatformThreads (kernel thread bị OS chia thời gian).
           Hikari db_pool vẫn giới hạn số request đang dùng DB (I/O "db"); "http" chỉ chờ
    Pinning (tham số): với xác suất p_pin, I/O nằm trong khối synchronized nên virtual thread GIỮ
           carrier suốt từ lúc bắt đầu tới lúc xong (kể cả lúc chờ kết nối Hikari; carrier bị giữ thì
           không bị preempt). Chỉ áp dụng khi
           jdk < 24 (JEP 491 bỏ pinning do synchronized từ JDK 24).
    I/O "fs": theo JEP 444, JDK bù bằng cách tạm tăng số carrier, nên mô hình coi như không giữ carrier.

Ca suy biến: io=0, p_pin=0  =>  M/M/c với c = cores. p_pin=1, jdk=21 => carrier là M/M/c, phục vụ cpu+io.
Mốc so sánh cùng ứng dụng nhưng tắt virtual thread (mỗi request một kernel thread của Tomcat) là
SpringPlatformThreads trong kernel_thread.py.
"""
from __future__ import annotations

from models.runtimes.base import DbMixin, RuntimeServer, check_scales
from models.runtimes.kernel_thread import TOMCAT_K


class SpringLoom(DbMixin, RuntimeServer):
    kind = "virtual_thread"

    def __init__(self, lp_id: int, streams, warmup: float, cores: int | None = 4, db_pool: int | None = 50,
                 db_timeout: float | None = 30000.0, K: int | None = TOMCAT_K, p_pin: float = 0.0,
                 jdk: int = 21, cpu_scale: float = 1.0, io_scale: float = 1.0, name: str = "loom"):
        super().__init__(lp_id, name, streams, warmup, K=K)
        if not 0.0 <= p_pin <= 1.0:
            raise ValueError("p_pin phải trong [0, 1]")
        check_scales(cpu_scale, io_scale)
        self.cpu_scale, self.io_scale = cpu_scale, io_scale
        self.cpu = self.resource("cpu", cores)     # carrier thread = số core
        self.db = self.resource("db", db_pool)
        self.db_timeout, self.p_pin, self.jdk = db_timeout, p_pin, jdk
        self.db_timeouts = 0
        self.pinned = 0

    def _is_pinned(self) -> bool:
        if self.jdk >= 24 or self.p_pin <= 0.0:
            return False
        return self.rs.uniform(f"pin:{self.name}") < self.p_pin

    async def handle(self, req: dict) -> str:
        if self._is_pinned():
            if req["t0"] >= self.warmup:
                self.pinned += 1
            return await self._handle_pinned(req)
        await self.hold(self.cpu, req["cpu_pre"] * self.cpu_scale)     # mount lên carrier, chạy, unmount
        if not await self.io_step(req, req["io"] * self.io_scale):     # chờ I/O: virtual thread park, carrier rảnh
            return "error"
        await self.hold(self.cpu, req["cpu_post"] * self.cpu_scale)
        return "ok"

    async def _handle_pinned(self, req: dict) -> str:
        """Virtual thread bị ghim: giữ một carrier từ đầu tới cuối, kể cả lúc chờ I/O."""
        if self.cpu is not None:
            await self.cpu.acquire()
        try:
            if req["cpu_pre"] > 0:
                await self.sleep(req["cpu_pre"] * self.cpu_scale)
            if not await self.io_step(req, req["io"] * self.io_scale):
                return "error"
            if req["cpu_post"] > 0:
                await self.sleep(req["cpu_post"] * self.cpu_scale)
            return "ok"
        finally:
            if self.cpu is not None:
                self.cpu.release()

    def extra_results(self, horizon: float) -> dict:
        return {"db_timeouts": self.db_timeouts, "pinned": self.pinned}
