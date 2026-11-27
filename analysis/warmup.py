"""Chọn độ dài warm-up l từ chuỗi thời gian t_s (phương pháp Welch: trung bình qua các lần lặp, rồi trung bình trượt).

Đầu vào: file <csv>__series.csv do `python manage.py matrix` ghi khi cấu hình có series_bin (vd tn2_pilot.json).
Mỗi dòng: runtime, lam, seed, bin_start (ms, thời điểm đến), ts_mean (t_s trung bình của request đến trong khoảng),
n (số request).

Cách chọn l cho mỗi ô (runtime, lam):
    1. y[b] = trung bình (không trọng số) của ts_mean qua các lần lặp, theo từng khoảng b.
    2. ma[b] = trung bình trượt cửa sổ 2w + 1 khoảng (ở hai đầu chuỗi thì cửa sổ co lại).
    3. mức ổn định s = trung bình của y trên nửa sau chuỗi (bỏ khoảng cuối vì có request chưa xong).
    4. Mô phỏng bắt đầu từ hệ rỗng nên giai đoạn chuyển tiếp là đoạn t_s còn THẤP hơn mức ổn định:
       l = điểm đầu của khoảng đầu tiên có ma[b] >= (1 - tol) s. Dao động ngẫu nhiên quanh s sau điểm này là
       phương sai, không phải chuyển tiếp (bỏ thêm dữ liệu không giảm được nó).
    5. Kiểm tra dừng: chia phần thân chuỗi thành 4 phần; nếu trung bình phần 2 và phần 4 lệch nhau quá tol x s
       thì ô bị đánh dấu "không dừng" (t_s còn trôi, thường là ô có rho xấp xỉ 1). Ô không dừng không dùng để
       chọn l và phải được ghi chú khi đọc kết quả.
l chung = max của l các ô dừng, làm tròn lên bội số của độ rộng khoảng. Ghi l chung vào tn1.json, tn2.json.

    python manage.py warmup results/raw/tn2_pilot__...__series.csv [--tol 0.1] [--w 2] [--figdir <thư mục>]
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
LABEL = {"node": "EL (Node.js)", "py_nogil": "KT (Python 3.13t, 8 thread)", "loom": "VT (Loom)"}


def load(paths: list[str]) -> dict:
    """{(runtime, lam): {bin_start: [ts_mean của từng lần lặp]}}"""
    cells: dict = defaultdict(lambda: defaultdict(list))
    for path in paths:
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                cells[(r["runtime"], float(r["lam"]))][float(r["bin_start"])].append(float(r["ts_mean"]))
    return cells


def moving_average(y: list[float], w: int) -> list[float]:
    out = []
    for i in range(len(y)):
        lo, hi = max(0, i - w), min(len(y), i + w + 1)
        out.append(sum(y[lo:hi]) / (hi - lo))
    return out


def choose_l(bins: list[float], y: list[float], w: int, tol: float) -> tuple[float, float, list[float], bool]:
    body = y[:-1] if len(y) > 2 else y            # khoảng cuối thiếu request chưa xong
    half = body[len(body) // 2:]
    steady = sum(half) / len(half)
    ma = moving_average(y, w)
    l_idx = next((i for i in range(len(body)) if ma[i] >= (1.0 - tol) * steady), len(body) - 1)
    q = max(1, len(body) // 4)
    q2, q4 = body[q:2 * q], body[-q:]
    stationary = abs(sum(q2) / len(q2) - sum(q4) / len(q4)) <= tol * steady
    return bins[l_idx], steady, ma, stationary


def analyse(paths: list[str], w: int = 2, tol: float = 0.1) -> tuple[list[dict], float, dict]:
    cells = load(paths)
    rows, curves = [], {}
    width = None
    for key in sorted(cells, key=lambda k: (ORDER.index(k[0]) if k[0] in ORDER else 99, k[1])):
        per_bin = cells[key]
        bins = sorted(per_bin)
        if width is None and len(bins) > 1:
            width = bins[1] - bins[0]
        y = [sum(per_bin[b]) / len(per_bin[b]) for b in bins]
        l, steady, ma, stat = choose_l(bins, y, w, tol)
        rows.append({"runtime": key[0], "lam": key[1], "reps": len(per_bin[bins[0]]), "steady_ts": steady, "l": l,
                     "stationary": stat})
        curves[key] = (bins, y, ma)
    width = width or 1000.0
    ls = [r["l"] for r in rows if r["stationary"]] or [r["l"] for r in rows]
    l_all = math.ceil(max(ls) / width) * width if rows else 0.0
    return rows, l_all, curves


def plot(curves: dict, l_all: float, figdir: str) -> str | None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("không có matplotlib: bỏ qua hình")
        return None
    runtimes = [r for r in ORDER if any(k[0] == r for k in curves)] or sorted({k[0] for k in curves})
    fig, axes = plt.subplots(1, len(runtimes), figsize=(4.2 * len(runtimes), 3.6), sharey=True)
    if len(runtimes) == 1:
        axes = [axes]
    for ax, rt in zip(axes, runtimes):
        for (r, lam), (bins, _y, ma) in sorted(curves.items()):
            if r == rt:
                ax.plot([b / 1000 for b in bins], ma, lw=1.2, label=f"λ={lam:g}")
        ax.axvline(l_all / 1000, color="k", ls="--", lw=0.8)
        ax.set_yscale("log")
        ax.set_title(LABEL.get(rt, rt))
        ax.set_xlabel("thời điểm đến (s mô phỏng)")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("t_s, trung bình trượt (ms)")
    axes[-1].legend(fontsize=7, ncol=2)
    fig.tight_layout()
    os.makedirs(figdir, exist_ok=True)
    path = os.path.join(figdir, "warmup_ts.png")
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Chọn warm-up từ chuỗi t_s (Welch)")
    p.add_argument("series", nargs="+", help="file *__series.csv")
    p.add_argument("--w", type=int, default=2, help="nửa cửa sổ trung bình trượt (số khoảng)")
    p.add_argument("--tol", type=float, default=0.1, help="sai lệch cho phép so với mức ổn định")
    p.add_argument("--figdir", default=os.path.join(ROOT, "analysis", "out"))
    a = p.parse_args(argv)
    rows, l_all, curves = analyse(a.series, a.w, a.tol)
    print(f"{'runtime':<10}{'lam':>6}{'reps':>6}{'t_s ổn định':>14}{'l (ms)':>10}  dừng")
    for r in rows:
        print(f"{r['runtime']:<10}{r['lam']:>6g}{r['reps']:>6}{r['steady_ts']:>14.2f}{r['l']:>10.0f}  "
              f"{'có' if r['stationary'] else 'KHÔNG'}")
    print(f"\nl chung (max các ô dừng, làm tròn lên): {l_all:.0f} ms")
    fig = plot(curves, l_all, a.figdir)
    if fig:
        print("hình:", fig)


if __name__ == "__main__":
    main()
