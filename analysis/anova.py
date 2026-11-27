"""ANOVA hai factor có lặp cho TN1 (factor M = runtime, lambda = lam; r lần lặp mỗi ô).

Mô hình (Jain, The Art of Computer Systems Performance Analysis, chương 22):
    y_ijk = mu + alpha_j + beta_i + gamma_ij + e_ijk
    SSA  = b r sum(alpha_j^2)      df a - 1
    SSB  = a r sum(beta_i^2)       df b - 1
    SSAB = r sum(gamma_ij^2)       df (a - 1)(b - 1)
    SSE  = sum (y_ijk - ybar_ij)^2 df a b (r - 1)
    SST  = SSA + SSB + SSAB + SSE  (kiểm tra số học, sai số làm tròn < 1e-6 SST)
Phần trăm biến thiên = SS / SST; kiểm định F = MS / MSE với F(df, df_E), p = P(F > f).
--log: phân tích log10(y) (dùng khi độ lệch chuẩn tăng theo trung bình, Jain mục 22.5).

    python manage.py anova results/raw/tn1__....csv [--y ts_mean ts_p99 X u_core] [--log] [--out analysis/out/anova.csv]
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

ORDER = ["node", "py_nogil", "loom"]


def f_sf(f: float, d1: int, d2: int) -> float:
    """P(F > f) của phân phối F(d1, d2)."""
    try:
        from scipy.stats import f as fdist
        return float(fdist.sf(f, d1, d2))
    except ImportError:  # xấp xỉ Wilson-Hilferty khi không có scipy
        a, b = 2.0 / (9 * d1), 2.0 / (9 * d2)
        z = ((1 - b) * f ** (1 / 3) - (1 - a)) / math.sqrt(b * f ** (2 / 3) + a)
        return 0.5 * math.erfc(z / math.sqrt(2))


def f_crit(d1: int, d2: int, alpha: float = 0.05) -> float:
    try:
        from scipy.stats import f as fdist
        return float(fdist.ppf(1 - alpha, d1, d2))
    except ImportError:
        return float("nan")


def load(paths: list[str], y: str, log: bool) -> dict:
    cells: dict = defaultdict(list)
    for path in paths:
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                v = float(r[y])
                if math.isnan(v):
                    raise ValueError(f"{y} = NaN ở {r['runtime']}, lam={r['lam']}, seed={r['seed']}")
                cells[(r["runtime"], float(r["lam"]))].append(math.log10(v) if log else v)
    return cells


def anova2(cells: dict) -> dict:
    A = sorted({k[0] for k in cells}, key=lambda m: ORDER.index(m) if m in ORDER else 99)
    B = sorted({k[1] for k in cells})
    reps = {len(v) for v in cells.values()}
    if len(reps) != 1 or len(cells) != len(A) * len(B):
        raise ValueError("thiết kế không cân bằng: mỗi ô phải có cùng số lần lặp")
    a, b, r = len(A), len(B), reps.pop()
    if r < 2:
        raise ValueError("cần ít nhất 2 lần lặp mỗi ô")
    cm = {k: sum(v) / r for k, v in cells.items()}
    mu = sum(cm.values()) / (a * b)
    alpha = {m: sum(cm[(m, l)] for l in B) / b - mu for m in A}
    beta = {l: sum(cm[(m, l)] for m in A) / a - mu for l in B}
    gamma = {(m, l): cm[(m, l)] - mu - alpha[m] - beta[l] for m in A for l in B}
    ss = {
        "M": b * r * sum(x * x for x in alpha.values()),
        "lam": a * r * sum(x * x for x in beta.values()),
        "M x lam": r * sum(x * x for x in gamma.values()),
        "error": sum((y - cm[k]) ** 2 for k, v in cells.items() for y in v),
    }
    sst = sum((y - mu) ** 2 for v in cells.values() for y in v)
    if abs(sum(ss.values()) - sst) > 1e-6 * max(sst, 1e-12):
        raise AssertionError("SSA + SSB + SSAB + SSE khác SST")
    df = {"M": a - 1, "lam": b - 1, "M x lam": (a - 1) * (b - 1), "error": a * b * (r - 1)}
    mse = ss["error"] / df["error"]
    rows = []
    for src in ("M", "lam", "M x lam", "error"):
        ms = ss[src] / df[src]
        row = {"source": src, "SS": ss[src], "pct": 100 * ss[src] / sst if sst else float("nan"),
               "df": df[src], "MS": ms}
        if src != "error":
            fval = ms / mse if mse > 0 else float("inf")
            row.update(F=fval, F_crit=f_crit(df[src], df["error"]), p=f_sf(fval, df[src], df["error"]))
        rows.append(row)
    return {"rows": rows, "SST": sst, "mu": mu, "alpha": alpha, "beta": beta, "gamma": gamma,
            "a": a, "b": b, "r": r, "cell_means": cm}


def print_table(y: str, res: dict, log: bool) -> None:
    name = f"log10({y})" if log else y
    print(f"\n=== ANOVA hai factor có lặp: {name}  (a = {res['a']} runtime, b = {res['b']} mức lam, r = {res['r']}) ===")
    print(f"trung bình chung mu = {res['mu']:.4f}; SST = {res['SST']:.4f}")
    print(f"{'nguồn':<10}{'SS':>14}{'% biến thiên':>14}{'df':>5}{'MS':>14}{'F':>12}{'F_0.95':>9}{'p':>11}")
    for r in res["rows"]:
        tail = (f"{r['F']:>12.2f}{r['F_crit']:>9.2f}{r['p']:>11.2e}" if "F" in r else "")
        print(f"{r['source']:<10}{r['SS']:>14.4f}{r['pct']:>13.2f}%{r['df']:>5}{r['MS']:>14.4f}{tail}")
    print("hiệu ứng runtime alpha_j:", {k: round(v, 4) for k, v in res["alpha"].items()})
    print("hiệu ứng lam beta_i     :", {k: round(v, 4) for k, v in res["beta"].items()})


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="ANOVA hai factor có lặp (TN1)")
    p.add_argument("csv", nargs="+")
    p.add_argument("--y", nargs="+", default=["ts_mean"], help="metric phân tích (cột CSV)")
    p.add_argument("--log", action="store_true", help="phân tích log10(y)")
    p.add_argument("--out", help="ghi bảng ANOVA ra CSV")
    a = p.parse_args(argv)
    out_rows = []
    for y in a.y:
        res = anova2(load(a.csv, y, a.log))
        print_table(y, res, a.log)
        for r in res["rows"]:
            out_rows.append({"y": f"log10({y})" if a.log else y, **r})
        pct_m = next(r["pct"] for r in res["rows"] if r["source"] == "M")
        if y == "ts_mean":
            verdict = "dưới 10%: chuẩn bị TN3 (r = 100)" if pct_m < 10 else "từ 10% trở lên: không cần TN3"
            print(f"M giải thích {pct_m:.1f}% biến thiên của t_s -> {verdict}")
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        keys = ["y", "source", "SS", "pct", "df", "MS", "F", "F_crit", "p"]
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            for r in out_rows:
                w.writerow({k: r.get(k, "") for k in keys})
        print("đã ghi", a.out)


if __name__ == "__main__":
    main()
