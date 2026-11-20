"""Mạng Jackson mở: các trạm M/M/c nối với nhau theo ma trận định tuyến, có thể có vòng phản hồi.

Ví dụ mặc định (giống Hình 1 của đề ở dạng đơn giản):
    nguồn (lam) -> Trạm 1 (c1, mu1) -> Trạm 2 (c2, mu2) -> ra ngoài
                        ^                    |
                        +---- xác suất q ----+

Giải tích (định lý Jackson):
    phương trình lưu lượng  lam_j = gamma_j + sum_i lam_i * P[i][j]
    mỗi trạm là M/M/c_j độc lập với tốc độ đến lam_j
    thời gian lưu lại toàn mạng  T = (sum_j L_j) / lam      (định luật Little)
"""
from __future__ import annotations

import argparse

from common import bk
from common.rng import Streams
from common.stats import mean_ci
from models.queues.analytic import mmck
from models.queues.station import SinkLP, SourceLP, StationLP

bk.load()
from bkitevsim.dispatchers import SequentialEventDispatcher  # noqa: E402


def traffic(gamma: list[float], P: list[list[float]], iters: int = 10000) -> list[float]:
    """Giải phương trình lưu lượng bằng lặp điểm bất động (hội tụ khi mạng mở)."""
    n = len(gamma)
    lam = list(gamma)
    for _ in range(iters):
        new = [gamma[j] + sum(lam[i] * P[i][j] for i in range(n)) for j in range(n)]
        if max(abs(a - b) for a, b in zip(new, lam)) < 1e-13:
            return new
        lam = new
    raise RuntimeError("phương trình lưu lượng không hội tụ (mạng có đóng không?)")


def analytic(lam: float, stations: list[dict], P: list[list[float]]) -> dict:
    gamma = [lam] + [0.0] * (len(stations) - 1)
    lams = traffic(gamma, P)
    per = [mmck(lams[j], s["mu"], s["c"], None) for j, s in enumerate(stations)]
    L_total = sum(r["L"] for r in per)
    return dict(lams=lams, per=per, T=L_total / lam, L_total=L_total)


def simulate(lam: float, stations: list[dict], P: list[list[float]], horizon: float,
             warmup: float, seed: int) -> dict:
    streams = Streams(seed)
    d = SequentialEventDispatcher(end_time=horizon, bucket_width=bk.safe_bucket_width(horizon))
    n = len(stations)
    sink_id = n + 1
    lps = []
    for j, s in enumerate(stations):
        routing = [(P[j][k], k + 1) for k in range(n) if P[j][k] > 0]
        lps.append(StationLP(j + 1, mu=s["mu"], c=s["c"], K=None, streams=streams, horizon=horizon,
                             warmup=warmup, routing=routing, exit_to=sink_id, name=f"st{j + 1}"))
    src = SourceLP(0, target=1, lam=lam, streams=streams)
    sink = SinkLP(sink_id, warmup=warmup)
    for lp in [src, *lps, sink]:
        d.register_lp(lp)
    d.run()
    per = [lp.results() for lp in lps]
    return dict(per=per, T=sink.T.mean(), L_total=sum(r["L"] for r in per))


def default_network(q: float = 0.2):
    stations = [dict(c=2, mu=1.0), dict(c=1, mu=2.0)]
    P = [[0.0, 1.0], [q, 0.0]]
    return stations, P


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Validation mạng Jackson 2 trạm có phản hồi")
    p.add_argument("--lam", type=float, default=1.2)
    p.add_argument("--q", type=float, default=0.2, help="xác suất quay lại trạm 1")
    p.add_argument("--horizon", type=float, default=20000.0)
    p.add_argument("--warmup", type=float, default=1000.0)
    p.add_argument("--reps", type=int, default=5)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args(argv)
    stations, P = default_network(a.q)
    ref = analytic(a.lam, stations, P)
    runs = [simulate(a.lam, stations, P, a.horizon, a.warmup, a.seed + r) for r in range(a.reps)]
    print(f"Tốc độ đến từng trạm (giải tích): {[round(x, 4) for x in ref['lams']]}")
    print(f"{'đại lượng':<14}{'giải tích':>12}{'mô phỏng':>12}{'±CI95':>10}")
    for j in range(len(stations)):
        for m in ("L", "W", "U"):
            mean, half = mean_ci([r["per"][j][m] for r in runs])
            print(f"{f'trạm{j + 1}.{m}':<14}{ref['per'][j][m]:>12.5f}{mean:>12.5f}{half:>10.5f}")
    mean, half = mean_ci([r["T"] for r in runs])
    print(f"{'T toàn mạng':<14}{ref['T']:>12.5f}{mean:>12.5f}{half:>10.5f}")


if __name__ == "__main__":
    main()
