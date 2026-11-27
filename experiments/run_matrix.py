"""Chạy một ma trận thí nghiệm từ file JSON và ghi kết quả thô vào results/raw/.

File cấu hình (xem experiments/configs/*.json):
{
  "name": "channel_mode_x_load",
  "scenario": "channel",
  "fixed":   {"mu_p": 1.0, "mu_r": 1.0, "K": 5, "horizon": 20000, "warmup": 1000},
  "factors": {"mode": ["blocking", "nonblocking"], "lam": [0.3, 0.5, 0.7]},
  "replications": 5,
  "seed0": 1
}
Mỗi tổ hợp mức của các factor được chạy `replications` lần với seed = seed0, seed0+1, ...
=> CÙNG bộ seed cho mọi tổ hợp (CRN), giúp so sánh cặp chính xác hơn.

Mỗi dòng CSV = một lần chạy: các factor, seed, mọi metric, thời gian chạy thật, thông tin Python/GIL.
Nếu kịch bản trả khoá "_series" (fixed có series_bin, xem scenarios/loadgen.py), chuỗi thời gian t_s theo
thời điểm đến được ghi ra file thứ hai <csv>__series.csv (một dòng mỗi khoảng: factor, seed, bin_start,
ts_mean, n), dùng cho analysis/warmup.py.
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import platform
import subprocess
import time

from common.bk import ROOT
from common.results import raw_path, runtime_info, write_rows
from experiments.registry import run_scenario


def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    for key in ("name", "scenario", "factors"):
        if key not in cfg:
            raise ValueError(f"cấu hình thiếu khoá '{key}'")
    cfg.setdefault("fixed", {})
    cfg.setdefault("replications", 5)
    cfg.setdefault("seed0", 1)
    return cfg


def _one(job: tuple) -> tuple:
    scenario, factors, seed, params = job
    t0 = time.perf_counter()
    metrics = run_scenario(scenario, **params)
    return factors, seed, metrics, time.perf_counter() - t0


def run_config(cfg: dict, out: str | None = None, quiet: bool = False, jobs: int = 1) -> str:
    """jobs > 1: chạy các lần chạy độc lập trên nhiều process; thứ tự dòng và kết quả giống hệt jobs = 1
    (mỗi lần chạy chỉ phụ thuộc seed của nó), chỉ run_wall_s khác."""
    names = list(cfg["factors"])
    levels = [cfg["factors"][n] for n in names]
    combos = list(itertools.product(*levels))
    info = runtime_info()
    git = git_state()   # lấy TRƯỚC khi chạy: file CSV mới ghi ra không được làm "dirty" chính lần chạy này
    rows = []
    series_rows = []
    work = []
    for combo in combos:
        factors = dict(zip(names, combo))
        for rep in range(cfg["replications"]):
            seed = cfg["seed0"] + rep
            work.append((cfg["scenario"], factors, seed, {**cfg["fixed"], **factors, "seed": seed}))
    total = len(work)
    if jobs > 1:
        from concurrent.futures import ProcessPoolExecutor
        pool = ProcessPoolExecutor(max_workers=jobs)
        results = pool.map(_one, work)
    else:
        pool = None
        results = map(_one, work)
    try:
        for k, (factors, seed, metrics, wall) in enumerate(results, 1):
            metrics.pop("wall_time", None)
            for b, m, n in metrics.pop("_series", None) or []:
                series_rows.append({**factors, "seed": seed, "bin_start": b, "ts_mean": m, "n": n})
            rows.append({**factors, "seed": seed, **metrics, "run_wall_s": round(wall, 6),
                         "python": info["python"], "gil_enabled": info["gil_enabled"],
                         "free_threaded_build": info["free_threaded_build"]})
            if not quiet:
                print(f"[{k}/{total}] {factors} seed={seed}  ({wall:.2f}s)", flush=True)
    finally:
        if pool is not None:
            pool.shutdown()
    path = out or raw_path(cfg["name"])
    write_rows(path, rows)
    if series_rows:
        series_path = os.path.splitext(path)[0] + "__series.csv"
        write_rows(series_path, series_rows)
        if not quiet:
            print(f"Chuỗi thời gian t_s (warm-up): {series_path}")
    meta = write_meta(path, cfg, info, git)
    if not quiet:
        print(f"Đã ghi {len(rows)} dòng vào {path}")
        print(f"Thông tin lần chạy (commit, cấu hình, máy): {meta}")
    return path


def _git(*args: str) -> str:
    try:
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def git_state() -> dict:
    """Commit hiện tại và có thay đổi chưa commit trong CODE không.

    Bỏ qua results/raw/ (log thô do script ghi, kể cả các ma trận khác đang chạy song song) và report/ (báo cáo
    LaTeX, không ảnh hưởng mô phỏng); tính vào thì mọi lần chạy đều thành "dirty".
    """
    return {
        "git_commit": _git("rev-parse", "HEAD") or "unknown",
        "git_dirty": bool(_git("status", "--porcelain", "--", ".", ":(exclude)results/raw", ":(exclude)report")),
    }


def write_meta(csv_path: str, cfg: dict, info: dict, git: dict | None = None) -> str:
    """Ghi <csv>.meta.json: commit, có thay đổi chưa commit không, cấu hình đầy đủ, Python/GIL, CPU.

    Kế hoạch nhóm yêu cầu mỗi lần chạy ghi đủ commit hash, cấu hình, seed, phiên bản Python, GIL, máy.
    Không ghi tên máy hay tên người dùng. git: kết quả git_state() lấy lúc BẮT ĐẦU chạy.
    """
    git = git or git_state()
    meta = {
        "csv": os.path.basename(csv_path),
        "git_commit": git["git_commit"],
        "git_dirty": git["git_dirty"],
        "config": cfg,
        "runtime": info,
        "machine": {"arch": platform.machine(), "processor": platform.processor(), "cpu_count": os.cpu_count()},
    }
    meta_path = os.path.splitext(csv_path)[0] + ".meta.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return meta_path


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Chạy ma trận thí nghiệm")
    p.add_argument("config")
    p.add_argument("--out", help="đường dẫn CSV (mặc định results/raw/<name>__<thời gian>__<python>.csv)")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--jobs", type=int, default=1, help="số process chạy song song (kết quả không đổi)")
    a = p.parse_args(argv)
    run_config(load_config(a.config), a.out, a.quiet, a.jobs)


if __name__ == "__main__":
    main()
