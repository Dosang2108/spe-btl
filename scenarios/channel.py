"""Kịch bản 1: kênh Sender -> Receiver, so sánh BLOCKING và NON-BLOCKING (mục 4 của đề).

Mô hình:
    job đến Sender theo Poisson(lam) và xếp hàng FIFO ở Sender (hàng vô hạn)
    Sender chuẩn bị mỗi job trong thời gian Exp(mu_p), rồi gửi MSG cho Receiver
    Receiver có buffer, sức chứa hệ thống K (tính cả tin đang xử lý), xử lý Exp(mu_r), trả REPLY
    buffer đầy -> tin bị bỏ, Receiver trả REPLY trạng thái "drop"

    blocking    : Sender gửi xong phải CHỜ REPLY rồi mới lấy job kế tiếp (giữ tài nguyên khi chờ)
    nonblocking : Sender gửi xong làm job kế tiếp ngay; một tác vụ riêng thu REPLY (tách nhận khỏi xử lý)

Giải tích để validation:
    nonblocking : Sender là M/M/1(mu_p); theo định lý Burke, dòng ra là Poisson(lam) nên Receiver là
                  M/M/1/K đúng nghĩa. Độ trễ tin được nhận = W(M/M/1, mu_p) + W(M/M/1/K, mu_r).
    blocking    : mỗi job chiếm Sender trong S = Exp(mu_p) + Exp(mu_r) => M/G/1 (Pollaczek-Khinchine);
                  Receiver không bao giờ đầy vì chỉ có tối đa 1 tin đang xử lý.
"""
from __future__ import annotations

import argparse

from common.rng import Streams
from common.stats import Tally, TimeWeighted, mean_ci
from models.queues.analytic import mg1_sojourn, mmck
from sim.nbloop import NBEventLoop, NBProcess

from bkitevsim.core import Event  # noqa: E402  (bk.load() đã chạy trong sim.nbloop)

SENDER, RECEIVER = 1, 2


class Sender(NBProcess):
    def __init__(self, mode: str, lam: float, mu_p: float, streams: Streams, warmup: float):
        super().__init__(SENDER, name="sender")
        if mode not in ("blocking", "nonblocking"):
            raise ValueError("mode phải là blocking hoặc nonblocking")
        self.mode, self.lam, self.mu_p, self.rs, self.warmup = mode, lam, mu_p, streams, warmup
        self.next_id = 0
        self.qlen = 0
        self.Q = TimeWeighted()          # số job chờ ở Sender
        self.holding = TimeWeighted()    # Sender bị giữ (chuẩn bị + chờ REPLY nếu blocking)
        self.working = TimeWeighted()    # Sender thực sự làm việc (chuẩn bị)
        self.latency = Tally()
        self.ok = self.dropped = 0

    async def coroutine_run(self):
        self.send(self.lp_id, "GEN", delay=self.rs.expo("arrival", self.lam))
        if self.mode == "nonblocking":
            self.spawn(self._collect_replies())
        while True:
            ev = await self.recv("JOB")
            self.qlen -= 1
            self.Q.update(self.now, self.qlen)
            job = ev.payload
            self.holding.update(self.now, 1)
            self.working.update(self.now, 1)
            await self.sleep(self.rs.expo("prep", self.mu_p))
            self.working.update(self.now, 0)
            self.send(RECEIVER, "MSG", job)            # gửi không chờ
            if self.mode == "blocking":
                reply = await self.recv("REPLY")       # chặn tới khi có phản hồi
                self._record(reply.payload)
            self.holding.update(self.now, 0)

    async def _collect_replies(self):
        while True:
            reply = await self.recv("REPLY")
            self._record(reply.payload)

    def on_message(self, ev) -> bool:
        if ev.event_type == "GEN":
            job = {"id": self.next_id, "t_arr": self.now}
            self.next_id += 1
            self.qlen += 1
            self.Q.update(self.now, self.qlen)
            self.deliver("JOB", Event(self.now, self.lp_id, self.lp_id, "JOB", job))
            self.send(self.lp_id, "GEN", delay=self.rs.expo("arrival", self.lam))
            return True
        if ev.event_type == "WARMUP":
            for tw in (self.Q, self.holding, self.working):
                tw.reset(self.now)
            return True
        return False

    def _record(self, payload: dict) -> None:
        job = payload["job"]
        if job["t_arr"] < self.warmup:
            return
        if payload["status"] == "ok":
            self.ok += 1
            self.latency.add(self.now - job["t_arr"])
        else:
            self.dropped += 1


class Receiver(NBProcess):
    def __init__(self, K: int, mu_r: float, streams: Streams):
        super().__init__(RECEIVER, name="receiver")
        if K < 1:
            raise ValueError("K phải >= 1")
        self.K, self.mu_r, self.rs = K, mu_r, streams
        self.n = 0
        self.N = TimeWeighted()
        self.busy = TimeWeighted()

    def on_message(self, ev) -> bool:
        if ev.event_type == "MSG":                     # kiểm tra sức chứa NGAY lúc tin đến
            if self.n >= self.K:
                self.send(SENDER, "REPLY", {"job": ev.payload, "status": "drop"})
            else:
                self.n += 1
                self.N.update(self.now, self.n)
                self.deliver("BUF", ev)                # vào buffer, giữ thứ tự đến
            return True
        if ev.event_type == "WARMUP":
            self.N.reset(self.now)
            self.busy.reset(self.now)
            return True
        return False

    async def coroutine_run(self):
        while True:
            ev = await self.recv("BUF")
            self.busy.update(self.now, 1)
            await self.sleep(self.rs.expo("service", self.mu_r))
            self.busy.update(self.now, 0)
            self.n -= 1
            self.N.update(self.now, self.n)
            self.send(SENDER, "REPLY", {"job": ev.payload, "status": "ok"})


def run(mode: str = "nonblocking", lam: float = 0.5, mu_p: float = 1.0, mu_r: float = 1.0, K: int = 5,
        horizon: float = 20000.0, warmup: float = 1000.0, seed: int = 1) -> dict:
    rs = Streams(seed)
    loop = NBEventLoop(end_time=horizon)
    s = Sender(mode, lam, mu_p, rs, warmup)
    r = Receiver(K, mu_r, rs)
    loop.add(s, r)
    if warmup > 0:  # hết warm-up: xoá thống kê theo thời gian đã tích luỹ
        s.send(SENDER, "WARMUP", delay=warmup)
        r.send(RECEIVER, "WARMUP", delay=warmup)
    stats = loop.run()
    span = horizon - warmup
    total = s.ok + s.dropped
    return dict(
        X=s.ok / span, latency_mean=s.latency.mean(), latency_p95=s.latency.quantile(0.95),
        P_drop=s.dropped / total if total else 0.0,
        sender_holding=s.holding.mean(horizon), sender_working=s.working.mean(horizon),
        sender_L=s.Q.mean(horizon), receiver_L=r.N.mean(horizon), receiver_util=r.busy.mean(horizon),
        completed=s.ok, events=stats["events_processed"], wall_time=stats["wall_time"],
    )


def analytic(mode: str, lam: float, mu_p: float, mu_r: float, K: int) -> dict:
    if mode == "nonblocking":
        snd = mmck(lam, mu_p, 1, None)
        rcv = mmck(lam, mu_r, 1, K)
        return dict(X=rcv["X"], latency_mean=snd["W"] + rcv["W"], P_drop=rcv["P_block"],
                    sender_holding=lam / mu_p, sender_working=lam / mu_p,
                    sender_L=snd["Lq"], receiver_L=rcv["L"], receiver_util=rcv["U"])
    es = 1 / mu_p + 1 / mu_r
    es2 = 2 / mu_p ** 2 + 2 / mu_r ** 2 + 2 / (mu_p * mu_r)
    W = mg1_sojourn(lam, es, es2)
    rho = lam * es
    return dict(X=lam, latency_mean=W, P_drop=0.0, sender_holding=rho, sender_working=lam / mu_p,
                sender_L=lam * W - rho, receiver_L=lam / mu_r, receiver_util=lam / mu_r)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Kênh Sender->Receiver: blocking vs non-blocking")
    p.add_argument("--mode", choices=["blocking", "nonblocking", "both"], default="both")
    p.add_argument("--lam", type=float, default=0.5)
    p.add_argument("--mu-p", type=float, default=1.0)
    p.add_argument("--mu-r", type=float, default=1.0)
    p.add_argument("--K", type=int, default=5)
    p.add_argument("--horizon", type=float, default=20000.0)
    p.add_argument("--warmup", type=float, default=1000.0)
    p.add_argument("--reps", type=int, default=5)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args(argv)
    modes = ["blocking", "nonblocking"] if a.mode == "both" else [a.mode]
    for mode in modes:
        runs = [run(mode, a.lam, a.mu_p, a.mu_r, a.K, a.horizon, a.warmup, a.seed + i) for i in range(a.reps)]
        try:
            ref = analytic(mode, a.lam, a.mu_p, a.mu_r, a.K)
        except ValueError as e:
            ref = {}
            print(f"[{mode}] không có giá trị giải tích: {e}")
        print(f"\n== {mode} (lam={a.lam}, mu_p={a.mu_p}, mu_r={a.mu_r}, K={a.K}, {a.reps} lần lặp) ==")
        print(f"{'metric':<16}{'giải tích':>12}{'mô phỏng':>12}{'±CI95':>10}")
        for m in ["X", "latency_mean", "latency_p95", "P_drop", "sender_holding", "sender_working",
                  "sender_L", "receiver_L", "receiver_util"]:
            mean, half = mean_ci([r[m] for r in runs])
            ref_v = ref.get(m, float("nan"))
            print(f"{m:<16}{ref_v:>12.5f}{mean:>12.5f}{half:>10.5f}")


if __name__ == "__main__":
    main()
