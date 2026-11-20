"""Ba cách khởi chạy một NBEventLoop (mục 4 của đề: asyncio.run, asyncio.Runner, custom event loop).

    launch(loop, "run")     asyncio.run(...)                       giống BkSysCoEventLoop.run() của thầy
    launch(loop, "runner")  with asyncio.Runner() as r: r.run(...) cần Python >= 3.11
    launch(loop, "custom")  asyncio.new_event_loop() + run_until_complete(...), tự đóng loop

Cách khởi chạy chỉ quyết định event loop asyncio nào chạy coroutine `_run_async` của NBEventLoop.
Thời gian mô phỏng vẫn do bộ lập lịch DES (NBEventLoop) điều khiển, nên với cùng seed, metric mô phỏng
phải GIỐNG HỆT nhau giữa ba cách; chỉ thời gian chạy thật được phép khác (test: tests/test_runtimes.py).
"""
from __future__ import annotations

import asyncio

LAUNCHERS = ("run", "runner", "custom")


def launch(loop, how: str = "run") -> dict:
    """Chạy `loop` (một NBEventLoop) theo cách `how`, trả về thống kê của loop."""
    if how == "run":
        return asyncio.run(loop._run_async())
    if how == "runner":
        if not hasattr(asyncio, "Runner"):
            raise RuntimeError("asyncio.Runner cần Python >= 3.11")
        with asyncio.Runner() as runner:
            return runner.run(loop._run_async())
    if how == "custom":
        ev_loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(ev_loop)
            return ev_loop.run_until_complete(loop._run_async())
        finally:
            try:
                ev_loop.run_until_complete(ev_loop.shutdown_asyncgens())
            finally:
                asyncio.set_event_loop(None)
                ev_loop.close()
    raise ValueError(f"launcher phải thuộc {LAUNCHERS}, nhận '{how}'")
