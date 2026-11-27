"""Phân tích TN2 (và TN1): bảng t_s (trung bình, độ lệch chuẩn, p99) +- KTC 95%, tiêu chí dừng 5%, capacity,
hồi quy, seed independence, continuity, hiệu theo cặp cùng seed, thời gian chạy, hình.

Đầu vào: CSV của `python manage.py matrix experiments/configs/tn2.json` (một dòng mỗi lần chạy). Có thể đưa nhiều
CSV của TN2 (ví dụ thêm tn2_extra_kt07); các dòng được gộp theo ô (runtime, lam).

Tiêu chí dừng (design): nửa độ rộng KTC 95% của t_s trung bình <= 5% giá trị trung bình; ô nào không đạt được
liệt kê để tăng số lần lặp.

Capacity (request/ms; định nghĩa của Jain, chương 3, và Bảng 7 của design):
    x_srv      = busy_cpu / c: số request server làm xong trong một ms (gồm cả request client đã bỏ vì timeout),
                 tính từ thời gian bận của trạm CPU; bão hoà ở capacity của cơ chế
    nominal    = max_lam x_srv
    knee       = x tại mức lam có power = x / t_s lớn nhất
    usable     = x lớn nhất trong các mức lam có p99 của t_s (trung bình qua các lần lặp) <= t_out (--t-out, 1000 ms)
    efficiency = usable / nominal
    mức dừng gần nhất = mức lam lớn nhất có p99 <= t_out, đạt tiêu chí dừng 5% và lam < capacity lý thuyết

Hồi quy t_s theo lam (TN1 + TN2, cần --tn1): trên các mức lam < 0,9 capacity lý thuyết, điểm là t_s trung bình của
ô; mô hình t_s = b0 + b1/(1 - rho) với rho = lam / capacity lý thuyết, và t_s = b0 + b1 lam để so sánh.
Hồi quy x = b0 + b1 lam (chỉ TN2) chỉ là kiểm tra validation: kỳ vọng b1 = 1 - err_p, b0 = 0.

Với --tn1: bảng TN1, seed independence (seed 1-5 so với 6-10), continuity test (lam TN1 -> lam TN2) và hiệu t_s
theo cặp cùng seed giữa các cơ chế. Luôn in thời gian chạy (cộng cột run_wall_s) của các CSV đầu vào.

    python manage.py tn2 <tn2.csv> [<tn2_extra.csv> ...] [--tn1 <tn1.csv>] [--t-out 1000]
                         [--continuity 0.58:0.6] [--md analysis/out/tn2_tables.md]
                         [--out analysis/out/tn2_summary.csv] [--figdir analysis/out] [--no-fig]

Toàn bộ bảng markdown được in ra stdout và ghi vào --md (chuỗi rỗng thì không ghi). Số dùng dấu chấm thập phân.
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
SHORT = {"node": "EL", "py_nogil": "KT", "loom": "VT"}
PAIRS = [("node", "py_nogil"), ("node", "loom"), ("py_nogil", "loom")]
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
                cells[key]["seed"].append(int(r["seed"]))
                cells[key]["run_wall_s"].append(float(r["run_wall_s"]))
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


def capacity(rows: list[dict], t_out: float = 1000.0) -> list[dict]:
    """Nominal, knee, usable (p99 của t_s <= t_out), efficiency và mức dừng gần nhất cho từng cơ chế."""
    nan = float("nan")
    out = []
    for rt in [r for r in ORDER if any(x["runtime"] == r for x in rows)]:
        rs = [x for x in rows if x["runtime"] == rt]
        theory = CAP_THEORY.get(rt, nan)
        nominal = max(x["x_srv"] for x in rs)
        knee_row = max(rs, key=lambda x: x["X"] / x["ts_mean"])
        ok = [x for x in rs if x["ts_p99"] <= t_out]
        use_row = max(ok, key=lambda x: x["X"]) if ok else None
        stable = [x for x in ok if x["stop_ok"] and x["lam"] < theory]
        st_row = max(stable, key=lambda x: x["X"]) if stable else None
        usable = use_row["X"] if use_row else nan
        stable_x = st_row["X"] if st_row else nan
        out.append({
            "runtime": rt, "theory": theory, "nominal": nominal,
            "knee_lam": knee_row["lam"], "knee": knee_row["X"],
            "usable": usable,
            "usable_lam": use_row["lam"] if use_row else nan,
            "usable_p99": use_row["ts_p99"] if use_row else nan,
            "usable_rho": use_row["lam"] / theory if use_row else nan,
            "efficiency": usable / nominal if nominal else nan,
            "stable_lam": st_row["lam"] if st_row else nan,
            "stable_x": stable_x,
            "stable_eff": stable_x / nominal if nominal else nan,
        })
    return out


def ols(pts: list[tuple[float, float]]) -> tuple[float, float, float]:
    """Bình phương tối thiểu y = b0 + b1 z trên [(z, y)]; trả (b0, b1, R2). Cần >= 2 điểm có z khác nhau."""
    n = len(pts)
    if n < 2:
        raise ValueError("ols cần ít nhất 2 điểm")
    mz = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    sxx = sum((p[0] - mz) ** 2 for p in pts)
    if sxx == 0:
        raise ValueError("ols cần các giá trị z khác nhau")
    b1 = sum((p[0] - mz) * (p[1] - my) for p in pts) / sxx
    b0 = my - b1 * mz
    sst = sum((p[1] - my) ** 2 for p in pts)
    sse = sum((p[1] - b0 - b1 * p[0]) ** 2 for p in pts)
    return b0, b1, (1 - sse / sst if sst else float("nan"))


def regression(rows: list[dict], frac: float = 0.9) -> list[dict]:
    """Hồi quy x = b0 + b1 lam (validation) trên các mức lam < frac x capacity lý thuyết."""
    out = []
    for rt in [r for r in ORDER if any(x["runtime"] == r for x in rows)]:
        pts = [(x["lam"], x["X"]) for x in rows if x["runtime"] == rt and x["lam"] < frac * CAP_THEORY.get(rt, 1e9)]
        if len(pts) < 2:
            continue
        b0, b1, r2 = ols(pts)
        out.append({"runtime": rt, "n": len(pts), "b0": b0, "b1": b1, "R2": r2})
    return out


def regression_ts(rows: list[dict], frac: float = 0.9) -> list[dict]:
    """Hồi quy t_s theo lam ở vùng chưa quá tải (rows = TN1 + TN2); điểm là t_s trung bình của từng ô."""
    out = []
    for rt in [r for r in ORDER if any(x["runtime"] == r for x in rows)]:
        cap = CAP_THEORY.get(rt, 1e9)
        rs = sorted((x for x in rows if x["runtime"] == rt and x["lam"] < frac * cap), key=lambda x: x["lam"])
        if len(rs) < 2:
            continue
        lams = [x["lam"] for x in rs]
        m1 = ols([(1.0 / (1.0 - x["lam"] / cap), x["ts_mean"]) for x in rs])
        m2 = ols([(x["lam"], x["ts_mean"]) for x in rs])
        out.append({"runtime": rt, "lams": lams, "n": len(rs), "model": "inv",
                    "b0": m1[0], "b1": m1[1], "R2": m1[2], "b0_b1": m1[0] + m1[1]})
        out.append({"runtime": rt, "lams": lams, "n": len(rs), "model": "lin",
                    "b0": m2[0], "b1": m2[1], "R2": m2[2], "b0_b1": float("nan")})
    return out


def _by_seed(cell: dict, metric: str = "ts_mean") -> dict:
    return dict(zip(cell["seed"], cell[metric]))


def seed_independence(cells1: dict) -> list[dict]:
    """Chia các seed của mỗi ô TN1 thành hai nửa; so t_s trung bình và KTC của hai nửa."""
    out = []
    keys = sorted(cells1, key=lambda k: (ORDER.index(k[0]) if k[0] in ORDER else 99, k[1]))
    for key in keys:
        cell = cells1[key]
        seeds = sorted(set(cell["seed"]))
        h = len(seeds) // 2
        sa, sb = seeds[:h], seeds[h:]
        if len(sa) < 2 or len(sb) < 2:
            continue
        by = _by_seed(cell)
        ma, ha = mean_ci([by[s] for s in sa])
        mb, hb = mean_ci([by[s] for s in sb])
        out.append({
            "runtime": key[0], "lam": key[1], "label_a": f"Seed {sa[0]}–{sa[-1]}", "label_b": f"Seed {sb[0]}–{sb[-1]}",
            "mA": ma, "hA": ha, "mB": mb, "hB": hb, "diff": mb - ma,
            "overlap": max(ma - ha, mb - hb) <= min(ma + ha, mb + hb),
            "mutual": abs(ma - mb) <= ha and abs(ma - mb) <= hb,
        })
    return out


def continuity(cells1: dict, cells2: dict, lam1: float, lam2: float) -> list[dict]:
    """t_s khi lam đổi từ lam1 (TN1) sang lam2 (TN2), kèm hiệu theo cặp cùng seed."""
    out = []
    for rt in ORDER:
        c1, c2 = cells1.get((rt, lam1)), cells2.get((rt, lam2))
        if c1 is None or c2 is None:
            continue
        m1, h1 = mean_ci(c1["ts_mean"])
        m2, h2 = mean_ci(c2["ts_mean"])
        b1, b2 = _by_seed(c1), _by_seed(c2)
        common = sorted(set(b1) & set(b2))
        md, hd = mean_ci([b2[s] - b1[s] for s in common])
        out.append({"runtime": rt, "m1": m1, "h1": h1, "m2": m2, "h2": h2, "delta": m2 - m1,
                    "pct": 100 * (m2 - m1) / m1, "md": md, "hd": hd, "pairs": len(common)})
    return out


def paired(cells: dict, label: str) -> str:
    """Bảng markdown hiệu t_s trung bình theo cặp cùng seed giữa các cơ chế, theo từng lam."""
    lams = sorted({k[1] for k in cells})
    lines = [f"## Hiệu t_s trung bình theo cặp cùng seed ({label}), ms; * = KTC 95% không chứa 0", "",
             "| λ (request/ms) | Số cặp | EL − KT | EL − VT | KT − VT |", "|---|---|---|---|---|"]
    for lam in lams:
        cols, npairs = [], []
        for a_rt, b_rt in PAIRS:
            ca, cb = cells.get((a_rt, lam)), cells.get((b_rt, lam))
            if ca is None or cb is None:
                cols.append("–")
                continue
            ba, bb = _by_seed(ca), _by_seed(cb)
            common = sorted(set(ba) & set(bb))
            md, hd = mean_ci([ba[s] - bb[s] for s in common])
            sig = (md - hd > 0) or (md + hd < 0)
            txt = f"{md:+.3f} ± {hd:.3f}" if abs(md) >= 0.01 else f"{md:+.5f} ± {hd:.5f}"
            cols.append(txt + (" *" if sig else ""))
            npairs.append(len(common))
        lines.append(f"| {lam:g} | {min(npairs) if npairs else 0} | " + " | ".join(cols) + " |")
    return "\n".join(lines) + "\n"


def runtime_table(paths: list[str]) -> str:
    """Thời gian chạy thực (cộng cột run_wall_s) của từng CSV đầu vào."""
    lines = ["## Thời gian chạy trên máy đã sinh log (cộng cột run_wall_s; chạy song song --jobs N thì thời gian "
             "thực xấp xỉ tổng / N)", "",
             "| File | Số lần chạy | Tổng (s) | Tổng (phút) | Trung bình mỗi lần (s) | Lâu nhất (s) |",
             "|---|---|---|---|---|---|"]
    for path in paths:
        with open(path, encoding="utf-8") as f:
            w = [float(r["run_wall_s"]) for r in csv.DictReader(f)]
        if not w:
            continue
        tot = sum(w)
        lines.append(f"| {os.path.basename(path)} | {len(w)} | {tot:.1f} | {tot / 60:.1f} | {tot / len(w):.2f} | {max(w):.2f} |")
    return "\n".join(lines) + "\n"


def md_cells(rows: list[dict], title: str) -> str:
    lines = [f"## {title}", "",
             "| Cơ chế | λ (request/ms) | Số lần lặp | t_s trung bình (ms) | Độ lệch chuẩn t_s (ms) | p99 t_s (ms) | "
             "x (request/ms) | u trên 4 core | Đạt tiêu chí dừng 5% |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {SHORT.get(r['runtime'], r['runtime'])} | {r['lam']:g} | {r['reps']} | "
                     f"{r['ts_mean']:.2f} ± {r['ts_mean_ci']:.2f} | {r['ts_std']:.2f} ± {r['ts_std_ci']:.2f} | "
                     f"{r['ts_p99']:.1f} ± {r['ts_p99_ci']:.1f} | {r['X']:.4f} | {r['u_core']:.3f} | "
                     f"{'có' if r['stop_ok'] else 'không'} |")
    return "\n".join(lines) + "\n"


def md_capacity(caps: list[dict], t_out: float) -> str:
    lines = ["## Capacity (TN2)", "",
             f"Usable = x lớn nhất trong các mức λ có p99 của t_s (trung bình qua các lần lặp) ≤ t_out = {t_out:g} ms. "
             "Efficiency = usable / nominal. Mức dừng gần nhất: mức λ lớn nhất có p99 ≤ t_out, đạt tiêu chí dừng 5% "
             "và λ < capacity lý thuyết (ρ < 1).", "",
             "| Cơ chế | Lý thuyết (request/ms) | Nominal (request/ms) | Knee (request/ms) | λ tại knee | "
             "Usable (request/ms) | λ tại usable | p99 tại usable (ms) | ρ tại usable | Efficiency | "
             "Mức dừng gần nhất: λ | x tại mức đó (request/ms) | Efficiency tại mức đó |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in caps:
        lines.append(f"| {SHORT.get(c['runtime'], c['runtime'])} | {c['theory']:.4f} | {c['nominal']:.4f} | "
                     f"{c['knee']:.4f} | {c['knee_lam']:g} | {c['usable']:.4f} | {c['usable_lam']:g} | "
                     f"{c['usable_p99']:.1f} | {c['usable_rho']:.3f} | {c['efficiency']:.4f} | "
                     f"{c['stable_lam']:g} | {c['stable_x']:.4f} | {c['stable_eff']:.4f} |")
    return "\n".join(lines) + "\n"


def md_regression_ts(regs: list[dict]) -> str:
    lines = ["## Hồi quy t_s theo λ ở vùng chưa quá tải (TN1 + TN2, λ < 0.9 × capacity lý thuyết)", "",
             "Điểm hồi quy là t_s trung bình của từng ô. ρ = λ / capacity lý thuyết (EL 1.0; KT 8/11; VT 4.0).", "",
             "| Cơ chế | Các mức λ (request/ms) | Số điểm | Mô hình | b0 (ms) | b1 | R² | b0 + b1 (ms) |",
             "|---|---|---|---|---|---|---|---|"]
    for g in regs:
        lams = ", ".join(f"{x:g}" for x in g["lams"])
        if g["model"] == "inv":
            model, b1, s = "t_s = b0 + b1/(1 − ρ)", f"{g['b1']:.4f} ms", f"{g['b0_b1']:.3f}"
        else:
            model, b1, s = "t_s = b0 + b1·λ", f"{g['b1']:.4f} ms/(request/ms)", "–"
        lines.append(f"| {SHORT.get(g['runtime'], g['runtime'])} | {lams} | {g['n']} | {model} | "
                     f"{g['b0']:.4f} | {b1} | {g['R2']:.5f} | {s} |")
    return "\n".join(lines) + "\n"


def md_validation(regs: list[dict]) -> str:
    lines = ["## Kiểm tra validation: hồi quy x = b0 + b1·λ (chỉ TN2, λ < 0.9 × capacity lý thuyết); "
             "kỳ vọng b1 = 1 − err_p = 0.99, b0 = 0", "",
             "| Cơ chế | Số điểm | b0 (request/ms) | b1 | R² |", "|---|---|---|---|---|"]
    for g in regs:
        lines.append(f"| {SHORT.get(g['runtime'], g['runtime'])} | {g['n']} | {g['b0']:+.4f} | {g['b1']:.4f} | "
                     f"{g['R2']:.5f} |")
    return "\n".join(lines) + "\n"


def md_seed(seed_rows: list[dict]) -> str:
    lines = ["## Seed independence (TN1): seed 1–5 so với seed 6–10, t_s trung bình (ms) ± nửa KTC 95% "
             "(t[0.975;4] = 2.776)", "",
             "| Cơ chế | λ (request/ms) | Seed 1–5 | Seed 6–10 | Chênh lệch (ms) | Hai KTC chồng nhau | "
             "Trung bình nằm trong KTC của nhau |", "|---|---|---|---|---|---|---|"]
    for r in seed_rows:
        lines.append(f"| {SHORT.get(r['runtime'], r['runtime'])} | {r['lam']:g} | {r['mA']:.3f} ± {r['hA']:.3f} | "
                     f"{r['mB']:.3f} ± {r['hB']:.3f} | {r['diff']:+.3f} | {'có' if r['overlap'] else 'không'} | "
                     f"{'có' if r['mutual'] else 'không'} |")
    return "\n".join(lines) + "\n"


def md_continuity(cont: list[dict], lam1: float, lam2: float) -> str:
    lines = [f"## Continuity test: t_s khi λ đổi từ {lam1:g} (TN1) sang {lam2:g} (TN2)", "",
             f"| Cơ chế | t_s tại λ = {lam1:g} (ms) | t_s tại λ = {lam2:g} (ms) | Chênh lệch (ms) | Chênh lệch (%) | "
             "Hiệu theo cặp cùng seed (ms) |", "|---|---|---|---|---|---|"]
    for c in cont:
        lines.append(f"| {SHORT.get(c['runtime'], c['runtime'])} | {c['m1']:.2f} ± {c['h1']:.2f} | "
                     f"{c['m2']:.2f} ± {c['h2']:.2f} | {c['delta']:+.3f} | {c['pct']:+.1f} | "
                     f"{c['md']:+.3f} ± {c['hd']:.3f} |")
    return "\n".join(lines) + "\n"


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
    p = argparse.ArgumentParser(description="Phân tích TN2 (và TN1): bảng, tiêu chí dừng, capacity, hồi quy, "
                                            "seed independence, continuity, hiệu theo cặp, thời gian chạy, hình")
    p.add_argument("csv", nargs="+", help="CSV của TN2 (có thể thêm CSV bổ sung, gộp theo ô)")
    p.add_argument("--tn1", default=None, help="CSV của TN1 (bật các phần cần TN1)")
    p.add_argument("--t-out", type=float, default=1000.0, help="usable: ngưỡng p99 của t_s (ms)")
    p.add_argument("--continuity", default="0.58:0.6", help="lam TN1:lam TN2 cho continuity test")
    p.add_argument("--md", default=os.path.join(ROOT, "analysis", "out", "tn2_tables.md"),
                   help="file markdown chứa mọi bảng (chuỗi rỗng: không ghi)")
    p.add_argument("--figdir", default=os.path.join(ROOT, "analysis", "out"))
    p.add_argument("--out", default=os.path.join(ROOT, "analysis", "out", "tn2_summary.csv"))
    p.add_argument("--no-fig", action="store_true")
    a = p.parse_args(argv)
    lam1, lam2 = (float(v) for v in a.continuity.split(":"))

    cells2 = load(a.csv)
    rows2 = summarise(cells2)
    print(f"{'runtime':<9}{'lam':>5}{'n':>4}{'t_s':>16}{'std':>8}{'p99':>10}{'x':>14}{'u':>8}{'reject':>8}{'timeout':>8}{'err':>7} dừng")
    for r in rows2:
        print(f"{r['runtime']:<9}{r['lam']:>5g}{r['reps']:>4}{r['ts_mean']:>9.2f}±{r['ts_mean_ci']:<6.2f}"
              f"{r['ts_std']:>8.2f}{r['ts_p99']:>10.1f}{r['X']:>8.4f}±{r['X_ci']:<5.3f}{r['u_core']:>8.3f}"
              f"{r['P_reject']:>8.3f}{r['P_timeout']:>8.3f}{r['P_error']:>7.4f}  {'đạt' if r['stop_ok'] else 'CHƯA ĐẠT'}")
    bad = [r for r in rows2 if not r["stop_ok"]]
    print(f"\nTiêu chí dừng 5%: {len(rows2) - len(bad)}/{len(rows2)} ô đạt" +
          ("" if not bad else "; cần thêm lần lặp: " + ", ".join(f"{r['runtime']}@{r['lam']:g}" for r in bad)))

    caps = capacity(rows2, a.t_out)
    print(f"\nCapacity (request/ms); usable: p99 của t_s <= t_out = {a.t_out:g} ms")
    print(f"{'runtime':<9}{'lý thuyết':>10}{'nominal':>9}{'knee λ':>8}{'knee':>8}{'usable':>8}{'λ usable':>9}"
          f"{'p99':>8}{'ρ':>7}{'efficiency':>11}  dừng gần nhất (λ / x / eff)")
    for c in caps:
        print(f"{c['runtime']:<9}{c['theory']:>10.3f}{c['nominal']:>9.3f}{c['knee_lam']:>8g}{c['knee']:>8.3f}"
              f"{c['usable']:>8.3f}{c['usable_lam']:>9g}{c['usable_p99']:>8.1f}{c['usable_rho']:>7.3f}"
              f"{c['efficiency']:>11.4f}  {c['stable_lam']:g} / {c['stable_x']:.4f} / {c['stable_eff']:.4f}")

    md_parts = [f"Đầu vào: {', '.join(os.path.basename(x) for x in a.csv)}"
                + (f"; TN1: {os.path.basename(a.tn1)}" if a.tn1 else "") + f"; t_out = {a.t_out:g} ms\n",
                md_capacity(caps, a.t_out), md_cells(rows2, "TN2: t_s, độ lệch chuẩn, p99, x, u")]
    skip = "(bỏ qua: cần --tn1)\n"
    if a.tn1:
        cells1 = load([a.tn1])
        rows1 = summarise(cells1)
        reg_ts = regression_ts(rows1 + rows2)
        seed_rows = seed_independence(cells1)
        cont = continuity(cells1, cells2, lam1, lam2)
        md_parts.append(md_cells(rows1, "TN1: t_s, độ lệch chuẩn, p99, x, u"))
        md_parts.append(md_regression_ts(reg_ts))
        print("\nHồi quy t_s theo λ (TN1 + TN2, λ < 0,9 capacity lý thuyết):")
        for g in reg_ts:
            name = "1/(1-rho)" if g["model"] == "inv" else "lam"
            print(f"  {g['runtime']:<9} z={name:<10} n={g['n']}  b0={g['b0']:.4f}  b1={g['b1']:.4f}  R2={g['R2']:.5f}"
                  + (f"  b0+b1={g['b0_b1']:.3f}" if g["model"] == "inv" else ""))
    else:
        print("\nHồi quy t_s theo λ, seed independence, continuity, hiệu theo cặp TN1: " + skip.strip())
        md_parts += ["## Hồi quy t_s, bảng TN1, seed independence, continuity, hiệu theo cặp TN1\n", skip]

    reg_x = regression(rows2)
    print("\nKiểm tra validation: hồi quy x = b0 + b1 λ (λ < 0,9 capacity lý thuyết):")
    for g in reg_x:
        print(f"  {g['runtime']:<9} n={g['n']}  b0={g['b0']:+.4f}  b1={g['b1']:.4f}  R2={g['R2']:.5f}")
    md_parts.append(md_validation(reg_x))
    if a.tn1:
        md_parts.append(md_seed(seed_rows))
        md_parts.append(md_continuity(cont, lam1, lam2))
        md_parts.append(paired(cells1, "TN1"))
    md_parts.append(paired(cells2, "TN2"))
    md_parts.append(runtime_table(list(a.csv) + ([a.tn1] if a.tn1 else [])))

    md_text = "\n".join(md_parts)
    print("\n" + md_text)
    if a.md:
        os.makedirs(os.path.dirname(os.path.abspath(a.md)), exist_ok=True)
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(md_text)
        print("đã ghi", a.md)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows2[0]))
            w.writeheader()
            w.writerows(rows2)
        print("đã ghi", a.out)
    if not a.no_fig:
        for path in figures(rows2, a.figdir):
            print("hình:", path)


if __name__ == "__main__":
    main()
