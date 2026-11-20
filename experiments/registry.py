"""Danh sách kịch bản chạy được từ file cấu hình. Mỗi hàm nhận tham số dạng keyword + seed, trả dict metric."""
from __future__ import annotations


def _queue(**kw):
    from models.queues.analytic import model_params
    from models.queues.run_queue import simulate
    model = kw.pop("model")
    c, K = model_params(model, kw.pop("c", None), kw.pop("K", None))
    return simulate(kw["lam"], kw["mu"], c, K, kw["horizon"], kw["warmup"], kw["seed"])


def _channel(**kw):
    from scenarios.channel import run
    return run(**kw)


def _fanout(**kw):
    from scenarios.fanout import run
    return run(**kw)


def _runtime(**kw):
    from scenarios.loadgen import run
    return run(**kw)


SCENARIOS = {"queue": _queue, "channel": _channel, "fanout": _fanout, "runtime": _runtime}


def run_scenario(name: str, **params) -> dict:
    if name not in SCENARIOS:
        raise ValueError(f"kịch bản '{name}' không có. Chọn: {list(SCENARIOS)}")
    return SCENARIOS[name](**params)
