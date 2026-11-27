"""Client LP sinh tải open-loop cho các mô hình runtime (mục 4 và 5.1 của đề).

Mỗi request gốc đến theo Poisson(lam) (đơn vị: request/ms) và là MỘT tác vụ asyncio riêng (spawn). Client
không chờ request trước xong mới sinh request sau (open-loop), nên tải không bị server "kìm" lại.

Mỗi request gốc gọi `calls` lời gọi con tới server. Mỗi lời gọi con mang nhu cầu tài nguyên do CLIENT lấy
mẫu (cùng seed => cùng workload cho mọi runtime, chỉ mô hình server khác):
    cpu   ~ Exp(trung bình cpu_mean ms) khi cpu_cv2 = 1; cpu_cv2 > 1: hyperexponential H2 "cân bằng trung bình"
          (cùng trung bình cpu_mean, hệ số biến thiên bình phương = cpu_cv2; xem _h2_params);
          chia cpu_pre = (1 - post_frac) * cpu, cpu_post = post_frac * cpu
    io    ~ Exp(trung bình io_mean ms); io_mean = 0 nghĩa là không có I/O
    io_kind = "fs" (file, crypto) với xác suất p_fs; còn lại là I/O mạng:
              "db" (truy vấn DB, đi qua pool kết nối) với xác suất p_db, ngược lại "http" (gọi dịch vụ khác)
Hoàn tất của mỗi lời gọi con là một asyncio.Future (NBProcess.recv) được set khi response đến; timeout tính
bằng THỜI GIAN MÔ PHỎNG (event __TIMER__), không dùng asyncio.wait_for.

Cách phối hợp các lời gọi con (`mech`), đúng các cơ chế đề nêu:
    future        gửi hết, rồi await từng Future theo thứ tự gửi
    gather        asyncio.gather(..., return_exceptions=True)
    as_completed  asyncio.as_completed(...): xử lý lời gọi nào xong trước
    taskgroup     asyncio.TaskGroup: một lời gọi lỗi thì HUỶ các lời gọi còn lại (Python >= 3.11)
Với calls=1 bốn cơ chế cho kết quả giống hệt nhau (test).

Kết quả request gốc: ok nếu mọi lời gọi con ok; ngược lại theo thứ tự ưu tiên timeout > reject > error.

Cách khởi chạy (`launcher`): "run" (asyncio.run), "runner" (asyncio.Runner), "custom"
(asyncio.new_event_loop). Cùng seed => metric mô phỏng giống hệt nhau (xem sim/launch.py).

Ví dụ:
    python manage.py runtime --runtime node --lam 0.5
    python manage.py runtime --runtime main --lam 0.9 --reps 3   (5 hệ thống chính)
    python manage.py runtime --runtime all --lam 0.9 --reps 3    (thêm 3 mốc so sánh)
    Mặc định lấy workload và tham số runtime từ experiments/configs/runtime_compare_v2.json (--config),
    nên chạy tay cho cùng cấu hình với thí nghiệm; cờ gõ trên dòng lệnh được ưu tiên. File v2 bật chia
    thời gian của kernel thread (py_*, spring).
    --cpu-cv2 10: CPU biến thiên mạnh (H2), nơi chia thời gian khác chạy tới khi xong (xem models/runtimes/README.md).
    --config none: bỏ file cấu hình, dùng mặc định trong registry.py.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import sys

from common.rng import Streams
from common.stats import Tally, mean_ci
from models.runtimes.registry import BASELINES, COMPARED, RUNTIMES, group_of, make_runtime
from sim.launch import LAUNCHERS, launch
from sim.nbloop import NBEventLoop, NBProcess, SimTimeout

MECHS = ["future", "gather", "as_completed", "taskgroup"]
CLIENT, SERVER = 1, 2
_PRIORITY = {"timeout": 0, "reject": 1, "error": 2}


def _h2_params(mean: float, cv2: float) -> tuple[float, float, float]:
    """H2 "cân bằng trung bình" (balanced means) với trung bình `mean` và hệ số biến thiên bình phương cv2 > 1.

    r = sqrt((cv2 - 1) / (cv2 + 1)), p1 = (1 + r) / 2, p2 = 1 - p1;
    nhánh 1 (xác suất p1): Exp trung bình m1 = mean / (2 p1); nhánh 2: Exp trung bình m2 = mean / (2 p2).
    Kiểm tra: E[S] = p1 m1 + p2 m2 = mean; E[S^2] = 2 p1 m1^2 + 2 p2 m2^2 = mean^2 / (2 p1 p2)
    = mean^2 (1 + cv2), nên cv2 = E[S^2] / E[S]^2 - 1 đúng bằng tham số (p1 p2 = (1 - r^2) / 4 = 1 / (2 (cv2 + 1))).
    Dạng chuẩn trong sách hàng đợi (vd Bolch và cộng sự, Queueing Networks and Markov Chains). Giá trị cv2
    không có số đo: chỉ là factor quét.
    """
    r = math.sqrt((cv2 - 1.0) / (cv2 + 1.0))
    p1 = 0.5 * (1.0 + r)
    return p1, mean / (2.0 * p1), mean / (2.0 * (1.0 - p1))


class CallFailed(Exception):
    def __init__(self, status: str):
        super().__init__(status)
        self.status = status


class LoadClient(NBProcess):
    def __init__(self, lam: float, cpu_mean: float, io_mean: float, p_fs: float, p_db: float,
                 post_frac: float, timeout: float | None, calls: int, mech: str, streams: Streams,
                 warmup: float, cpu_cv2: float = 1.0, err_p: float = 0.0, series_bin: float | None = None):
        super().__init__(CLIENT, name="client")
        if lam <= 0:
            raise ValueError("lam phải > 0")
        if cpu_mean < 0 or io_mean < 0:
            raise ValueError("cpu_mean, io_mean phải >= 0")
        if not all(0.0 <= x <= 1.0 for x in (p_fs, p_db, post_frac)):
            raise ValueError("p_fs, p_db, post_frac phải trong [0, 1]")
        if calls < 1:
            raise ValueError("calls phải >= 1")
        if mech not in MECHS:
            raise ValueError(f"mech phải thuộc {MECHS}")
        if mech == "taskgroup" and not hasattr(asyncio, "TaskGroup"):
            raise RuntimeError("taskgroup cần Python >= 3.11")
        if not 0.0 <= err_p <= 1.0:
            raise ValueError("err_p phải trong [0, 1]")
        if series_bin is not None and series_bin <= 0:
            raise ValueError("series_bin phải > 0 (ms) hoặc None")
        self.err_p, self.series_bin = err_p, series_bin
        if cpu_cv2 < 1.0:
            raise ValueError("cpu_cv2 phải >= 1 (1 = Exp; < 1 chưa hỗ trợ)")
        self.cpu_cv2 = cpu_cv2
        self._h2 = _h2_params(cpu_mean, cpu_cv2) if cpu_cv2 > 1.0 else None
        self.lam, self.cpu_mean, self.io_mean = lam, cpu_mean, io_mean
        self.p_fs, self.p_db, self.post_frac, self.timeout = p_fs, p_db, post_frac, timeout
        self.calls, self.mech, self.rs, self.warmup = calls, mech, streams, warmup
        self.next_id = 0
        self._dead: set[str] = set()     # token đã bỏ (timeout/huỷ): response đến muộn bị loại
        self.latency = Tally()
        # t_s theo design: mọi response server trả về (ok, error, cả response đến muộn sau timeout);
        # không tính reject và request chưa xong khi hết mô phỏng. t0 lưu theo token tới khi có response.
        self.ts = Tally()
        self._t0: dict[str, float] = {}
        self.series: dict[int, list[float]] = {}   # khoảng thời điểm đến -> [tổng t_s, số mẫu] (cả warm-up)
        self.arrivals = 0                # request gốc đến sau warm-up (để kiểm tra bảo toàn)
        self.outcome = {"ok": 0, "timeout": 0, "reject": 0, "error": 0}
        self.late = 0
        self.cancelled_calls = 0

    # ---- sinh tải ----
    async def coroutine_run(self) -> None:
        self.send(self.lp_id, "GEN", delay=self.rs.expo("arrival", self.lam))

    def on_message(self, ev) -> bool:
        if ev.event_type == "GEN":
            if self.now >= self.warmup:
                self.arrivals += 1
            rid = self.next_id
            self.next_id += 1
            self.spawn(self._request(rid))          # mỗi request gốc là một tác vụ asyncio
            self.send(self.lp_id, "GEN", delay=self.rs.expo("arrival", self.lam))
            return True
        if ev.event_type in self._dead:
            self._dead.discard(ev.event_type)
            self.late += 1
            self._record_ts(ev.event_type, ev.payload["status"])   # response muộn vẫn là việc server đã làm xong
            return True
        if ev.event_type == "WARMUP":
            return True
        return False

    def _demand(self) -> dict:
        if self.cpu_mean <= 0:
            cpu = 0.0
        elif self.cpu_cv2 == 1.0:
            cpu = self.rs.expo("cpu", 1.0 / self.cpu_mean)              # như cũ, không rút thêm số
        else:
            p1, m1, m2 = self._h2
            m = m1 if self.rs.uniform("cpu_branch") < p1 else m2         # luồng riêng, chỉ dùng khi cpu_cv2 > 1
            cpu = self.rs.expo("cpu", 1.0 / m)                           # vẫn đúng 1 số của luồng "cpu" mỗi lời gọi
        io = self.rs.expo("io", 1.0 / self.io_mean) if self.io_mean > 0 else 0.0
        u_fs, u_db = self.rs.uniform("io_kind"), self.rs.uniform("io_db")  # luôn rút cả hai: giữ CRN
        kind = "fs" if u_fs < self.p_fs else ("db" if u_db < self.p_db else "http")
        is_error = self.rs.uniform("io_err") < self.err_p   # luồng riêng, luôn rút: giữ CRN giữa các mức err_p
        return {"cpu_pre": cpu * (1.0 - self.post_frac), "cpu_post": cpu * self.post_frac,
                "io": io, "io_kind": kind, "is_error": is_error}

    def _record_ts(self, token: str, status: str) -> None:
        t0 = self._t0.pop(token, None)
        if t0 is None or status == "reject":
            return
        ts = self.now - t0
        if t0 >= self.warmup:
            self.ts.add(ts)
        if self.series_bin is not None:
            cell = self.series.setdefault(int(t0 // self.series_bin), [0.0, 0])
            cell[0] += ts
            cell[1] += 1

    # ---- một lời gọi con ----
    def _send_call(self, rid: int, i: int, t0: float) -> str:
        token = f"T{rid}.{i}"
        self._t0[token] = t0
        self.send(SERVER, "REQ", {"token": token, "reply_to": self.lp_id, "t0": t0, **self._demand()})
        return token

    async def _await_call(self, token: str) -> str:
        try:
            ev = await self.recv(token, timeout=self.timeout)   # Future + hẹn giờ theo thời gian mô phỏng
        except SimTimeout:
            self._dead.add(token)
            raise CallFailed("timeout") from None
        except asyncio.CancelledError:
            self._dead.add(token)   # bị TaskGroup huỷ, hoặc mô phỏng kết thúc
            raise
        finally:
            if not self._waiters.get(token):
                self._waiters.pop(token, None)
            if not self._mailbox.get(token):
                self._mailbox.pop(token, None)
        status = ev.payload["status"]
        self._record_ts(token, status)
        if status != "ok":
            raise CallFailed(status)
        return status

    # ---- một request gốc ----
    async def _request(self, rid: int) -> None:
        t0 = self.now
        tokens = [self._send_call(rid, i, t0) for i in range(self.calls)]
        failures: list[str] = []
        if self.mech == "future":
            for tok in tokens:
                try:
                    await self._await_call(tok)
                except CallFailed as e:
                    failures.append(e.status)
        elif self.mech == "gather":
            res = await asyncio.gather(*[self._await_call(t) for t in tokens], return_exceptions=True)
            for r in res:
                if isinstance(r, CallFailed):
                    failures.append(r.status)
                elif isinstance(r, BaseException):
                    raise r
        elif self.mech == "as_completed":
            for fut in asyncio.as_completed([self._await_call(t) for t in tokens]):
                try:
                    await fut
                except CallFailed as e:
                    failures.append(e.status)
        else:  # taskgroup
            tasks: list[asyncio.Task] = []
            try:
                async with asyncio.TaskGroup() as tg:
                    tasks = [tg.create_task(self._await_call(t)) for t in tokens]
            except Exception as exc:  # ExceptionGroup; CancelledError (hết mô phỏng) vẫn được ném tiếp
                failures.extend(_statuses(exc))
                if t0 >= self.warmup:   # lời gọi anh em bị TaskGroup huỷ vì một lời gọi lỗi
                    self.cancelled_calls += sum(1 for t in tasks if t.cancelled())
        if t0 < self.warmup:
            return
        if failures:
            self.outcome[min(failures, key=_PRIORITY.__getitem__)] += 1
        else:
            self.outcome["ok"] += 1
            self.latency.add(self.now - t0)


def _statuses(exc: BaseException) -> list[str]:
    """Lấy trạng thái lỗi từ ExceptionGroup của TaskGroup; lỗi lạ (bug) được ném lại, không nuốt."""
    subs = getattr(exc, "exceptions", None)
    if subs is None:
        if isinstance(exc, CallFailed):
            return [exc.status]
        raise exc
    out: list[str] = []
    for e in subs:
        out.extend(_statuses(e))
    return out


def run(runtime: str = "node", lam: float = 0.5, cpu_mean: float = 1.0, io_mean: float = 10.0,
        p_fs: float = 0.0, p_db: float = 1.0, post_frac: float = 0.0, timeout: float | None = None,
        calls: int = 1, mech: str = "gather", horizon: float = 5000.0, warmup: float = 500.0,
        seed: int = 1, launcher: str = "run", runtime_params: dict | None = None,
        cpu_cv2: float = 1.0, err_p: float = 0.0, machine_cores: int = 4,
        series_bin: float | None = None, **params) -> dict:
    """Chạy một lần: client open-loop + một mô hình runtime. Trả dict metric (một dòng CSV).

    runtime_params: {tên runtime: {tham số}} cho file cấu hình chung nhiều runtime;
    cpu_cv2: hệ số biến thiên bình phương của nhu cầu CPU (workload): 1 = Exp như cũ, > 1 = H2 cân bằng.
    err_p: xác suất một lời gọi I/O lỗi (request vẫn chạy hết CPU, I/O, CPU rồi server trả "error");
    machine_cores: số core của máy, mẫu số của u_core = tổng thời gian bận của trạm CPU / (cores x thời gian đo);
    series_bin: độ rộng khoảng (ms) của chuỗi t_s theo thời điểm đến (để chọn warm-up); None = không ghi.
    Khi có series_bin, kết quả có thêm khoá "_series" (danh sách (bin_start, ts_mean, n)); run_matrix tách
    khoá này ra file riêng, không ghi vào CSV chính.
    **params: tham số runtime ghi đè trực tiếp (vd threads=3, cores=None, quantum=2.25).
    """
    rs = Streams(seed)
    loop = NBEventLoop(end_time=horizon)  # bucket_width = bk.safe_bucket_width(horizon) (lỗi B1)
    client = LoadClient(lam, cpu_mean, io_mean, p_fs, p_db, post_frac, timeout, calls, mech, rs, warmup,
                        cpu_cv2=cpu_cv2, err_p=err_p, series_bin=series_bin)
    rt_params = {**(runtime_params or {}).get(runtime, {}), **params}
    server = make_runtime(runtime, SERVER, rs, warmup, **rt_params)
    loop.add(client, server)
    if warmup > 0:
        for lp in (client, server):
            lp.send(lp.lp_id, "WARMUP", delay=warmup)
    stats = launch(loop, launcher)
    span = horizon - warmup
    out = client.outcome
    finished = sum(out.values())
    n = client.arrivals
    res = dict(
        group=group_of(runtime),
        X=out["ok"] / span,
        X_all=finished / span,
        latency_mean=client.latency.mean(),
        latency_p95=client.latency.quantile(0.95),
        latency_p99=client.latency.quantile(0.99),
        ts_mean=client.ts.mean(),
        ts_p99=client.ts.quantile(0.99),
        ts_std=client.ts.std(),
        ts_n=client.ts.n,
        P_timeout=out["timeout"] / n if n else 0.0,
        P_reject=out["reject"] / n if n else 0.0,
        P_error=out["error"] / n if n else 0.0,
        arrivals=n, ok=out["ok"], timeouts=out["timeout"], rejects=out["reject"], errors=out["error"],
        in_flight=n - finished, late_responses=client.late, cancelled_calls=client.cancelled_calls,
    )
    res.update(server.results(horizon))
    if machine_cores:
        res["u_core"] = res.get("busy_cpu", float("nan")) / machine_cores
    if series_bin is not None:
        res["_series"] = [(b * series_bin, tot / n, n) for b, (tot, n) in sorted(client.series.items())]
    res["events"] = stats["events_processed"]
    res["wall_time"] = stats["wall_time"]
    return res


DEFAULT_CONFIG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "experiments", "configs", "runtime_compare_v2.json")
# khoá trong "fixed" của file cấu hình -> tên tham số dòng lệnh (dest của argparse)
CONFIG_KEYS = ("cpu_mean", "cpu_cv2", "post_frac", "io_mean", "p_fs", "p_db", "timeout", "calls", "mech", "launcher",
               "horizon", "warmup", "err_p")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Client open-loop + mô hình DES của asyncio, Node.js, Bun, Python bỏ GIL, Spring Loom")
    p.add_argument("--runtime", default="all", help=f"một trong {list(RUNTIMES)}; main (= {COMPARED}); all (= main + {BASELINES})")
    p.add_argument("--lam", type=float, default=0.5, help="request/ms")
    p.add_argument("--cpu-mean", type=float, default=1.0, help="ms")
    p.add_argument("--cpu-cv2", type=float, default=1.0,
                   help="hệ số biến thiên bình phương của CPU; 1 = mũ, > 1 = H2")
    p.add_argument("--io-mean", type=float, default=10.0, help="ms")
    p.add_argument("--p-fs", type=float, default=0.1)
    p.add_argument("--p-db", type=float, default=1.0, help="phần I/O mạng là truy vấn DB (còn lại là HTTP)")
    p.add_argument("--post-frac", type=float, default=0.2)
    p.add_argument("--err-p", type=float, default=0.0, help="xác suất lỗi I/O của mỗi lời gọi")
    p.add_argument("--timeout", type=float, default=1000.0, help="ms, thời gian mô phỏng")
    p.add_argument("--calls", type=int, default=1)
    p.add_argument("--mech", choices=MECHS, default="gather")
    p.add_argument("--launcher", choices=LAUNCHERS, default="run")
    p.add_argument("--horizon", type=float, default=5000.0)
    p.add_argument("--warmup", type=float, default=500.0)
    p.add_argument("--reps", type=int, default=3)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--config", default=DEFAULT_CONFIG,
                   help="file cấu hình thí nghiệm lấy workload + runtime_params ('none' để bỏ)")
    a = p.parse_args(argv)
    runtime_params = None
    if a.config and a.config.lower() != "none":
        with open(a.config, encoding="utf-8") as f:
            fixed = json.load(f).get("fixed", {})
        runtime_params = fixed.get("runtime_params")
        # giá trị trong file thành mặc định mới; cờ gõ trên dòng lệnh vẫn ghi đè
        p.set_defaults(**{k: fixed[k] for k in CONFIG_KEYS if k in fixed})
        a = p.parse_args(argv)
        print(f"cấu hình: {os.path.relpath(a.config)} (io_mean={a.io_mean}, cpu_cv2={a.cpu_cv2}, p_fs={a.p_fs}, p_db={a.p_db}, "
              f"horizon={a.horizon}, warmup={a.warmup})")
    if a.mech == "taskgroup" and not hasattr(asyncio, "TaskGroup"):
        sys.exit(f"taskgroup cần Python >= 3.11 (đang chạy {sys.version.split()[0]})")
    names = {"main": COMPARED, "all": COMPARED + BASELINES}.get(a.runtime, [a.runtime])
    cols = ["X", "ts_mean", "ts_p99", "latency_mean", "P_timeout", "P_reject", "P_error", "u_core"]
    print(f"{'runtime':<14}" + "".join(f"{c:>16}" for c in cols))
    for name in names:
        runs = [run(name, a.lam, a.cpu_mean, a.io_mean, a.p_fs, a.p_db, a.post_frac, a.timeout, a.calls,
                    a.mech, a.horizon, a.warmup, a.seed + i, a.launcher, runtime_params=runtime_params,
                    cpu_cv2=a.cpu_cv2, err_p=a.err_p)
                for i in range(a.reps)]
        cells = []
        for c in cols:
            m, h = mean_ci([r.get(c, float("nan")) for r in runs])
            cells.append(f"{m:>9.4f}±{h:<6.3f}")
        print(f"{name:<14}" + "".join(f"{x:>16}" for x in cells))


if __name__ == "__main__":
    main()
