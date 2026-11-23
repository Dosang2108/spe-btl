"""Sinh bảng và hình cho báo cáo từ log thô trong results/raw/ (TV4; bước 9, 10).

Mọi con số trong báo cáo phải truy được về một file CSV: script chỉ đọc results/raw/, ghi ra analysis/out/
(không sửa log thô). Mỗi bảng và hình ghi tên file CSV nguồn.

    python manage.py report                                   # mọi thí nghiệm có log hợp lệ
    python manage.py report --figdir report/phase2/figures    # chép thêm hình vào thư mục báo cáo

Chọn file nguồn: với mỗi tên thí nghiệm, lấy lần chạy MỚI NHẤT có .meta.json ghi git_dirty = false và không
nằm trong results/EXCLUDED.md.

Kết quả (analysis/out/):
    report.md                              mọi bảng (trung bình ± nửa độ rộng KTC 95% qua các lần lặp)
    figures/ketqua_latency_theo_lambda.png độ trễ trung bình theo lam, 8 runtime, theo io_mean x cpu_cv2
    figures/ketqua_goodput_theo_lambda.png goodput theo lam
    figures/spring_threads.png             trần thread Tomcat
Hình cần matplotlib (chỉ dùng cho phân tích, mô phỏng không cần); thiếu thì chỉ sinh bảng.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import shutil
from collections import defaultdict

from common.bk import ROOT
from common.stats import mean_ci
from models.queues.analytic import mmck, model_params
from models.runtimes.registry import BASELINES, COMPARED, group_of

RAW = os.path.join(ROOT, "results", "raw")
OUT = os.path.join(ROOT, "analysis", "out")
RUNTIMES = COMPARED + BASELINES   # thứ tự cố định: màu đi theo runtime, không theo thứ hạng
# bảng màu phân loại 8 slot (đã kiểm định mù màu, chế độ sáng cho bản in); thêm marker và kiểu nét
# (theo cách tiếp cận) để không phân biệt chỉ bằng màu
COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "*"]
LINESTYLE = {"event_loop": "-", "kernel_thread": "--", "virtual_thread": ":"}
# cặp so sánh (A, B): mỗi cặp khác nhau ở một cơ chế
PAIRS = [("spring", "loom"), ("py_gil", "py_nogil"), ("node_cluster", "bun"), ("node", "asyncio"),
         ("py_nogil", "loom"), ("node", "loom")]


# ---------------------------------------------------------------- đọc log thô
def _excluded() -> set[str]:
    path = os.path.join(ROOT, "results", "EXCLUDED.md")
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return {os.path.basename(t.strip("`|")) for line in f for t in line.split() if t.strip("`|").endswith(".csv")}


def _meta(csv_path: str) -> dict | None:
    meta = os.path.splitext(csv_path)[0] + ".meta.json"
    if not os.path.exists(meta):
        return None
    with open(meta, encoding="utf-8") as f:
        return json.load(f)


def find_run(name: str) -> str | None:
    """Lần chạy mới nhất, hợp lệ (git_dirty = false, không bị loại) của thí nghiệm `name`."""
    bad = _excluded()
    for path in sorted(glob.glob(os.path.join(RAW, f"{name}__*.csv")), reverse=True):
        meta = _meta(path)
        if os.path.basename(path) in bad or meta is None or meta.get("git_dirty", True):
            continue
        return path
    return None


def load(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def levels(rows: list[dict], col: str) -> list[str]:
    return sorted({r[col] for r in rows}, key=lambda v: (num(v), v))


def group(rows: list[dict], cols: list[str]) -> dict[tuple, list[dict]]:
    g: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        g[tuple(r[c] for c in cols)].append(r)
    return g


def fmt(m: float, h: float, digits: int = 4) -> str:
    if m != m:
        return "nan"
    return f"{m:.{digits}g} ± {h:.2g}" if h == h else f"{m:.{digits}g}"


def md_table(head: list[str], body: list[list[str]]) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(row) + " |" for row in body]
    return "\n".join(out)


# ---------------------------------------------------------------- kiểm tra hợp lý
def sanity(rows: list[dict]) -> list[str]:
    """Bảo toàn request và X <= X_all; trả danh sách dòng vi phạm (rỗng là đạt)."""
    bad = []
    for i, r in enumerate(rows):
        n = num(r["arrivals"])
        parts = sum(num(r[k]) for k in ("ok", "timeouts", "rejects", "errors", "in_flight"))
        if abs(n - parts) > 1e-9 or num(r["X"]) > num(r["X_all"]) + 1e-12:
            bad.append(f"dòng {i + 2}: {r.get('runtime')} lam={r.get('lam')} seed={r.get('seed')}")
    return bad


# ---------------------------------------------------------------- validation hàng đợi
QUEUE_METRICS = ["L", "Lq", "W", "U", "P_block", "X"]


def queue_section(path: str) -> str:
    rows = load(path)
    fixed = (_meta(path) or {}).get("config", {}).get("fixed", {})
    mu, c_in, K_in = fixed.get("mu", 1.0), fixed.get("c"), fixed.get("K")
    body, n_ok, n_tot, worst = [], 0, 0, 0.0
    for (model, lam), rs in sorted(group(rows, ["model", "lam"]).items(), key=lambda kv: (kv[0][0], num(kv[0][1]))):
        c, K = model_params(model, c_in, K_in)
        ref = mmck(num(lam), mu, c, K)
        for m in QUEUE_METRICS:
            a = ref[m]
            if a != a:          # U của M/M/inf không xác định
                continue
            mean, half = mean_ci([num(r[m]) for r in rs])
            rel = abs(mean - a) / abs(a) if a else abs(mean - a)
            ok = abs(mean - a) <= half or rel < 0.02
            n_tot += 1
            n_ok += ok
            if a:
                worst = max(worst, rel)
            body.append([model, lam, m, f"{a:.5g}", fmt(mean, half, 5), f"{rel:.2%}" if a else f"{rel:.2g} (tuyệt đối)",
                         "đạt" if ok else "KHÔNG"])
    reps = len(levels(rows, "seed"))
    head = ["mô hình", "lam", "metric", "giải tích", "mô phỏng (± KTC 95%)", "sai số", "trong KTC hoặc < 2%"]
    return (f"## Validation công cụ DES: 6 mô hình hàng đợi\n\nNguồn: `results/raw/{os.path.basename(path)}` "
            f"(mu = {mu}, c = {c_in}, K = {K_in}, horizon = {fixed.get('horizon')}, warm-up = {fixed.get('warmup')}, "
            f"{reps} lần lặp mỗi ô).\n\n"
            f"Đạt {n_ok}/{n_tot} (tiêu chí: giá trị giải tích nằm trong KTC 95% hoặc sai số tương đối < 2%); "
            f"sai số tương đối lớn nhất {worst:.2%}. Với {n_tot} phép so ở mức 95%, trung bình khoảng "
            f"{0.05 * n_tot:.1f} ô nằm ngoài KTC chỉ do ngẫu nhiên; sai số tương đối lớn ở P_block là do xác suất "
            "rất nhỏ (biến cố hiếm), còn M/M/1 ở rho = 0.9 hội tụ chậm (tương quan cao) nên KTC rộng.\n\n"
            + md_table(head, body) + "\n")


# ---------------------------------------------------------------- so sánh runtime
RT_METRICS = ["X", "latency_mean", "latency_p99", "P_timeout", "u_cpu"]


def runtime_section(path: str) -> str:
    rows = load(path)
    parts = [f"## So sánh 8 mô hình runtime (runtime_compare_v2)\n\nNguồn: `results/raw/{os.path.basename(path)}`. "
             "Đơn vị: X request/ms, độ trễ ms. Độ trễ chỉ tính request ok (nan khi không request nào ok). "
             "u_cpu không cùng nghĩa giữa các runtime (docs/03-huong-dan-doc-code.md mục 8).\n"]
    bad = sanity(rows)
    parts.append("Kiểm tra bảo toàn (arrivals = ok + timeouts + rejects + errors + in_flight) và X <= X_all: "
                 + ("đạt mọi dòng.\n" if not bad else f"{len(bad)} dòng vi phạm: {'; '.join(bad[:5])}\n"))
    for io in levels(rows, "io_mean"):
        for cv in levels(rows, "cpu_cv2"):
            sub = [r for r in rows if r["io_mean"] == io and r["cpu_cv2"] == cv]
            body = []
            for lam in levels(sub, "lam"):
                for rt in RUNTIMES:
                    rs = [r for r in sub if r["lam"] == lam and r["runtime"] == rt]
                    if rs:
                        body.append([lam, rt] + [fmt(*mean_ci([num(r[m]) for r in rs])) for m in RT_METRICS])
            parts.append(f"### io_mean = {io} ms, cpu_cv2 = {cv}\n\n"
                         + md_table(["lam", "runtime"] + RT_METRICS, body) + "\n")
    parts.append(paired_section(rows))
    return "\n".join(parts)


def paired_section(rows: list[dict]) -> str:
    """Hiệu số cặp cùng seed (CRN): latency_mean(A) - latency_mean(B) và X(A) - X(B)."""
    idx = {(r["runtime"], r["lam"], r["io_mean"], r["cpu_cv2"], r["seed"]): r for r in rows}
    seeds = levels(rows, "seed")
    body = []
    for a, b in PAIRS:
        for io in levels(rows, "io_mean"):
            for cv in levels(rows, "cpu_cv2"):
                for lam in levels(rows, "lam"):
                    dl, dx = [], []
                    for seed in seeds:
                        ra, rb = idx.get((a, lam, io, cv, seed)), idx.get((b, lam, io, cv, seed))
                        if ra and rb:
                            dx.append(num(ra["X"]) - num(rb["X"]))
                            la, lb = num(ra["latency_mean"]), num(rb["latency_mean"])
                            if la == la and lb == lb:
                                dl.append(la - lb)
                    if not dx:
                        continue
                    ml, hl = mean_ci(dl)
                    sig = "có" if hl == hl and abs(ml) > hl else ("không" if hl == hl else "-")
                    body.append([f"{a} - {b}", io, cv, lam, fmt(ml, hl), sig, fmt(*mean_ci(dx))])
    head = ["cặp", "io_mean", "cpu_cv2", "lam", "hiệu latency_mean (ms)", "khác có ý nghĩa", "hiệu X"]
    return ("### So sánh cặp cùng seed (CRN)\n\n'Khác có ý nghĩa' = KTC 95% của hiệu latency không chứa 0. "
            "Hiệu latency chỉ tính các seed mà cả hai runtime có request ok.\n\n" + md_table(head, body) + "\n")


# ---------------------------------------------------------------- ba ma trận nhỏ
def small_section(title: str, path: str, by: list[str], metrics: list[str]) -> str:
    rows = load(path)
    body = []
    for key, rs in sorted(group(rows, by).items(), key=lambda kv: [(num(v), v) for v in kv[0]]):
        body.append(list(key) + [fmt(*mean_ci([num(r.get(m)) for r in rs])) for m in metrics])
    bad = sanity(rows)
    return (f"## {title}\n\nNguồn: `results/raw/{os.path.basename(path)}`. Kiểm tra bảo toàn: "
            + ("đạt.\n\n" if not bad else f"{len(bad)} dòng vi phạm.\n\n") + md_table(by + metrics, body) + "\n")


# ---------------------------------------------------------------- hình
def _plt():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt
    except ImportError:
        return None


INK, MUTED, GRID = "#2c2c2a", "#55544f", "#e4e3df"


def _style(ax) -> None:
    ax.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#8a8984")
    ax.tick_params(colors=MUTED, labelsize=8)


def _save(fig, fname: str, src: str) -> str:
    fig.text(0.01, 0.005, f"Nguồn: results/raw/{src}", fontsize=6, color="#8a8984")
    path = os.path.join(OUT, "figures", fname)
    fig.savefig(path, dpi=200)
    return path


def fig_runtime(plt, rows: list[dict], metric: str, ylabel: str, fname: str, log: bool, src: str) -> str:
    ios, cvs = levels(rows, "io_mean"), levels(rows, "cpu_cv2")
    fig, axes = plt.subplots(len(ios), len(cvs), figsize=(4.4 * len(cvs), 3.3 * len(ios)), squeeze=False, sharex=True)
    for i, io in enumerate(ios):
        for j, cv in enumerate(cvs):
            ax = axes[i][j]
            _style(ax)
            sub = [r for r in rows if r["io_mean"] == io and r["cpu_cv2"] == cv]
            for k, rt in enumerate(RUNTIMES):
                xs, ys, es = [], [], []
                for lam in levels(sub, "lam"):
                    m, h = mean_ci([num(r[metric]) for r in sub if r["runtime"] == rt and r["lam"] == lam])
                    if m == m:
                        xs.append(num(lam))
                        ys.append(m)
                        es.append(h if h == h else 0.0)
                if xs:
                    ax.errorbar(xs, ys, yerr=es, color=COLORS[k], marker=MARKERS[k], markersize=4, linewidth=1.6,
                                linestyle=LINESTYLE[group_of(rt)], capsize=2, label=rt)
            if metric == "X":   # đường tham chiếu X = lam (mọi request đều thành công)
                lams = [num(v) for v in levels(sub, "lam")]
                ax.plot(lams, lams, color="#b5b4ad", linewidth=1, zorder=0, label="X = lam")
            if log:
                ax.set_yscale("log")
            ax.set_title(f"io_mean = {io} ms, cpu_cv2 = {cv}", fontsize=9, color=INK)
            if i == len(ios) - 1:
                ax.set_xlabel("lam (request/ms)", fontsize=8, color=MUTED)
            if j == 0:
                ax.set_ylabel(ylabel, fontsize=8, color=MUTED)
    h, lab = axes[0][0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=len(lab), fontsize=8, frameon=False, bbox_to_anchor=(0.5, 0.02))
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    path = _save(fig, fname, src)
    plt.close(fig)
    return path


def fig_spring(plt, rows: list[dict], fname: str, src: str) -> str:
    ios = levels(rows, "io_mean")
    ramp = ["#86b6ef", "#2a78d6", "#104281"]   # thứ bậc số thread: một hue, nhạt -> đậm
    fig, axes = plt.subplots(1, len(ios), figsize=(4.4 * len(ios), 3.2), squeeze=False)
    for j, io in enumerate(ios):
        ax = axes[0][j]
        _style(ax)
        sub = [r for r in rows if r["io_mean"] == io]
        lams = [num(v) for v in levels(sub, "lam")]
        ax.plot(lams, lams, color="#b5b4ad", linewidth=1, zorder=0, label="X = lam")
        for k, th in enumerate(levels(sub, "threads")):
            ys = [mean_ci([num(r["X"]) for r in sub if r["threads"] == th and r["lam"] == lam])[0]
                  for lam in levels(sub, "lam")]
            ax.plot(lams, ys, color=ramp[k % 3], marker="o", markersize=4, linewidth=1.6, label=f"{th} thread")
        ax.set_title(f"spring, io_mean = {io} ms", fontsize=9, color=INK)
        ax.set_xlabel("lam (request/ms)", fontsize=8, color=MUTED)
        ax.set_ylabel("goodput X (request/ms)", fontsize=8, color=MUTED)
        ax.legend(fontsize=7, frameon=False)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    path = _save(fig, fname, src)
    plt.close(fig)
    return path


# ---------------------------------------------------------------- main
SMALL = [
    ("Trần thread Tomcat (spring_threads)", "spring_threads", ["threads", "io_mean", "lam"],
     ["X", "latency_mean", "P_timeout", "u_threads", "Lq_threads"]),
    ("Pinning của Loom (loom_pinning)", "loom_pinning", ["jdk", "p_pin", "io_mean", "lam"],
     ["X", "latency_mean", "latency_p99", "P_timeout", "pinned", "u_cpu"]),
    ("Chi phí tạo thread của Python (py_thread_cost)", "py_thread_cost", ["runtime", "spawn_cost", "lam"],
     ["X", "latency_mean", "latency_p99", "P_timeout", "u_cpu"]),
]


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Sinh bảng và hình cho báo cáo từ results/raw/")
    p.add_argument("--figdir", help="chép thêm các hình vào thư mục này (vd report/phase2/figures)")
    a = p.parse_args(argv)
    os.makedirs(os.path.join(OUT, "figures"), exist_ok=True)
    sections = ["# Kết quả thí nghiệm (sinh tự động bởi analysis/report.py, không sửa tay)\n"]
    figs: list[str] = []
    plt = _plt()
    if plt is None:
        print("Không có matplotlib: chỉ sinh bảng, bỏ qua hình.")

    q = find_run("queue_validation")
    sections.append(queue_section(q) if q else "## Validation 6 mô hình hàng đợi\n\nChưa có log hợp lệ.\n")
    v2 = find_run("runtime_compare_v2")
    if v2:
        sections.append(runtime_section(v2))
        if plt:
            rows = load(v2)
            src = os.path.basename(v2)
            figs.append(fig_runtime(plt, rows, "latency_mean", "latency_mean (ms, thang log)",
                                    "ketqua_latency_theo_lambda.png", True, src))
            figs.append(fig_runtime(plt, rows, "X", "goodput X (request/ms)",
                                    "ketqua_goodput_theo_lambda.png", False, src))
    else:
        sections.append("## So sánh 8 mô hình runtime\n\nChưa có log hợp lệ.\n")
    for title, name, by, metrics in SMALL:
        path = find_run(name)
        sections.append(small_section(title, path, by, metrics) if path else f"## {title}\n\nChưa có log hợp lệ.\n")
        if path and name == "spring_threads" and plt:
            figs.append(fig_spring(plt, load(path), "spring_threads.png", os.path.basename(path)))

    md_path = os.path.join(OUT, "report.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(sections))
    print(f"Đã ghi {md_path}")
    for fp in figs:
        print(f"Đã ghi {fp}")
        if a.figdir:
            os.makedirs(a.figdir, exist_ok=True)
            shutil.copy2(fp, a.figdir)
    if a.figdir and figs:
        print(f"Đã chép {len(figs)} hình vào {a.figdir}")


if __name__ == "__main__":
    main()
