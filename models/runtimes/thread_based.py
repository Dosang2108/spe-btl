"""Thread based: Spring tắt virtual thread và Spring + Loom (TV2).

Đơn vị thời gian: ms. Nguồn của từng giả định ghi trong models/runtimes/README.md (mục "Giả định").

1. SpringPlatformThreads (spring.threads.virtual.enabled=false)
       REQ -> [Tomcat: c = threads, sức chứa hệ thống K] -- mỗi request giữ 1 thread tới khi trả lời
              trong lúc giữ thread:  CPU (cores, FIFO)  ->  I/O  ->  CPU (cores, FIFO)
              I/O "db"  : xin kết nối Hikari (db_pool, chờ tối đa db_timeout -> lỗi), giữ kết nối io ms
              I/O "http", "fs": thread bị chặn io ms, không cần kết nối DB
   Ca suy biến: cores=None, io=0  =>  M/M/c/K với c = threads (K=None: M/M/c).

2. SpringLoom (spring.threads.virtual.enabled=true)
       REQ -> mỗi request một virtual thread (không giới hạn số lượng, chỉ giới hạn K của Tomcat)
              CPU chạy trên carrier (c = cores, FIFO); chờ I/O KHÔNG giữ carrier (virtual thread unmount)
              Hikari db_pool vẫn giới hạn số request đang dùng DB (I/O "db"); "http" chỉ chờ
       Pinning (tham số): với xác suất p_pin, I/O nằm trong khối synchronized nên virtual thread GIỮ
              carrier suốt từ lúc bắt đầu tới lúc xong (kể cả lúc chờ kết nối Hikari). Chỉ áp dụng khi
              jdk < 24 (JEP 491 bỏ pinning do synchronized từ JDK 24).
       I/O "fs": theo JEP 444, JDK bù bằng cách tạm tăng số carrier, nên mô hình coi như không giữ carrier.
   Ca suy biến: io=0, p_pin=0  =>  M/M/c với c = cores. p_pin=1, jdk=21 => carrier là M/M/c, phục vụ cpu+io.
"""
from __future__ import annotations

from models.runtimes.base import RuntimeServer
from sim.nbloop import SimTimeout

TOMCAT_MAX_CONNECTIONS = 8192   # Tomcat NIO maxConnections mặc định
TOMCAT_ACCEPT_COUNT = 100       # Tomcat acceptCount mặc định
TOMCAT_K = TOMCAT_MAX_CONNECTIONS + TOMCAT_ACCEPT_COUNT


class _DbMixin:
    """Lời gọi DB qua pool Hikari: chờ kết nối (có timeout theo thời gian mô phỏng), giữ io ms rồi trả."""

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

    async def io_step(self, req: dict) -> bool:
        """Bước I/O của một request; False nếu lỗi (hết giờ chờ kết nối Hikari).

        "db": qua pool Hikari; "http" và "fs": chỉ chờ io ms (không cần kết nối DB).
        Thread hay carrier có bị giữ trong lúc chờ hay không là do nơi gọi quyết định.
        """
        if req["io"] <= 0:
            return True
        if req["io_kind"] == "db":
            return await self.db_call(req["io"])
        await self.sleep(req["io"])
        return True


class SpringPlatformThreads(_DbMixin, RuntimeServer):
    kind = "thread_based"

    def __init__(self, lp_id: int, streams, warmup: float, threads: int = 200, cores: int | None = 4,
                 db_pool: int | None = 50, db_timeout: float | None = 30000.0, K: int | None = TOMCAT_K,
                 name: str = "spring"):
        super().__init__(lp_id, name, streams, warmup, K=K)
        if K is not None and K < threads:
            raise ValueError("K phải >= threads")
        self.threads = self.resource("threads", threads)
        self.cpu = self.resource("cpu", cores)
        self.db = self.resource("db", db_pool)
        self.db_timeout = db_timeout
        self.db_timeouts = 0

    async def handle(self, req: dict) -> str:
        await self.threads.acquire()          # chờ thread Tomcat (hàng chờ của connector)
        try:
            await self.hold(self.cpu, req["cpu_pre"])
            if not await self.io_step(req):   # I/O chặn: thread vẫn bị giữ trong lúc chờ
                return "error"
            await self.hold(self.cpu, req["cpu_post"])
            return "ok"
        finally:
            self.threads.release()

    def extra_results(self, horizon: float) -> dict:
        return {"db_timeouts": self.db_timeouts}


class SpringLoom(_DbMixin, RuntimeServer):
    kind = "thread_based"

    def __init__(self, lp_id: int, streams, warmup: float, cores: int | None = 4, db_pool: int | None = 50,
                 db_timeout: float | None = 30000.0, K: int | None = TOMCAT_K, p_pin: float = 0.0,
                 jdk: int = 21, name: str = "loom"):
        super().__init__(lp_id, name, streams, warmup, K=K)
        if not 0.0 <= p_pin <= 1.0:
            raise ValueError("p_pin phải trong [0, 1]")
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
        await self.hold(self.cpu, req["cpu_pre"])     # mount lên carrier, chạy, unmount
        if not await self.io_step(req):               # chờ I/O: virtual thread park, carrier rảnh
            return "error"
        await self.hold(self.cpu, req["cpu_post"])
        return "ok"

    async def _handle_pinned(self, req: dict) -> str:
        """Virtual thread bị ghim: giữ một carrier từ đầu tới cuối, kể cả lúc chờ I/O."""
        if self.cpu is not None:
            await self.cpu.acquire()
        try:
            if req["cpu_pre"] > 0:
                await self.sleep(req["cpu_pre"])
            if not await self.io_step(req):
                return "error"
            if req["cpu_post"] > 0:
                await self.sleep(req["cpu_post"])
            return "ok"
        finally:
            if self.cpu is not None:
                self.cpu.release()

    def extra_results(self, horizon: float) -> dict:
        return {"db_timeouts": self.db_timeouts, "pinned": self.pinned}
