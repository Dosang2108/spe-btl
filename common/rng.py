"""Luồng số ngẫu nhiên tách riêng theo tên (Common Random Numbers - CRN).

Cùng seed + cùng tên luồng => cùng chuỗi số, bất kể cấu hình hay phiên bản Python.
Nhờ vậy hai cấu hình được so sánh (ví dụ blocking vs non-blocking) nhận cùng lịch đến
và cùng thời gian phục vụ, phương sai của hiệu số nhỏ hơn.
"""
from __future__ import annotations

import hashlib
import random


class Streams:
    def __init__(self, seed: int):
        self.seed = int(seed)
        self._streams: dict[str, random.Random] = {}

    def get(self, name: str) -> random.Random:
        s = self._streams.get(name)
        if s is None:
            digest = hashlib.sha256(f"{self.seed}:{name}".encode()).hexdigest()
            s = random.Random(int(digest[:16], 16))
            self._streams[name] = s
        return s

    def expo(self, name: str, rate: float) -> float:
        """Mẫu phân phối mũ với tốc độ `rate` (trung bình 1/rate)."""
        if rate <= 0:
            raise ValueError("rate phải > 0")
        return self.get(name).expovariate(rate)

    def uniform(self, name: str) -> float:
        return self.get(name).random()
