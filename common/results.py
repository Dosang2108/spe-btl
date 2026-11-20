"""Ghi kết quả thô và thông tin môi trường chạy.

Quy tắc: file trong results/raw/ chỉ được tạo bởi script, KHÔNG sửa tay.
"""
from __future__ import annotations

import csv
import datetime as _dt
import os
import platform
import sys
import sysconfig

from common.bk import ROOT

RAW_DIR = os.path.join(ROOT, "results", "raw")


def runtime_info() -> dict:
    gil_fn = getattr(sys, "_is_gil_enabled", None)
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "free_threaded_build": bool(sysconfig.get_config_var("Py_GIL_DISABLED")),
        "gil_enabled": bool(gil_fn()) if gil_fn else True,
        "platform": platform.platform(),
    }


def runtime_tag() -> str:
    info = runtime_info()
    gil = "gil" if info["gil_enabled"] else "nogil"
    return f"py{info['python']}-{gil}"


def raw_path(name: str) -> str:
    os.makedirs(RAW_DIR, exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    return os.path.join(RAW_DIR, f"{name}__{stamp}__{runtime_tag()}.csv")


def write_rows(path: str, rows: list[dict]) -> str:
    if not rows:
        raise ValueError("không có dòng nào để ghi")
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    return path
