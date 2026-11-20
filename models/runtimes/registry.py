"""Bảng tên runtime -> lớp mô hình + tham số mặc định.

Năm cấu hình runtime được so sánh trong experiments/configs/runtime_compare.json:
    spring        Spring MVC + Tomcat, tắt virtual thread  (thread based)
    loom          Spring + virtual thread (Loom)          (thread based)
    node          Node.js 1 process                       (function based)
    node_cluster  Node.js cluster, 4 worker               (function based)
    bun           Bun, cùng cấu trúc Node.js, khác biệt là tham số (function based)
Thêm:
    mq            hàng đợi tin nhắn M/M/c/K               (data based)

Tham số truyền thêm (vd threads=3, cores=None) GHI ĐÈ mặc định; tên tham số sai sẽ ném TypeError
(không có tham số nào bị bỏ qua âm thầm).
"""
from __future__ import annotations

from models.runtimes.data_based import MessageQueueRuntime
from models.runtimes.function_based import EventLoopRuntime
from models.runtimes.thread_based import SpringLoom, SpringPlatformThreads

RUNTIMES: dict[str, tuple[type, dict]] = {
    "spring": (SpringPlatformThreads, dict(name="spring")),
    "loom": (SpringLoom, dict(name="loom")),
    "node": (EventLoopRuntime, dict(name="node", workers=1)),
    "node_cluster": (EventLoopRuntime, dict(name="node_cluster", workers=4, cores=4)),
    "bun": (EventLoopRuntime, dict(name="bun", workers=1)),
    "mq": (MessageQueueRuntime, dict(name="mq")),
}

COMPARED = ["spring", "loom", "node", "node_cluster", "bun"]


def make_runtime(runtime: str, lp_id: int, streams, warmup: float, **params):
    if runtime not in RUNTIMES:
        raise ValueError(f"runtime '{runtime}' không có. Chọn: {list(RUNTIMES)}")
    cls, defaults = RUNTIMES[runtime]
    return cls(lp_id, streams, warmup, **{**defaults, **params})
