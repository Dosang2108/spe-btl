"""Bảng tên runtime -> lớp mô hình + tham số mặc định, xếp theo ba cách tiếp cận bất đồng bộ của thầy.

Năm hệ thống chính (COMPARED):
    asyncio       Python asyncio, 1 event loop                        (event loop)
    node          Node.js 1 process                                   (event loop)
    bun           Bun, 4 Worker = 4 kernel thread, mỗi thread 1 event loop  (multi kernel thread)
    py_nogil      Python 3.13t bỏ GIL, mỗi request một thread         (multi kernel thread)
    loom          Spring + virtual thread (Loom)                      (multi virtual thread)
Ba mốc so sánh (BASELINES), mỗi cái chỉ khác một hệ thống chính ở đúng một điểm:
    node_cluster  Node.js cluster 4 process        (so với bun: process thay cho thread)
    py_gil        Python có GIL, mỗi request một thread (so với py_nogil: bật GIL)
    spring        Spring tắt virtual thread        (so với loom: kernel thread thay cho virtual thread)
Thêm:
    mq            hàng đợi tin nhắn M/M/c/K (ca kiểm chứng, không thuộc nhóm nào)

Tham số truyền thêm (vd threads=3, cores=None) GHI ĐÈ mặc định; tên tham số sai sẽ ném TypeError
(không có tham số nào bị bỏ qua âm thầm).
quantum (py_*, spring): chia thời gian của kernel thread; mặc định ở đây là None (FIFO), bật trong
experiments/configs/runtime_compare_v2.json. spawn_cost (py_*, mỗi request một thread): mặc định 0.
loom, node, asyncio, node_cluster, bun, mq không có quantum (không chia thời gian), truyền vào sẽ ném TypeError
(bun: ValueError).
"""
from __future__ import annotations

from models.runtimes.event_loop import EventLoopRuntime
from models.runtimes.kernel_thread import KernelThreadRuntime, SpringPlatformThreads
from models.runtimes.message_queue import MessageQueueRuntime
from models.runtimes.virtual_thread import SpringLoom

EVENT_LOOP, KERNEL_THREAD, VIRTUAL_THREAD = "event_loop", "kernel_thread", "virtual_thread"

# tên -> (lớp, tham số mặc định, nhóm)
RUNTIMES: dict[str, tuple[type, dict, str]] = {
    "asyncio": (EventLoopRuntime, dict(name="asyncio", workers=1, pool_size=8), EVENT_LOOP),
    "node": (EventLoopRuntime, dict(name="node", workers=1, pool_size=4), EVENT_LOOP),
    "node_cluster": (EventLoopRuntime, dict(name="node_cluster", workers=4, cores=4), EVENT_LOOP),
    "bun": (KernelThreadRuntime, dict(name="bun", mode="loop", threads=4, cores=4, pool_size=4),
            KERNEL_THREAD),
    "py_nogil": (KernelThreadRuntime, dict(name="py_nogil", mode="blocking", threads=None, cores=4, gil=False),
                 KERNEL_THREAD),
    "py_gil": (KernelThreadRuntime, dict(name="py_gil", mode="blocking", threads=None, cores=4, gil=True),
               KERNEL_THREAD),
    "spring": (SpringPlatformThreads, dict(name="spring"), KERNEL_THREAD),
    "loom": (SpringLoom, dict(name="loom"), VIRTUAL_THREAD),
    "mq": (MessageQueueRuntime, dict(name="mq"), "message_queue"),
}

COMPARED = ["asyncio", "node", "bun", "py_nogil", "loom"]
BASELINES = ["node_cluster", "py_gil", "spring"]


def group_of(runtime: str) -> str:
    return RUNTIMES[runtime][2]


def make_runtime(runtime: str, lp_id: int, streams, warmup: float, **params):
    if runtime not in RUNTIMES:
        raise ValueError(f"runtime '{runtime}' không có. Chọn: {list(RUNTIMES)}")
    cls, defaults, _ = RUNTIMES[runtime]
    return cls(lp_id, streams, warmup, **{**defaults, **params})
