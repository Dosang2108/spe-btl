"""Tổng hợp file kết quả thô: trung bình ± khoảng tin cậy 95% theo từng tổ hợp factor.

Ví dụ:
    python manage.py summarize results/raw/channel_mode_x_load__*.csv --by mode,lam
    python manage.py summarize results/raw/x.csv --by mech --metrics latency_mean,X --out analysis/out/x.md

Mặc định: mọi cột số không thuộc --by, seed và cột thông tin môi trường đều được coi là metric.
"""
from __future__ import annotations

import argparse
import csv
import glob
import os

from common.stats import mean_ci

META = {"seed", "python", "gil_enabled", "free_threaded_build", "run_wall_s", "events", "completed"}


def _num(x: str):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def summarize(paths: list[str], by: list[str], metrics: list[str] | None = None) -> tuple[list[str], list[dict]]:
    rows = []
    for path in paths:
        with open(path, encoding="utf-8") as f:
            rows += list(csv.DictReader(f))
    if not rows:
        raise ValueError("không có dữ liệu")
    for b in by:
        if b not in rows[0]:
            raise ValueError(f"không có cột '{b}'. Các cột: {list(rows[0])}")
    if metrics is None:
        metrics = [k for k in rows[0] if k not in by and k not in META and _num(rows[0][k]) is not None]
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        groups.setdefault(tuple(r[b] for b in by), []).append(r)
    out = []
    for key, rs in groups.items():
        rec = dict(zip(by, key))
        rec["n"] = len(rs)
        for m in metrics:
            vals = [v for v in (_num(r.get(m)) for r in rs) if v is not None]
            rec[m] = mean_ci(vals)
        out.append(rec)
    return metrics, out


def to_markdown(by: list[str], metrics: list[str], out: list[dict]) -> str:
    head = "| " + " | ".join(by + ["n"] + metrics) + " |"
    sep = "| " + " | ".join(["---"] * (len(by) + 1 + len(metrics))) + " |"
    lines = [head, sep]
    for rec in out:
        cells = [str(rec[b]) for b in by] + [str(rec["n"])]
        for m in metrics:
            mean, half = rec[m]
            cells.append(f"{mean:.4g} ± {half:.2g}" if half == half else f"{mean:.4g}")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Tổng hợp kết quả với KTC 95%")
    p.add_argument("paths", nargs="+", help="file CSV (chấp nhận ký tự *)")
    p.add_argument("--by", required=True, help="các cột factor, cách nhau dấu phẩy")
    p.add_argument("--metrics", help="các metric cần in, cách nhau dấu phẩy (mặc định: tất cả)")
    p.add_argument("--out", help="ghi bảng markdown ra file")
    a = p.parse_args(argv)
    paths = sorted({f for pat in a.paths for f in (glob.glob(pat) or [pat])})
    by = [x.strip() for x in a.by.split(",") if x.strip()]
    metrics = [x.strip() for x in a.metrics.split(",")] if a.metrics else None
    metrics, out = summarize(paths, by, metrics)
    md = to_markdown(by, metrics, out)
    print(md)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(md + "\n")
        print(f"\nĐã ghi {a.out}")


if __name__ == "__main__":
    main()
