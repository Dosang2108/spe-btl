"""Kịch bản 2: Client gửi song song N yêu cầu con tới N server, so sánh các cơ chế asyncio mà đề nêu.

Mỗi yêu cầu gốc đến Client theo Poisson(lam). Client gửi N yêu cầu con (mỗi server một cái) rồi phối
hợp kết quả theo một cơ chế. Mỗi kết quả trả về phải được Client xử lý trên 1 CPU (FIFO, Exp(mu_c)).
Server i là hàng đợi FIFO một server, Exp(mu_s); với xác suất p_loss phản hồi bị mất (lỗi giao tiếp).
Mỗi yêu cầu con có timeout T tính theo THỜI GIAN MÔ PHỎNG (None = không timeout).

Cơ chế (tham số `mech`):
    future       gửi hết N yêu cầu, rồi await từng future theo THỨ TỰ GỬI, xử lý từng kết quả
    gather       asyncio.gather(*calls, return_exceptions=True): chờ đủ N rồi mới xử lý
    as_completed asyncio.as_completed(calls): xử lý kết quả nào về trước
    taskgroup    asyncio.TaskGroup (Python >= 3.11): mỗi tác vụ con tự xử lý kết quả của mình;
                 một tác vụ lỗi => các tác vụ còn lại bị HUỶ (structured concurrency)
Yêu cầu gốc thành công khi đủ N kết quả hợp lệ.

Đo:
    X              số yêu cầu gốc thành công / đơn vị thời gian
    latency_*      thời gian từ lúc yêu cầu gốc đến tới lúc xử lý xong kết quả cuối cùng
    first_*        thời gian tới khi có kết quả con đầu tiên
    P_fail         tỉ lệ yêu cầu gốc thất bại (timeout / mất phản hồi)
    wasted_frac    phần thời gian server phục vụ yêu cầu con mà yêu cầu gốc ĐÃ thất bại/bị bỏ
    cpu_util       mức bận CPU của Client;  server_util  mức bận trung bình của server

Validation (N=1, p_loss=0, không timeout): Server M/M/1 nối tiếp CPU M/M/1 (định lý Burke)
    => latency_mean = 1/(mu_s - lam) + 1/(mu_c - lam), và mọi cơ chế cho KẾT QUẢ GIỐNG HỆT nhau.
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from common.rng import Streams
from common.stats import Tally, TimeWeighted, mean_ci
from sim.nbloop import NBEventLoop, NBProcess, SimResource, SimTimeout

MECHS = ["future", "gather", "as_completed", "taskgroup"]
CLIENT = 1


class World:
    """Sổ đo lường chung (chỉ để ĐO, logic server không được đọc nó)."""

    def __init__(self):
        self.abandoned: dict[str, float] = {}   # token -> thời điểm yêu cầu gốc bị bỏ
        self.wasted = 0.0
        self.served = 0.0


class Server(NBProcess):
    def __init__(self, lp_id: int, mu_s: float, p_loss: float, streams: Streams, world: World, warmup: float):
        super().__init__(lp_id, name=f"server{lp_id}")
        self.mu_s, self.p_loss, self.rs, self.world, self.warmup = mu_s, p_loss, streams, world, warmup
        self.busy = TimeWeighted()

    def on_message(self, ev) -> bool:
        if ev.event_type == "WARMUP":
            self.busy.reset(self.now)
            return True
        return False

    async def coroutine_run(self):
        while True:
            ev = await self.recv("REQ")
            req = ev.payload
            start = self.now
            self.busy.update(start, 1)
            await self.sleep(self.rs.expo(f"svc:{self.lp_id}", self.mu_s))
            self.busy.update(self.now, 0)
            if start >= self.warmup:
                self.world.served += self.now - start
                t_ab = self.world.abandoned.get(req["token"])
                if t_ab is not None:
                    self.world.wasted += max(0.0, self.now - max(start, t_ab))
            if self.rs.uniform(f"loss:{self.lp_id}") < self.p_loss:
                continue  # phản hồi bị mất trên đường về
            self.send(req["reply_to"], req["token"], {"server": self.lp_id})


class Client(NBProcess):
    def __init__(self, mech: str, n: int, lam: float, mu_c: float, timeout: float | None,
                 streams: Streams, world: World, warmup: float):
        super().__init__(CLIENT, name="client")
        if mech not in MECHS:
            raise ValueError(f"mech phải thuộc {MECHS}")
        if mech == "taskgroup" and not hasattr(asyncio, "TaskGroup"):
            raise RuntimeError("taskgroup cần Python >= 3.11")
        self.mech, self.n, self.lam, self.mu_c, self.timeout = mech, n, lam, mu_c, timeout
        self.rs, self.world, self.warmup = streams, world, warmup
        self.servers = [CLIENT + 1 + i for i in range(n)]
        self.cpu: SimResource | None = None
        self.next_id = 0
        self.latency, self.first = Tally(), Tally()
        self.ok = self.failed = 0
        self.cancelled_subs = 0

    async def coroutine_run(self):
        self.cpu = SimResource(self, 1, "cpu")
        self.send(self.lp_id, "GEN", delay=self.rs.expo("arrival", self.lam))

    def on_message(self, ev) -> bool:
        if ev.event_type == "GEN":
            rid = self.next_id
            self.next_id += 1
            self.spawn(self._request(rid))
            self.send(self.lp_id, "GEN", delay=self.rs.expo("arrival", self.lam))
            return True
        if ev.event_type == "WARMUP":
            self.cpu.busy.reset(self.now)
            return True
        return False

    # ---- một yêu cầu con ----
    def _send_sub(self, rid: int, i: int) -> str:
        token = f"R{rid}.{i}"
        self.send(self.servers[i], "REQ", {"token": token, "reply_to": self.lp_id})
        return token

    async def _await_sub(self, token: str, st: dict):
        ev = await self.recv(token, timeout=self.timeout)
        if st["first"] is None:
            st["first"] = self.now
        return ev

    async def _call(self, rid: int, i: int, st: dict):
        return await self._await_sub(self._send_sub(rid, i), st)

    def _abandon(self, tokens: list[str]) -> None:
        for tok in tokens:
            self.world.abandoned.setdefault(tok, self.now)

    async def _process(self):
        await self.cpu.use(self.rs.expo("cpu", self.mu_c))

    # ---- một yêu cầu gốc ----
    async def _request(self, rid: int):
        t0 = self.now
        st = {"first": None}
        tokens = [f"R{rid}.{i}" for i in range(self.n)]
        ok = True
        if self.mech == "future":
            sent = [self._send_sub(rid, i) for i in range(self.n)]
            for token in sent:
                try:
                    await self._await_sub(token, st)
                except SimTimeout:
                    ok = False
                    break
                await self._process()
        elif self.mech == "gather":
            results = await asyncio.gather(*[self._call(rid, i, st) for i in range(self.n)],
                                           return_exceptions=True)
            if any(isinstance(r, BaseException) for r in results):
                ok = False
            else:
                for _ in results:
                    await self._process()
        elif self.mech == "as_completed":
            for fut in asyncio.as_completed([self._call(rid, i, st) for i in range(self.n)]):
                try:
                    await fut          # luôn await hết để không bỏ sót lỗi của tác vụ con
                except SimTimeout:
                    if ok:
                        ok = False
                        self._abandon(tokens)  # yêu cầu gốc thất bại từ lúc này
                    continue
                if ok:
                    await self._process()
        else:  # taskgroup
            async def child(i):
                await self._call(rid, i, st)
                await self._process()
            tasks = []
            try:
                async with asyncio.TaskGroup() as tg:
                    tasks = [tg.create_task(child(i)) for i in range(self.n)]
            except BaseException as exc:  # ExceptionGroup (Python >= 3.11)
                if not _only_timeouts(exc):
                    raise
                ok = False
                self.cancelled_subs += sum(1 for t in tasks if t.cancelled())
        if not ok:
            self._abandon(tokens)
        if t0 < self.warmup:
            return
        if ok:
            self.ok += 1
            self.latency.add(self.now - t0)
            self.first.add(st["first"] - t0)
        else:
            self.failed += 1


def _only_timeouts(exc: BaseException) -> bool:
    subs = getattr(exc, "exceptions", None)
    if subs is None:
        return isinstance(exc, SimTimeout)
    return all(_only_timeouts(e) for e in subs)


def run(mech: str = "gather", n: int = 3, lam: float = 0.3, mu_s: float = 1.0, mu_c: float = 5.0,
        p_loss: float = 0.0, timeout: float | None = None, horizon: float = 20000.0,
        warmup: float = 1000.0, seed: int = 1) -> dict:
    rs = Streams(seed)
    world = World()
    loop = NBEventLoop(end_time=horizon)
    client = Client(mech, n, lam, mu_c, timeout, rs, world, warmup)
    servers = [Server(sid, mu_s, p_loss, rs, world, warmup) for sid in client.servers]
    loop.add(client, *servers)
    if warmup > 0:
        for lp in [client, *servers]:
            lp.send(lp.lp_id, "WARMUP", delay=warmup)
    stats = loop.run()
    span = horizon - warmup
    total = client.ok + client.failed
    return dict(
        X=client.ok / span, latency_mean=client.latency.mean(), latency_p95=client.latency.quantile(0.95),
        first_mean=client.first.mean(), P_fail=client.failed / total if total else 0.0,
        wasted_frac=world.wasted / world.served if world.served else 0.0,
        cpu_util=client.cpu.busy.mean(horizon),
        server_util=sum(s.busy.mean(horizon) for s in servers) / n,
        cancelled_subs=client.cancelled_subs, completed=client.ok,
        events=stats["events_processed"], wall_time=stats["wall_time"],
    )


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Fan-out N yêu cầu con: so sánh các cơ chế asyncio")
    p.add_argument("--mech", default="all", help=f"một trong {MECHS} hoặc all")
    p.add_argument("--n", type=int, default=3)
    p.add_argument("--lam", type=float, default=0.3)
    p.add_argument("--mu-s", type=float, default=1.0)
    p.add_argument("--mu-c", type=float, default=5.0)
    p.add_argument("--p-loss", type=float, default=0.0)
    p.add_argument("--timeout", type=float, default=None)
    p.add_argument("--horizon", type=float, default=20000.0)
    p.add_argument("--warmup", type=float, default=1000.0)
    p.add_argument("--reps", type=int, default=5)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args(argv)
    mechs = MECHS if a.mech == "all" else [a.mech]
    if "taskgroup" in mechs and not hasattr(asyncio, "TaskGroup"):
        print(f"Bỏ qua taskgroup: Python {sys.version.split()[0]} < 3.11")
        mechs = [m for m in mechs if m != "taskgroup"]
    cols = ["X", "latency_mean", "latency_p95", "first_mean", "P_fail", "wasted_frac", "cpu_util", "server_util"]
    print(f"{'mech':<14}" + "".join(f"{c:>14}" for c in cols))
    for mech in mechs:
        runs = [run(mech, a.n, a.lam, a.mu_s, a.mu_c, a.p_loss, a.timeout, a.horizon, a.warmup, a.seed + i)
                for i in range(a.reps)]
        cells = []
        for c in cols:
            m, h = mean_ci([r[c] for r in runs])
            cells.append(f"{m:>8.4f}±{h:<5.3f}")
        print(f"{mech:<14}" + "".join(f"{x:>14}" for x in cells))
    if a.n == 1 and a.p_loss == 0 and a.timeout is None:
        ref = 1 / (a.mu_s - a.lam) + 1 / (a.mu_c - a.lam)
        print(f"\nGiải tích (N=1, tandem M/M/1 -> M/M/1): latency_mean = {ref:.5f}")


if __name__ == "__main__":
    main()
