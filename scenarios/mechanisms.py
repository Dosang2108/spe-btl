"""Kịch bản 3: ba cơ chế bất đồng bộ giảng viên bổ sung trên diễn đàn (12/11).

1. callback  : server thuần event-driven. Không có coroutine nào chờ; mọi xử lý nằm trong các hàm
               callback được gọi khi event đến (giống Node.js đăng ký handler). Server một hàng FIFO,
               phục vụ Exp(mu). Validation: M/M/1, W = 1 / (mu - lam).
2. pubsub    : event loop pub/sub qua send()/recv(). Publisher gửi PUB(topic) cho Broker; Broker
               chuyển tiếp cho mọi subscriber đã đăng ký topic; subscriber chờ bằng recv(topic).
               Validation: mỗi subscriber nhận đủ, đúng thứ tự, độ trễ đúng bằng 2 x độ trễ mạng.
3. stream    : SimStreamWriter / SimStreamReader theo API của asyncio.StreamWriter / StreamReader:
               write(n) + await drain() phía gửi, await readexactly(n) phía nhận; đường truyền băng
               thông B (byte/ms), có ngưỡng high-water gây backpressure. Validation: thông lượng
               = min(B / s, mu_c) tin/ms, số byte chưa được xác nhận không vượt high + s.

Mọi thời gian là thời gian mô phỏng (ms). Chạy:
    python manage.py mechanisms callback --lam 0.8 --mu 1
    python manage.py mechanisms pubsub
    python manage.py mechanisms stream
"""
from __future__ import annotations

import argparse
import collections

from common.rng import Streams
from common.stats import Tally, mean_ci
from sim.nbloop import NBEventLoop, NBProcess


# --------------------------------------------------------------------------------------- 1. callback
class CallbackProcess(NBProcess):
    """LP thuần callback: on(etype, fn) đăng ký hàm được gọi ngay khi event đến, không await."""

    def __init__(self, lp_id: int, name: str | None = None):
        super().__init__(lp_id, name=name)
        self._handlers: dict[str, object] = {}

    def on(self, etype: str, fn) -> None:
        self._handlers[etype] = fn

    def on_message(self, ev) -> bool:
        fn = self._handlers.get(ev.event_type)
        if fn is None:
            return False
        fn(ev)
        return True


class CallbackServer(CallbackProcess):
    # kết thúc phục vụ trước, rồi mới tới request đến cùng thời điểm (bảng ưu tiên Phase 1)
    PRIORITY = {"DONE": 0, "REQ": 3}

    def __init__(self, lp_id: int, mu: float, streams: Streams):
        super().__init__(lp_id, name="cb_server")
        self.mu, self.rs = mu, streams
        self.queue: collections.deque = collections.deque()
        self.busy = False
        self.on("REQ", self._on_req)
        self.on("DONE", self._on_done)

    def _start(self, ev) -> None:
        self.busy = True
        self.send(self.lp_id, "DONE", payload=ev, delay=self.rs.expo("service", self.mu))

    def _on_req(self, ev) -> None:
        if self.busy:
            self.queue.append(ev)
        else:
            self._start(ev)

    def _on_done(self, ev) -> None:
        req = ev.payload
        self.send(req.sender_id, "RESP", payload=req.payload)
        self.busy = False
        if self.queue:
            self._start(self.queue.popleft())


class CallbackClient(CallbackProcess):
    PRIORITY = {"RESP": 1, "GEN": 3}

    def __init__(self, lp_id: int, server: int, lam: float, streams: Streams, warmup: float):
        super().__init__(lp_id, name="cb_client")
        self.server, self.lam, self.rs, self.warmup = server, lam, streams, warmup
        self.W = Tally()
        self.on("GEN", self._on_gen)
        self.on("RESP", self._on_resp)

    async def coroutine_run(self) -> None:  # chỉ hẹn lần đến đầu tiên, phần còn lại là callback
        self.send(self.lp_id, "GEN", delay=self.rs.expo("arrival", self.lam))

    def _on_gen(self, _ev) -> None:
        self.send(self.server, "REQ", payload=self.now)
        self.send(self.lp_id, "GEN", delay=self.rs.expo("arrival", self.lam))

    def _on_resp(self, ev) -> None:
        t0 = ev.payload
        if t0 >= self.warmup:
            self.W.add(self.now - t0)


def run_callback(lam: float = 0.8, mu: float = 1.0, horizon: float = 20000.0, warmup: float = 1000.0,
                 seed: int = 1) -> dict:
    rs = Streams(seed)
    loop = NBEventLoop(end_time=horizon)
    cli = CallbackClient(1, 2, lam, rs, warmup)
    srv = CallbackServer(2, mu, rs)
    loop.add(cli, srv)
    loop.run()
    return dict(W=cli.W.mean(), n=cli.W.n, W_analytic=1.0 / (mu - lam))


# ----------------------------------------------------------------------------------------- 2. pubsub
class Broker(NBProcess):
    """Nhận SUB(topic) và PUB(topic, msg); chuyển tiếp PUB tới mọi subscriber của topic."""

    def __init__(self, lp_id: int, net_delay: float):
        super().__init__(lp_id, name="broker")
        self.net_delay = net_delay
        self.subs: dict[str, list[int]] = collections.defaultdict(list)
        self.forwarded = 0

    def on_message(self, ev) -> bool:
        if ev.event_type == "SUB":
            self.subs[ev.payload].append(ev.sender_id)
            return True
        if ev.event_type == "PUB":
            topic, msg = ev.payload
            for sub in self.subs[topic]:
                self.send(sub, topic, payload=msg, delay=self.net_delay)
                self.forwarded += 1
            return True
        return False


class Publisher(NBProcess):
    def __init__(self, lp_id: int, broker: int, topic: str, lam: float, count: int, net_delay: float,
                 streams: Streams, start: float):
        super().__init__(lp_id, name=f"pub_{topic}")
        self.broker, self.topic, self.lam, self.count = broker, topic, lam, count
        self.net_delay, self.rs, self.start = net_delay, streams, start

    async def coroutine_run(self) -> None:
        await self.sleep(self.start)  # đợi subscriber đăng ký xong
        for seq in range(self.count):
            await self.sleep(self.rs.expo(f"pub_{self.topic}", self.lam))
            self.send(self.broker, "PUB", payload=(self.topic, (seq, self.now)), delay=self.net_delay)


class Subscriber(NBProcess):
    def __init__(self, lp_id: int, broker: int, topic: str, count: int, net_delay: float):
        super().__init__(lp_id, name=f"sub{lp_id}_{topic}")
        self.broker, self.topic, self.count, self.net_delay = broker, topic, count, net_delay
        self.received: list[int] = []
        self.delay = Tally()

    async def coroutine_run(self) -> None:
        self.send(self.broker, "SUB", payload=self.topic, delay=self.net_delay)
        for _ in range(self.count):
            ev = await self.recv(self.topic)   # chờ non-blocking: LP khác vẫn chạy
            seq, t_pub = ev.payload
            self.received.append(seq)
            self.delay.add(self.now - t_pub)


def run_pubsub(n_subs: int = 3, count: int = 200, lam: float = 0.5, net_delay: float = 2.0,
               seed: int = 1) -> dict:
    rs = Streams(seed)
    loop = NBEventLoop(end_time=count / lam * 5 + 100)
    broker = Broker(1, net_delay)
    pubs = [Publisher(2, 1, "a", lam, count, net_delay, rs, start=10.0),
            Publisher(3, 1, "b", lam, count, net_delay, rs, start=10.0)]
    subs = [Subscriber(10 + i, 1, "a" if i % 2 == 0 else "b", count, net_delay) for i in range(n_subs)]
    loop.add(broker, *pubs, *subs)
    loop.run()
    return dict(
        complete=all(len(s.received) == count for s in subs),
        in_order=all(s.received == list(range(count)) for s in subs),
        delay_min=min(s.delay.mean() for s in subs if s.delay.n),
        delay_max=max(s.delay.mean() for s in subs if s.delay.n),
        delay_expected=2 * net_delay,
        forwarded=broker.forwarded,
    )


# ----------------------------------------------------------------------------------------- 3. stream
class SimStreamWriter:
    """Như asyncio.StreamWriter: write() không chờ, await drain() chờ khi bộ đệm vượt high-water."""

    def __init__(self, owner: NBProcess, peer: int, bandwidth: float, chunk: int, high: int, prop: float):
        self.owner, self.peer, self.bandwidth = owner, peer, bandwidth
        self.chunk, self.high, self.prop = chunk, high, prop
        self.buffered = 0       # byte đã write() nhưng chưa đẩy lên đường truyền
        self.unacked = 0        # byte đã write() nhưng phía đọc chưa xác nhận
        self.max_unacked = 0
        self._pump = None

    def write(self, nbytes: int) -> None:
        self.buffered += nbytes
        self.unacked += nbytes
        self.max_unacked = max(self.max_unacked, self.unacked)
        if self._pump is None or self._pump.done():
            self._pump = self.owner.spawn(self._send_loop())

    async def _send_loop(self) -> None:
        while self.buffered > 0:
            c = min(self.chunk, self.buffered)
            await self.owner.sleep(c / self.bandwidth)        # thời gian đẩy c byte lên đường truyền
            self.buffered -= c
            self.owner.send(self.peer, "CHUNK", payload=c, delay=self.prop)

    async def drain(self) -> None:
        while self.unacked > self.high:
            ev = await self.owner.recv("ACK")
            self.unacked -= ev.payload
        while self.owner.pending("ACK"):                       # gom các ACK đã tới
            self.unacked -= (await self.owner.recv("ACK")).payload


class SimStreamReader:
    """Như asyncio.StreamReader: await readexactly(n) trả về khi đã nhận đủ n byte."""

    def __init__(self, owner: NBProcess, peer: int, prop: float):
        self.owner, self.peer, self.prop = owner, peer, prop
        self.available = 0

    async def readexactly(self, n: int) -> int:
        while self.available < n:
            ev = await self.owner.recv("CHUNK")
            self.available += ev.payload
        self.available -= n
        self.owner.send(self.peer, "ACK", payload=n, delay=self.prop)   # báo đã đọc xong n byte
        return n


class Producer(NBProcess):
    def __init__(self, lp_id, peer, n_msgs, size, bandwidth, chunk, high, prop):
        super().__init__(lp_id, name="producer")
        self.writer = SimStreamWriter(self, peer, bandwidth, chunk, high, prop)
        self.n_msgs, self.size = n_msgs, size

    async def coroutine_run(self) -> None:
        for _ in range(self.n_msgs):
            self.writer.write(self.size)
            await self.writer.drain()


class Consumer(NBProcess):
    def __init__(self, lp_id, peer, n_msgs, size, mu_c, prop, streams: Streams):
        super().__init__(lp_id, name="consumer")
        self.reader = SimStreamReader(self, peer, prop)
        self.n_msgs, self.size, self.mu_c, self.rs = n_msgs, size, mu_c, streams
        self.t_done = None
        self.t_first = None

    async def coroutine_run(self) -> None:
        for i in range(self.n_msgs):
            await self.reader.readexactly(self.size)
            if i == 0:
                self.t_first = self.now
            if self.mu_c is not None:
                await self.sleep(self.rs.expo("consume", self.mu_c))
        self.t_done = self.now


def run_stream(n_msgs: int = 2000, size: int = 1000, bandwidth: float = 100.0, chunk: int = 500,
               high: int = 8000, prop: float = 1.0, mu_c: float | None = None, seed: int = 1) -> dict:
    """bandwidth tính bằng byte/ms; mu_c là tốc độ xử lý của phía đọc (tin/ms), None = đọc ngay."""
    rs = Streams(seed)
    loop = NBEventLoop(end_time=1e7)
    prod = Producer(1, 2, n_msgs, size, bandwidth, chunk, high, prop)
    cons = Consumer(2, 1, n_msgs, size, mu_c, prop, rs)
    loop.add(prod, cons)
    loop.run()
    rate_link = bandwidth / size
    expected = min(rate_link, mu_c) if mu_c is not None else rate_link
    return dict(throughput=(n_msgs - 1) / (cons.t_done - cons.t_first), expected=expected,
                max_unacked=prod.writer.max_unacked, bound=high + size)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Callback, pub/sub, StreamReader/StreamWriter trên bkitevsim")
    p.add_argument("kind", choices=["callback", "pubsub", "stream"])
    p.add_argument("--lam", type=float, default=0.8)
    p.add_argument("--mu", type=float, default=1.0)
    p.add_argument("--reps", type=int, default=5)
    a = p.parse_args(argv)
    if a.kind == "callback":
        rows = [run_callback(a.lam, a.mu, seed=s) for s in range(1, a.reps + 1)]
        m, h = mean_ci([r["W"] for r in rows])
        print(f"callback M/M/1: W mô phỏng = {m:.3f} ± {h:.3f}, lý thuyết = {rows[0]['W_analytic']:.3f}")
    elif a.kind == "pubsub":
        print(run_pubsub())
    else:
        print("đọc ngay   :", run_stream())
        print("đọc chậm   :", run_stream(mu_c=0.05))


if __name__ == "__main__":
    main()
