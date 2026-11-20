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


def run_config(cfg: dict, out: str | None = None, quiet: bool = False) -> str:
    names = list(cfg["factors"])
    levels = [cfg["factors"][n] for n in names]
    combos = list(itertools.product(*levels))
    info = runtime_info()
    rows = []
    total = len(combos) * cfg["replications"]
    k = 0
    for combo in combos:
        factors = dict(zip(names, combo))
        for rep in range(cfg["replications"]):
            seed = cfg["seed0"] + rep
            params = {**cfg["fixed"], **factors, "seed": seed}
            t0 = time.perf_counter()
            metrics = run_scenario(cfg["scenario"], **params)
            wall = time.perf_counter() - t0
            metrics.pop("wall_time", None)
            rows.append({**factors, "seed": seed, **metrics, "run_wall_s": round(wall, 6),
                         "python": info["python"], "gil_enabled": info["gil_enabled"],
                         "free_threaded_build": info["free_threaded_build"]})
            k += 1
            if not quiet:
                print(f"[{k}/{total}] {factors} seed={seed}  ({wall:.2f}s)")
    path = out or raw_path(cfg["name"])
    write_rows(path, rows)
    meta = write_meta(path, cfg, info)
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


def write_meta(csv_path: str, cfg: dict, info: dict) -> str:
    """Ghi <csv>.meta.json: commit, có thay đổi chưa commit không, cấu hình đầy đủ, Python/GIL, CPU.

    Kế hoạch nhóm yêu cầu mỗi lần chạy ghi đủ commit hash, cấu hình, seed, phiên bản Python, GIL, máy.
    Không ghi tên máy hay tên người dùng.
    """
    meta = {
        "csv": os.path.basename(csv_path),
        "git_commit": _git("rev-parse", "HEAD") or "unknown",
        "git_dirty": bool(_git("status", "--porcelain")),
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
    a = p.parse_args(argv)
    run_config(load_config(a.config), a.out, a.quiet)


if __name__ == "__main__":
    main()
