"""Bộ thu thống kê dùng chung.

- TimeWeighted: trung bình theo thời gian (độ dài hàng đợi, số server bận...).
- Tally: thống kê theo mẫu (độ trễ từng job): mean, phân vị.
- mean_ci: trung bình và nửa độ rộng khoảng tin cậy 95% (phân phối t) qua các lần lặp.
"""
from __future__ import annotations

import math


class TimeWeighted:
    """Tích phân giá trị theo thời gian. Gọi update(t, giá_trị_mới) mỗi khi giá trị đổi."""

    def __init__(self, t0: float = 0.0, value: float = 0.0):
        self.t_start = t0
        self.t_last = t0
        self.value = value
        self.area = 0.0

    def update(self, t: float, new_value: float) -> None:
        if t < self.t_last - 1e-12:
            raise ValueError(f"TimeWeighted: thời gian lùi ({t} < {self.t_last})")
        self.area += self.value * (t - self.t_last)
        self.t_last = t
        self.value = new_value

    def reset(self, t: float) -> None:
        """Xoá phần đã tích luỹ (dùng khi hết giai đoạn warm-up), giữ giá trị hiện tại."""
        self.update(t, self.value)
        self.area = 0.0
        self.t_start = t

    def mean(self, t_end: float) -> float:
        area = self.area + self.value * (t_end - self.t_last)
        span = t_end - self.t_start
        return area / span if span > 0 else 0.0


class Tally:
    def __init__(self):
        self.values: list[float] = []

    def add(self, x: float) -> None:
        self.values.append(x)

    @property
    def n(self) -> int:
        return len(self.values)

    def mean(self) -> float:
        return sum(self.values) / len(self.values) if self.values else float("nan")

    def std(self) -> float:
        """Độ lệch chuẩn mẫu (n - 1); NaN nếu ít hơn 2 mẫu."""
        n = len(self.values)
        if n < 2:
            return float("nan")
        m = sum(self.values) / n
        return math.sqrt(sum((x - m) ** 2 for x in self.values) / (n - 1))

    def quantile(self, q: float) -> float:
        """Phân vị theo nearest-rank: phần tử thứ ceil(q*n) của dãy đã sắp xếp."""
        if not self.values:
            return float("nan")
        xs = sorted(self.values)
        k = max(1, math.ceil(q * len(xs)))
        return xs[k - 1]


# Giá trị t_{0.975, df} cho df = 1..30; df > 30 dùng 1.96
_T975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
         2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
         2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]


def t975(df: int) -> float:
    if df < 1:
        return float("nan")
    return _T975[df - 1] if df <= 30 else 1.96


def mean_ci(xs: list[float]) -> tuple[float, float]:
    """Trả (trung bình, nửa độ rộng KTC 95%) của các giá trị độc lập (mỗi lần lặp một giá trị)."""
    xs = [x for x in xs if x == x]  # bỏ NaN
    n = len(xs)
    if n == 0:
        return float("nan"), float("nan")
    m = sum(xs) / n
    if n == 1:
        return m, float("nan")
    var = sum((x - m) ** 2 for x in xs) / (n - 1)
    return m, t975(n - 1) * math.sqrt(var / n)
