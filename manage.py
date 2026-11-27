"""Điểm chạy chung cho cả nhóm (thay cho Makefile, chạy được trên Windows).

    python manage.py check                 kiểm tra môi trường: đường dẫn bkitevsim, Python, GIL
    python manage.py samples               chạy 3 demo gốc của thầy (bắt buộc đọc trace trước khi code)
    python manage.py test                  chạy toàn bộ test (verification + validation)
    python manage.py verify                test nhanh hơn: lớp non-blocking, lỗi bkitevsim, mô hình runtime
    python manage.py queue   ...           validation 6 mô hình hàng đợi    (--help để xem tham số)
    python manage.py network ...           validation mạng Jackson
    python manage.py channel ...           blocking vs non-blocking
    python manage.py fanout  ...           so sánh future / gather / as_completed / taskgroup
    python manage.py mechanisms callback|pubsub|stream   callback thuần, pub/sub, StreamReader/StreamWriter
    python manage.py runtime ...           client open-loop + mô hình asyncio, Node.js, Bun, Python bỏ GIL, Loom
    python manage.py matrix  <config.json> [--jobs N]  chạy ma trận thí nghiệm, ghi results/raw/
    python manage.py warmup <..__series.csv>           chọn warm-up l (Welch) từ chuỗi t_s, vẽ hình
    python manage.py anova  <tn1.csv>                  ANOVA hai factor có lặp (TN1)
    python manage.py tn2    <tn2.csv>                  bảng, tiêu chí dừng 5%, capacity, hồi quy, hình (TN2)
    python manage.py gil <config.json> --pythons <py1> <py2>   so sánh GIL / no-GIL
    python manage.py summarize <csv...> --by <cột>             bảng trung bình ± KTC 95%
    python manage.py report [--figdir <thư mục>]               mọi bảng + hình của báo cáo từ results/raw/
"""
from __future__ import annotations

import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def cmd_check(_argv):
    from common import bk
    from common.results import runtime_info
    path = bk.load()
    print("bkitevsim  :", path)
    for k, v in runtime_info().items():
        print(f"{k:<11}:", v)
    try:
        import asyncio
        print("TaskGroup  :", "có" if hasattr(asyncio, "TaskGroup") else "KHÔNG (cần Python >= 3.11)")
    except Exception as e:  # pragma: no cover
        print("asyncio lỗi:", e)


def cmd_samples(_argv):
    from common import bk
    path = bk.find_bkitevsim()
    for mod in ["apps.synchronous_sequential_app", "apps.distributed_sequential_app", "scenarios.coroutine_network_sim"]:
        print(f"\n===== {mod} =====")
        subprocess.run([sys.executable, "-m", mod], cwd=path, check=False,
                       env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})


def _run_tests(pattern: str) -> None:
    suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"), pattern=pattern, top_level_dir=ROOT)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)


def cmd_test(_argv):
    _run_tests("test_*.py")


def cmd_verify(_argv):
    _run_tests("test_[nbr]*.py")  # test_nbloop.py, test_bkitevsim_bugs.py, test_runtimes.py


def _module_main(modname):
    def run(argv):
        mod = __import__(modname, fromlist=["main"])
        mod.main(argv)
    return run


COMMANDS = {
    "check": cmd_check,
    "samples": cmd_samples,
    "test": cmd_test,
    "verify": cmd_verify,
    "queue": _module_main("models.queues.run_queue"),
    "network": _module_main("models.network.jackson"),
    "channel": _module_main("scenarios.channel"),
    "fanout": _module_main("scenarios.fanout"),
    "mechanisms": _module_main("scenarios.mechanisms"),
    "runtime": _module_main("scenarios.loadgen"),
    "matrix": _module_main("experiments.run_matrix"),
    "warmup": _module_main("analysis.warmup"),
    "anova": _module_main("analysis.anova"),
    "tn2": _module_main("analysis.tn2"),
    "gil": _module_main("experiments.gil_compare"),
    "summarize": _module_main("analysis.summarize"),
    "report": _module_main("analysis.report"),
}


def main():
    # Windows: stdout chuyển hướng ra file dùng cp1252, in tiếng Việt sẽ UnicodeEncodeError
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(0 if len(sys.argv) < 2 else 2)
    COMMANDS[sys.argv[1]](sys.argv[2:])


if __name__ == "__main__":
    main()
