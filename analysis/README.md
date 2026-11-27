# analysis – Metric, tổng hợp và báo cáo

## Nội dung

| File | Nội dung |
|---|---|
| `metrics.md` | Định nghĩa các metric đang được code tính, kèm công thức và nơi tính |
| `summarize.py` | Bảng trung bình ± KTC 95% theo tổ hợp factor, xuất markdown |
| `warmup.py` | Chọn warm-up l (Welch) từ `*__series.csv`, vẽ `warmup_ts.png` (`python manage.py warmup <series.csv>`) |
| `anova.py` | ANOVA hai factor có lặp cho TN1: SS, % biến thiên, F, p (`python manage.py anova <tn1.csv> --y ts_mean ts_p99 X u_core`) |
| `tn2.py` | TN2: bảng trung bình ± KTC 95%, tiêu chí dừng 5%, capacity (nominal, knee, usable, efficiency), hồi quy x theo λ, 6 hình (`python manage.py tn2 <tn2.csv>`) |
| `report.py` | Sinh mọi bảng và hình cho báo cáo từ `results/raw/` (`python manage.py report [--figdir report/phase2/figures]`), ghi ra `analysis/out/` |

Lệnh mẫu:

```
python manage.py summarize "results/raw/channel_mode_x_load__*.csv" --by mode,lam --metrics X,latency_mean,P_drop --out analysis/out/channel.md
```
