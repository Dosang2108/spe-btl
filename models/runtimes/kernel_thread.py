"""Multi kernel thread: Bun (nhiều Worker), Python bỏ GIL (3.13t), Python có GIL, Spring tắt virtual thread (TV2, TV3).

Đơn vị thời gian: ms. Nguồn của từng giả định ghi trong models/runtimes/README.md (mục "Giả định").
Điểm chung: nhiều kernel thread do hệ điều hành lập lịch, cùng chia `cores` core (trạm c = cores).
CPU: kernel thread bị OS chia thời gian: quantum=q => round-robin lượng tử q ms (GIL: sys.getswitchinterval()
= 5 ms; Linux: lát của EEVDF, 2.25 ms với 4 core). quantum=None => FIFO, chạy tới khi xong (mặc định của lớp
và của registry; bật bằng file cấu hình runtime_compare_v2.json). Đây là xấp xỉ: một hàng chung cho mọi core
(Linux thật có runqueue mỗi core), thread nhận GIL tiếp theo do OS chọn (mô hình xếp cuối hàng).
Round-robin chỉ có ở mode="blocking" và SpringPlatformThreads; Bun (mode="loop") chạy callback tới khi xong.

1. KernelThreadRuntime, mode="blocking"  (Python threading: py_nogil, py_gil)
       threads=None: mỗi request một thread mới (http.server.ThreadingHTTPServer, mặc định)
       threads=N   : thread pool N thread (ThreadPoolExecutor), request chờ thread rảnh
       REQ -> [threads: c = threads] -- mỗi request giữ 1 thread tới khi trả lời
              trong lúc giữ thread:  CPU -> I/O (thread bị chặn) -> CPU
              CPU: gil=False (bản free-threaded) => trạm `cores` server
                   gil=True  (bản thường)        => trạm 1 server: chỉ một thread chạy bytecode
              I/O: thread chờ io ms, KHÔNG giữ GIL và không dùng core; "db" qua io_pool nếu có
   Ca suy biến: cores=None, gil=False, io=0  =>  M/M/c với c = threads.
                threads=None, gil=False, io=0 =>  M/M/c với c = cores.
                gil=True, io=0               =>  M/M/1 (GIL là trạm 1 server, mọi thread xếp hàng ở đó).
                cpu=0, I/O mạng              =>  M/M/c với c = threads, thời gian phục vụ = io.
                quantum, phục vụ mũ          =>  như FIFO về L, W, U (mọi kỷ luật bảo toàn công việc, không
                                                 dùng cỡ job, cùng một quá trình sinh-tử).
                gil=True, quantum -> 0, io=0 =>  M/G/1-PS: W = E[S] / (1 - rho), không phụ thuộc phân phối.
                gil=True, 1 server, mọi quantum => u_cpu bằng FIFO (bảo toàn công việc).
                spawn_cost = s (threads=None, gil=True, io=0, quantum=None) => M/G/1 với phục vụ S + s.
       spawn_cost (ms CPU, mặc định 0): chỉ khi mỗi request một thread MỚI (threads=None). Thread phải được
       tạo xong rồi mới chạy code xử lý, nên chi phí cộng vào lượt CPU ĐẦU của request (cùng một lần hold,
       trên cùng trạm CPU: GIL với gil=True, core với gil=False). KHÔNG nhân cpu_scale: đây là chi phí tuyệt
       đối của OS và runtime (sẽ đo riêng ở bench/, vấn đề #23), còn cpu_scale hiệu chỉnh tốc độ chạy code ứng
       dụng; nhân cả hai là tính trùng hiệu chỉnh. Thread pool (threads=N) dùng lại thread nên không có chi
       phí này. Xấp xỉ: thật ra thread chính gọi Thread.start() nên chi phí nằm trên thread chính, và còn
       chi phí bộ nhớ stack, huỷ thread; mô hình gộp thành một lượng CPU cố định ở đầu request.

2. KernelThreadRuntime, mode="loop"  (Bun với `threads` Worker, mỗi Worker là một kernel thread có
   event loop riêng)
       REQ --dispatch rr | random--> thread i
              [event loop của thread i: 1 server] giữ trong lúc chạy cpu, và cpu cần một core:
                  [cores: c = cores, chung cho mọi thread]
              -> I/O "http": trạm trễ; "db": io_pool (None = trạm trễ); "fs": thread pool CHUNG c = pool_size
              -> [event loop của thread i] cpu_post -> trả lời
       Khác Node.js cluster: thread nằm chung một process và số thread ĐƯỢC vượt số core (thread chờ core).
       Mọi khác biệt về tốc độ của Bun là tham số (cpu_scale, io_scale), không đoán.
   Ca suy biến: threads=1            =>  trùng mô hình event loop 1 process (node).
                threads=N, cores=1, io=0 => W giống M/M/1 (một core, phục vụ không phụ thuộc cỡ job).
                threads=N, cores=None, dispatch="random", io=0 => N hàng M/M/1 độc lập, mỗi hàng lam/N.

3. SpringPlatformThreads (spring.threads.virtual.enabled=false): mỗi request một kernel thread của
   Tomcat. Là mốc so sánh cho Loom (virtual_thread.py) trên cùng ứng dụng.
       REQ -> [Tomcat: c = threads, sức chứa hệ thống K] -- giữ thread tới khi trả lời
              CPU (cores, chia thời gian theo quantum của Linux nếu có) -> I/O -> CPU (như trước)
              I/O "db": xin kết nối Hikari (db_pool, chờ tối đa db_timeout -> lỗi), giữ kết nối io ms
              I/O "http", "fs": thread bị chặn io ms
   Ca suy biến: cores=None, io=0  =>  M/M/c/K với c = threads (K=None: M/M/c).
   Không có spawn_cost: Tomcat dùng thread pool (dùng lại thread). Trạm threads luôn FIFO; request giữ thread
   suốt, kể cả lúc đứng trong hàng round-robin của CPU.
"""
from __future__ import annotations

import itertools

from models.runtimes.base import DbMixin, RuntimeServer, check_scales

TOMCAT_MAX_CONNECTIONS = 8192   # Tomcat NIO maxConnections mặc định
TOMCAT_ACCEPT_COUNT = 100       # Tomcat acceptCount mặc định
TOMCAT_K = TOMCAT_MAX_CONNECTIONS + TOMCAT_ACCEPT_COUNT

MODES = ("blocking", "loop")


def _check_quantum(quantum: float | None) -> None:
    if quantum is not None and quantum <= 0:
        raise ValueError("quantum phải > 0 (ms) hoặc None (FIFO)")


class KernelThreadRuntime(RuntimeServer):
    kind = "kernel_thread"

    def __init__(self, lp_id: int, streams, warmup: float, threads: int | None = None, cores: int | None = 4,
                 mode: str = "blocking", gil: bool = False, pool_size: int = 4, io_pool: int | None = None,
                 dispatch: str = "rr", cpu_scale: float = 1.0, io_scale: float = 1.0,
                 quantum: float | None = None, spawn_cost: float = 0.0, K: int | None = None,
                 name: str = "kthreads"):
        super().__init__(lp_id, name, streams, warmup, K=K)
        if threads is not None and threads < 1:
            raise ValueError("threads phải >= 1 hoặc None (mỗi request một thread)")
        if mode == "loop" and threads is None:
            raise ValueError("mode='loop' cần số thread (số Worker) cụ thể")
        if mode not in MODES:
            raise ValueError(f"mode phải là một trong {MODES}")
        if gil and mode == "loop":
            raise ValueError("gil=True chỉ dùng với mode='blocking' (event loop trên mỗi thread chưa có GIL)")
        if dispatch not in ("rr", "random"):
            raise ValueError("dispatch phải là 'rr' hoặc 'random'")
        if cpu_scale <= 0 or io_scale <= 0:
            raise ValueError("cpu_scale, io_scale phải > 0")
        _check_quantum(quantum)
        if quantum is not None and mode == "loop":
            raise ValueError("quantum chỉ dùng với mode='blocking'; mode='loop' (Bun) chạy mỗi callback tới khi "
                             "xong, chưa mô hình hoá chia thời gian khi số Worker vượt số core")
        if spawn_cost < 0:
            raise ValueError("spawn_cost phải >= 0 (ms)")
        if spawn_cost > 0 and (threads is not None or mode == "loop"):
            raise ValueError("spawn_cost chỉ dùng khi mỗi request một thread mới (mode='blocking', "
                             "threads=None); thread pool dùng lại thread")
        self.n_threads, self.mode, self.gil, self.dispatch = threads, mode, gil, dispatch
        self.quantum, self.spawn_cost = quantum, spawn_cost
        self.cpu_scale, self.io_scale = cpu_scale, io_scale
        # GIL: chỉ một thread chạy bytecode Python tại một thời điểm => trạm CPU 1 server.
        self.cpu = self.resource("cpu", 1 if gil else cores)
        self.io = self.resource("io", io_pool)
        if mode == "blocking":
            self.threads = self.resource("threads", threads)   # None: không giới hạn
        else:
            self.loops = [self.resource("loop", 1) for _ in range(threads)]
            self.pool = self.resource("pool", pool_size)
            self._rr = itertools.count()

    def _pick(self) -> int:
        if self.n_threads == 1:
            return 0
        if self.dispatch == "rr":
            return next(self._rr) % self.n_threads
        return min(int(self.rs.uniform(f"dispatch:{self.name}") * self.n_threads), self.n_threads - 1)

    async def handle(self, req: dict) -> str:
        if self.mode == "blocking":
            return await self._handle_blocking(req)
        return await self._handle_loop(req)

    async def _handle_blocking(self, req: dict) -> str:
        if self.threads is not None:
            await self.threads.acquire()
        try:
            pre = req["cpu_pre"] * self.cpu_scale
            if self.spawn_cost > 0:   # = 0 thì không cộng gì: giống hệt từng chữ số, không thêm event
                pre = self.spawn_cost + pre   # tạo thread rồi mới chạy: một lần hold, không nhân cpu_scale
            await self.hold(self.cpu, pre, self.quantum)
            io = req["io"] * self.io_scale
            if io > 0:   # thread bị chặn; không giữ GIL, không dùng core
                await self.hold(self.io if req["io_kind"] == "db" else None, io)
            await self.hold(self.cpu, req["cpu_post"] * self.cpu_scale, self.quantum)
            return "ok"
        finally:
            if self.threads is not None:
                self.threads.release()

    async def _run_on_loop(self, w: int, dt: float) -> None:
        """Chạy callback dt ms trên event loop của thread w; thread đó cần thêm một core để chạy."""
        if dt <= 0:
            return
        loop = self.loops[w]
        await loop.acquire()
        try:
            await self.hold(self.cpu, dt)
        finally:
            loop.release()

    async def _handle_loop(self, req: dict) -> str:
        w = self._pick()
        await self._run_on_loop(w, req["cpu_pre"] * self.cpu_scale)
        io = req["io"] * self.io_scale
        if io > 0:
            if req["io_kind"] == "fs":
                await self.hold(self.pool, io)    # thread pool chung của process
            elif req["io_kind"] == "db":
                await self.hold(self.io, io)      # None -> trạm trễ
            else:
                await self.sleep(io)              # http: trạm trễ
        await self._run_on_loop(w, req["cpu_post"] * self.cpu_scale)
        return "ok"


class SpringPlatformThreads(DbMixin, RuntimeServer):
    kind = "kernel_thread"

    def __init__(self, lp_id: int, streams, warmup: float, threads: int = 200, cores: int | None = 4,
                 db_pool: int | None = 50, db_timeout: float | None = 30000.0, K: int | None = TOMCAT_K,
                 cpu_scale: float = 1.0, io_scale: float = 1.0, quantum: float | None = None,
                 name: str = "spring"):
        super().__init__(lp_id, name, streams, warmup, K=K)
        if K is not None and K < threads:
            raise ValueError("K phải >= threads")
        check_scales(cpu_scale, io_scale)
        _check_quantum(quantum)
        self.cpu_scale, self.io_scale, self.quantum = cpu_scale, io_scale, quantum
        self.threads = self.resource("threads", threads)
        self.cpu = self.resource("cpu", cores)
        self.db = self.resource("db", db_pool)
        self.db_timeout = db_timeout
        self.db_timeouts = 0

    async def handle(self, req: dict) -> str:
        await self.threads.acquire()          # chờ thread Tomcat (hàng chờ của connector)
        try:
            await self.hold(self.cpu, req["cpu_pre"] * self.cpu_scale, self.quantum)
            if not await self.io_step(req, req["io"] * self.io_scale):   # I/O chặn: thread vẫn bị giữ
                return "error"
            await self.hold(self.cpu, req["cpu_post"] * self.cpu_scale, self.quantum)
            return "ok"
        finally:
            self.threads.release()

    def extra_results(self, horizon: float) -> dict:
        return {"db_timeouts": self.db_timeouts}
