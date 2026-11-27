"""Phân tích TN2 (và TN1): bảng trung bình +- KTC 95%, tiêu chí dừng 5%, capacity mô phỏng, hồi quy, hình.

Đầu vào: CSV của `python manage.py matrix experiments/configs/tn2.json` (một dòng mỗi lần chạy).

Tiêu chí dừng (design): nửa độ rộng KTC 95% của t_s trung bình <= 5% giá trị trung bình; ô nào không đạt được
liệt kê để tăng số lần lặp.

Capacity mô phỏng (định nghĩa của Jain, chương 3):
    x_srv   = busy_cpu / c: số request server làm xong trong một ms (gồm cả request client đã bỏ vì timeout),
              tính từ thời gian bận của trạm CPU; bão hoà ở capacity của cơ chế, dùng để so với Bảng 10.
    nominal = max_lam x_srv
    knee    = x tại mức lam có power = x / t_s lớn nhất
    usable  = x lớn nhất trong các mức lam có t_s <= ts_limit (mặc định 5 lần t_s ở tải thấp nhất)
    efficiency = usable / nominal
Hồi quy: x = b0 + b1 lam trên các mức lam < 0,9 capacity lý thuyết; kỳ vọng b1 = 1 - err_p, b0 = 0.

    python manage.py tn2 results/raw/tn2__....csv [--figdir <thư mục>] [--out analysis/out/tn2_summary.csv]
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from common.stats import mean_ci  # noqa: E402

ORDER = ["node", "py_nogil", "loom"]
LABEL = {"node": "EL (Node.js)", "py_nogil": "KT (Python 3.13t)", "loom": "VT (Loom)"}
CAP_THEORY = {"node": 1.0, "py_nogil": 8.0 / 11.0, "loom": 4.0}   # c = 1, w = 10, cs = 0
METRICS = ["ts_mean", "ts_p99", "ts_std", "X", "u_core", "P_reject", "P_timeout", "P_error", "x_srv"]


def load(paths: list[str], cpu_mean: float = 1.0) -> dict:
    cells: dict = defaultdict(lambda: defaultdict(list))
    for path in paths:
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                key = (r["runtime"], float(r["lam"]))
                for m in METRICS[:-1]:
                    cells[key][m].append(float(r[m]))
                cells[key]["x_srv"].append(float(r["busy_cpu"]) / cpu_mean)
    return cells


def summarise(cells: dict) -> list[dict]:
    rows = []
    for key in sorted(cells, key=lambda k: (ORDER.index(k[0]) if k[0] in ORDER else 99, k[1])):
        row = {"runtime": key[0], "lam": key[1], "reps": len(cells[key]["X"])}
        for m in METRICS:
            mu, h = mean_ci(cells[key][m])
            row[m], row[m + "_ci"] = mu, h
        row["stop_ok"] = row["ts_mean_ci"] <= 0.05 * row["ts_mean"]
        rows.append(row)
    return rows


def capacity(rows: list[dict], ts_limit_factor: float = 5.0) -> list[dict]:
    out = []
    for rt in [r for r in ORDER if any(x["runtime"] == r for x in rows)]:
        rs = [x for x in rows if x["runtime"] == rt]
        nominal = max(x["x_srv"] for x in rs)
        knee_row = max(rs, key=lambda x: x["X"] / x["ts_mean"])
        limit = ts_limit_factor * rs[0]["ts_mean"]
        ok = [x for x in rs if x["ts_mean"] <= limit]
        usable = max((x["X"] for x in ok), default=float("nan"))
        out.append({"runtime": rt, "theory": CAP_THEORY.get(rt, float("nan")), "nominal": nominal,
                    "knee_lam": knee_row["lam"], "knee": knee_row["X"], "ts_limit": limit, "usable": usable,
                    "efficiency": usable / nominal if nominal else float("nan")})
    return out


def regression(rows: list[dict], frac: float = 0.9) -> list[dict]:
    out = []
    for rt in [r for r in ORDER if any(x["runtime"] == r for x in rows)]:
        pts = [(x["lam"], x["X"]) for x in rows if x["runtime"] == rt and x["lam"] < frac * CAP_THEORY.get(rt, 1e9)]
        n = len(pts)
        if n < 2:
            continue
        mx = sum(p[0] for p in pts) / n
        my = sum(p[1] for p in pts) / n
        sxx = sum((p[0] - mx) ** 2 for p in pts)
        b1 = sum((p[0] - mx) * (p[1] - my) for p in pts) / sxx
        b0 = my - b1 * mx
        sst = sum((p[1] - my) ** 2 for p in pts)
        sse = sum((p[1] - b0 - b1 * p[0]) ** 2 for p in pts)
        out.append({"runtime": rt, "n": n, "b0": b0, "b1": b1, "R2": 1 - sse / sst if sst else float("nan")})
    return out


def figures(rows: list[dict], figdir: str) -> list[str]:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return []
    os.makedirs(figdir, exist_ok=True)
    rts = [r for r in ORDER if any(x["runtime"] == r for x in rows)]
    style = {"node": ("tab:blue", "o"), "py_nogil": ("tab:red", "s"), "loom": ("tab:green", "^")}
    paths = []

    def one(fname, metric, ylabel, logy=False, extra=None):
        fig, ax = plt.subplots(figsize=(6.2, 3.8))
        for rt in rts:
            rs = [x for x in rows if x["runtime"] == rt]
            col, mk = style.get(rt, ("k", "o"))
            ax.errorbar([x["lam"] for x in rs], [x[metric] for x in rs], yerr=[x[metric + "_ci"] for x in rs],
                        color=col, marker=mk, ms=4, lw=1.2, capsize=2, label=LABEL.get(rt, rt))
        if extra:
            extra(ax)
        ax.set_xlabel("λ (request/ms)")
        ax.set_ylabel(ylabel)
        if logy:
            ax.set_yscale("log")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
        fig.tight_layout()
        p = os.path.join(figdir, fname)
        fig.savefig(p, dpi=160)
        plt.close(fig)
        paths.append(p)

    def caplines(ax):
        for rt in rts:
            ax.axhline(CAP_THEORY[rt], color=style[rt][0], ls=":", lw=0.9)
        lams = sorted({x["lam"] for x in rows})
        ax.plot(lams, lams, color="gray", ls="--", lw=0.8, label="x = λ")

    one("tn2_ts_mean.png", "ts_mean", "t_s trung bình (ms)", logy=True)
    one("tn2_ts_p99.png", "ts_p99", "t_s phân vị 99 (ms)", logy=True)
    one("tn2_x.png", "X", "x: request đúng / ms", extra=caplines)
    one("tn2_capacity.png", "x_srv", "x_srv = thời gian bận CPU / c (request/ms)", extra=caplines)
    one("tn2_u.png", "u_core", "u trên 4 core", extra=lambda ax: ax.axhline(0.25, color="tab:blue", ls=":", lw=0.9))

    fig, ax = plt.subplots(figsize=(6.2, 3.8))
    for rt in rts:
        rs = [x for x in rows if x["runtime"] == rt]
        col, mk = style.get(rt, ("k", "o"))
        ax.plot([x["lam"] for x in rs], [x["P_reject"] for x in rs], color=col, marker=mk, ms=4, ls="-",
                label=f"{LABEL.get(rt, rt)}: reject")
        ax.plot([x["lam"] for x in rs], [x["P_timeout"] for x in rs], color=col, marker=mk, ms=4, ls="--",
                mfc="none", label=f"{LABEL.get(rt, rt)}: timeout")
    ax.set_xlabel("λ (request/ms)")
    ax.set_ylabel("tỉ lệ trên số request đến")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7)
    fig.tight_layout()
    p = os.path.join(figdir, "tn2_reject_timeout.png")
    fig.savefig(p, dpi=160)
    plt.close(fig)
    paths.append(p)
    return paths


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Phân tích TN2: bảng, tiêu chí dừng, capacity, hồi quy, hình")
    p.add_argument("csv", nargs="+")
    p.add_argument("--figdir", default=os.path.join(ROOT, "analysis", "out"))
    p.add_argument("--out", default=os.path.join(ROOT, "analysis", "out", "tn2_summary.csv"))
    p.add_argument("--ts-limit", type=float, default=5.0, help="usable: t_s <= hệ số x t_s ở tải thấp nhất")
    p.add_argument("--no-fig", action="store_true")
    a = p.parse_args(argv)
    rows = summarise(load(a.csv))
    print(f"{'runtime':<9}{'lam':>5}{'n':>4}{'t_s':>16}{'p99':>10}{'x':>14}{'u':>8}{'reject':>8}{'timeout':>8}{'err':>7} dừng")
    for r in rows:
        print(f"{r['runtime']:<9}{r['lam']:>5g}{r['reps']:>4}{r['ts_mean']:>9.2f}±{r['ts_mean_ci']:<6.2f}"
              f"{r['ts_p99']:>10.1f}{r['X']:>8.4f}±{r['X_ci']:<5.3f}{r['u_core']:>8.3f}{r['P_reject']:>8.3f}"
              f"{r['P_timeout']:>8.3f}{r['P_error']:>7.4f}  {'đạt' if r['stop_ok'] else 'CHƯA ĐẠT'}")
    bad = [r for r in rows if not r["stop_ok"]]
    print(f"\nTiêu chí dừng 5%: {len(rows) - len(bad)}/{len(rows)} ô đạt" +
          ("" if not bad else "; cần thêm lần lặp: " + ", ".join(f"{r['runtime']}@{r['lam']:g}" for r in bad)))
    print("\nCapacity (request/ms):")
    print(f"{'runtime':<9}{'lý thuyết':>10}{'nominal':>9}{'knee λ':>8}{'knee':>8}{'t_s max':>9}{'usable':>8}{'efficiency':>11}")
    for c in capacity(rows, a.ts_limit):
        print(f"{c['runtime']:<9}{c['theory']:>10.3f}{c['nominal']:>9.3f}{c['knee_lam']:>8g}{c['knee']:>8.3f}"
              f"{c['ts_limit']:>9.1f}{c['usable']:>8.3f}{c['efficiency']:>11.2f}")
    print("\nHồi quy x = b0 + b1 λ (λ < 0,9 capacity lý thuyết):")
    for g in regression(rows):
        print(f"  {g['runtime']:<9} n={g['n']}  b0={g['b0']:+.4f}  b1={g['b1']:.4f}  R2={g['R2']:.5f}")
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print("\nđã ghi", a.out)
    if not a.no_fig:
        for path in figures(rows, a.figdir):
            print("hình:", path)


if __name__ == "__main__":
    main()
