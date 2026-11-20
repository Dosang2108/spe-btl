"""Công thức giải tích cho 6 mô hình hàng đợi của đề (mục 2.1), dùng để VALIDATION.

Một hàm duy nhất mmck(lam, mu, c, K) bao cả 6 mô hình:
    M/M/1      : c=1,    K=None
    M/M/1/K    : c=1,    K=K
    M/M/inf    : c=None, K=None
    M/M/n/n    : c=n,    K=n      (Erlang B, không có chỗ chờ)
    M/M/c      : c=c,    K=None   (Erlang C)
    M/M/c/K    : c=c,    K=K      (K = sức chứa hệ thống, tính cả job đang phục vụ)

Kết quả (đơn vị thời gian theo 1/mu):
    L, Lq    số job trung bình trong hệ thống / trong hàng chờ (trung bình theo thời gian)
    W, Wq    thời gian trung bình trong hệ thống / trong hàng chờ (job được nhận)
    busy     số server bận trung bình; U = busy / c
    P_block  xác suất job đến bị từ chối (hệ thống đầy)
    P_wait   xác suất job đến phải chờ (mọi server bận nhưng còn chỗ)
    X        thông lượng = lam * (1 - P_block)
"""
from __future__ import annotations

import math

MODELS = {
    "mm1": dict(c=1, K=None),
    "mm1k": dict(c=1, K="K"),
    "mminf": dict(c=None, K=None),
    "mmnn": dict(c="c", K="c"),
    "mmc": dict(c="c", K=None),
    "mmck": dict(c="c", K="K"),
}


def model_params(model: str, c: int | None = None, K: int | None = None) -> tuple[int | None, int | None]:
    """Chuyển tên mô hình + tham số người dùng thành (c, K) cho mmck()."""
    if model not in MODELS:
        raise ValueError(f"mô hình không hợp lệ: {model}. Chọn một trong {list(MODELS)}")
    spec = MODELS[model]

    def resolve(v):
        if v == "c":
            if c is None:
                raise ValueError(f"{model} cần tham số c")
            return int(c)
        if v == "K":
            if K is None:
                raise ValueError(f"{model} cần tham số K")
            return int(K)
        return v

    return resolve(spec["c"]), resolve(spec["K"])


def mmck(lam: float, mu: float, c: int | None = 1, K: int | None = None) -> dict:
    if lam <= 0 or mu <= 0:
        raise ValueError("lam và mu phải > 0")
    a = lam / mu  # tải đề nghị (Erlang)

    if c is None:  # M/M/inf
        return dict(L=a, Lq=0.0, W=1 / mu, Wq=0.0, busy=a, U=float("nan"),
                    P_block=0.0, P_wait=0.0, X=lam)

    if K is None:  # M/M/c, Erlang C
        rho = a / c
        if rho >= 1:
            raise ValueError(f"không ổn định: lam/(c*mu) = {rho:.3f} >= 1")
        s, term = 0.0, 1.0
        for n in range(c):
            if n > 0:
                term *= a / n
            s += term
        term_c = term * a / c if c > 0 else 1.0  # a^c / c!
        tail = term_c / (1 - rho)
        p0 = 1 / (s + tail)
        C = tail * p0
        Lq = C * rho / (1 - rho)
        Wq = Lq / lam
        W = Wq + 1 / mu
        return dict(L=lam * W, Lq=Lq, W=W, Wq=Wq, busy=a, U=rho, P_block=0.0, P_wait=C, X=lam)

    if K < c:
        raise ValueError("K phải >= c")
    w = [1.0]
    for n in range(1, K + 1):  # hệ số không chuẩn hoá, tính lặp để tránh tràn số
        w.append(w[-1] * a / min(n, c))
    Z = sum(w)
    p = [x / Z for x in w]
    L = sum(n * p[n] for n in range(K + 1))
    Lq = sum((n - c) * p[n] for n in range(c, K + 1))
    busy = sum(min(n, c) * p[n] for n in range(K + 1))
    pK = p[K]
    lam_eff = lam * (1 - pK)
    return dict(L=L, Lq=Lq, W=L / lam_eff, Wq=Lq / lam_eff, busy=busy, U=busy / c,
                P_block=pK, P_wait=sum(p[n] for n in range(c, K)), X=lam_eff)


def mg1_sojourn(lam: float, es: float, es2: float) -> float:
    """Thời gian trong hệ thống của M/G/1 (công thức Pollaczek-Khinchine)."""
    rho = lam * es
    if rho >= 1:
        raise ValueError(f"không ổn định: rho = {rho:.3f} >= 1")
    return es + lam * es2 / (2 * (1 - rho))
