"""Chạy CÙNG một cấu hình trên nhiều trình thông dịch Python (có GIL / không GIL) rồi so sánh.

Hai điều được kiểm tra:
  1. Metric mô phỏng phải GIỐNG HỆT nhau giữa các trình thông dịch (cùng seed). Khác = có lỗi
     (mô phỏng phụ thuộc thời gian thật hoặc thứ tự không xác định). Đây là một bài verification.
  2. Thời gian chạy thật (run_wall_s) khác nhau thế nào. Đây là hiệu năng của CHÍNH bộ mô phỏng.

Ví dụ (Windows):
    python manage.py gil experiments\\configs\\gil_smoke.json --pythons py -3.13 "py -3.13t"
    python manage.py gil experiments\\configs\\gil_smoke.json --pythons C:\\Python313\\python.exe C:\\Python313\\python3.13t.exe
Bản free-threaded: cài từ python.org, chọn "Download free-threaded binaries" trong bộ cài.
"""
from __future__ import annotations

import argparse
import csv
import os
import shlex
import subprocess
import sys

from common.bk import ROOT
import datetime as _dt

from common.results import RAW_DIR
from common.stats import mean_ci

IGNORE = {"run_wall_s", "python", "gil_enabled", "free_threaded_build", "wall_time"}


def _read(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="So sánh GIL / no-GIL")
    p.add_argument("config")
    p.add_argument("--pythons", nargs="+", required=True,
                   help="các lệnh python, ví dụ: python3.13 python3.13t (lệnh có khoảng trắng thì đặt trong ngoặc kép)")
    a = p.parse_args(argv)

    outputs = []
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    os.makedirs(RAW_DIR, exist_ok=True)
    for i, py in enumerate(a.pythons):
        out = os.path.join(RAW_DIR, f"gil_compare__{stamp}__interp{i}.csv")  # cột python/gil_enabled ghi trong file
        cmd = shlex.split(py, posix=(os.name != "nt")) + [os.path.join(ROOT, "manage.py"), "matrix", a.config,
                                                          "--quiet", "--out", out]
        print("$", " ".join(cmd))
        subprocess.run(cmd, check=True, cwd=ROOT)
        outputs.append(cmd[-1])

    tables = [_read(o) for o in outputs]
    base = tables[0]
    same = True
    for t, py in zip(tables[1:], a.pythons[1:]):
        if len(t) != len(base):
            same = False
            print(f"[KHÁC] số dòng khác nhau với {py}")
            continue
        for r0, r1 in zip(base, t):
            for k in r0:
                if k in IGNORE:
                    continue
                if r0[k] != r1.get(k):
                    same = False
                    print(f"[KHÁC] {k}: {r0[k]} ({a.pythons[0]}) vs {r1.get(k)} ({py}) ở seed={r0.get('seed')}")
                    break
    print("\nMetric mô phỏng giống hệt nhau giữa các trình thông dịch:", "ĐẠT" if same else "KHÔNG ĐẠT")
    print(f"\n{'python':<28}{'GIL':>6}{'free-threaded':>15}{'wall/run (s)':>16}{'±CI95':>10}")
    for t, py in zip(tables, a.pythons):
        m, h = mean_ci([float(r["run_wall_s"]) for r in t])
        print(f"{py:<28}{t[0]['gil_enabled']:>6}{t[0]['free_threaded_build']:>15}{m:>16.4f}{h:>10.4f}")
    print("\nFile kết quả:", *outputs, sep="\n  ")
    if not same:
        sys.exit(1)


if __name__ == "__main__":
    main()
