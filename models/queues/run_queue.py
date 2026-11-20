"""Chạy một mô hình hàng đợi và so với công thức giải tích (validation).

Ví dụ:
    python manage.py queue --model mm1  --lam 0.8 --mu 1
    python manage.py queue --model mmck --lam 3 --mu 1 --c 4 --K 8 --reps 10
"""
from __future__ import annotations

import argparse

from common import bk
from common.rng import Streams
from common.stats import mean_ci
from models.queues.analytic import mmck, model_params
from models.queues.station import SourceLP, StationLP

bk.load()
from bkitevsim.dispatchers import SequentialEventDispatcher  # noqa: E402

METRICS = ["L", "Lq", "W", "Wq", "busy", "U", "P_block", "P_wait", "X"]


def simulate(lam: float, mu: float, c: int | None, K: int | None, horizon: float,
             warmup: float, seed: int) -> dict:
    streams = Streams(seed)
    d = SequentialEventDispatcher(end_time=horizon, bucket_width=bk.safe_bucket_width(horizon))
    station = StationLP(1, mu=mu, c=c, K=K, streams=streams, horizon=horizon, warmup=warmup, name="q")
    src = SourceLP(0, target=1, lam=lam, streams=streams)
    d.register_lp(src)
    d.register_lp(station)
    stats = d.run()
    res = station.results()
    res["events"] = stats["events_processed"]
    res["wall_time"] = stats["wall_time"]
    return res


def validate(model: str, lam: float, mu: float, c: int | None = None, K: int | None = None,
             horizon: float = 20000.0, warmup: float = 1000.0, reps: int = 5, seed0: int = 1) -> list[dict]:
    cc, KK = model_params(model, c, K)
    ref = mmck(lam, mu, cc, KK)
    runs = [simulate(lam, mu, cc, KK, horizon, warmup, seed0 + r) for r in range(reps)]
    rows = []
    for m in METRICS:
        mean, half = mean_ci([r[m] for r in runs])
        a = ref[m]
        rel = abs(mean - a) / abs(a) if a not in (0, 0.0) and a == a else abs(mean - a)
        inside = (abs(mean - a) <= half) if half == half else None
        rows.append(dict(metric=m, analytic=a, sim_mean=mean, ci95=half, rel_err=rel, in_ci=inside))
    return rows


def print_table(rows: list[dict]) -> None:
    print(f"{'metric':<8}{'analytic':>12}{'sim':>12}{'±CI95':>10}{'rel err':>10}  in CI")
    for r in rows:
        print(f"{r['metric']:<8}{r['analytic']:>12.5f}{r['sim_mean']:>12.5f}{r['ci95']:>10.5f}"
              f"{r['rel_err']:>10.2%}  {r['in_ci']}")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Validation mô hình hàng đợi một trạm")
    p.add_argument("--model", required=True, choices=["mm1", "mm1k", "mminf", "mmnn", "mmc", "mmck"])
    p.add_argument("--lam", type=float, required=True)
    p.add_argument("--mu", type=float, required=True)
    p.add_argument("--c", type=int)
    p.add_argument("--K", type=int)
    p.add_argument("--horizon", type=float, default=20000.0)
    p.add_argument("--warmup", type=float, default=1000.0)
    p.add_argument("--reps", type=int, default=5)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args(argv)
    print_table(validate(a.model, a.lam, a.mu, a.c, a.K, a.horizon, a.warmup, a.reps, a.seed))


if __name__ == "__main__":
    main()
