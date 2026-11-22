"""Tìm và nạp bộ mô phỏng bkitevsim của thầy mà KHÔNG sửa code gốc.

Thứ tự tìm:
  1. Biến môi trường BKITEVSIM_PATH (trỏ tới thư mục chứa folder `bkitevsim/`).
  2. Các thư mục anh em của spe-btl: hk261_spe_BKsyspeEvsim*/hk261_spe_BKsyspeEvsim (lồng hai cấp)
     hoặc hk261_spe_BKsyspeEvsim* (một cấp), miễn là bên trong có bkitevsim/core.
  3. spe-btl/vendor/hk261_spe_BKsyspeEvsim (nếu nhóm muốn chép kèm).
"""
from __future__ import annotations

import glob
import logging
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PATH: str | None = None


def find_bkitevsim() -> str:
    candidates = []
    env = os.environ.get("BKITEVSIM_PATH")
    if env:
        candidates.append(env)
    parent = os.path.dirname(ROOT)
    # bản giải nén có thể lồng hai cấp (".../hk261_spe_BKsyspeEvsim (1)/hk261_spe_BKsyspeEvsim/bkitevsim")
    # hoặc một cấp (".../hk261_spe_BKsyspeEvsim/bkitevsim"); thử cả hai
    candidates += sorted(glob.glob(os.path.join(glob.escape(parent), "hk261_spe_BKsyspeEvsim*", "hk261_spe_BKsyspeEvsim")))
    candidates += sorted(glob.glob(os.path.join(glob.escape(parent), "hk261_spe_BKsyspeEvsim*")))
    candidates.append(os.path.join(ROOT, "vendor", "hk261_spe_BKsyspeEvsim"))
    for c in candidates:
        if c and os.path.isdir(os.path.join(c, "bkitevsim", "core")):
            return os.path.abspath(c)
    raise RuntimeError(
        "Không tìm thấy bkitevsim. Đặt biến môi trường BKITEVSIM_PATH trỏ tới thư mục "
        "chứa folder 'bkitevsim' (ví dụ ...\\hk261_spe_BKsyspeEvsim (1)\\hk261_spe_BKsyspeEvsim)."
    )


def load(quiet: bool = True) -> str:
    """Thêm bkitevsim vào sys.path và import theo đúng thứ tự.

    Lưu ý: phải import `bkitevsim.core` TRƯỚC `bkitevsim.queues`, nếu không sẽ lỗi vòng import
    (xem sim/BUGS.md, lỗi B6).
    """
    global _PATH
    if _PATH is None:
        _PATH = find_bkitevsim()
        if _PATH not in sys.path:
            # thêm vào CUỐI: thư mục của thầy cũng có package `scenarios`, `apps`;
            # để ở đầu sẽ che mất package cùng tên của nhóm
            sys.path.append(_PATH)
        import bkitevsim.core  # noqa: F401  (thứ tự import bắt buộc)
        import bkitevsim.queues  # noqa: F401
        import bkitevsim.dispatchers  # noqa: F401
    if quiet:
        for name in ("bkitevsim", "LP0", "LP1", "LP2", "LP3"):
            logging.getLogger(name).setLevel(logging.WARNING)
    return _PATH


def safe_bucket_width(horizon: float, num_buckets: int = 1024, margin: float = 4.0) -> float:
    """Độ rộng bucket an toàn cho LadderQueue.

    LadderQueue tính chỉ số bucket = int(t / bucket_width) % num_buckets, nên event có
    t >= num_buckets * bucket_width bị "quay vòng" và lấy ra SAI THỨ TỰ (lỗi B1 trong sim/BUGS.md).
    Chọn bucket_width sao cho vòng quay chỉ xảy ra sau margin * horizon.
    """
    if horizon <= 0:
        raise ValueError("horizon phải > 0")
    return horizon * margin / num_buckets
