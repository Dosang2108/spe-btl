# analysis – Metric, tổng hợp và báo cáo

## Nội dung

| File | Nội dung |
|---|---|
| `metrics.md` | Định nghĩa các metric đang được code tính, kèm công thức và nơi tính |
| `summarize.py` | Bảng trung bình ± KTC 95% theo tổ hợp factor, xuất markdown |
| `warmup.py` | Chọn warm-up l (Welch) từ `*__series.csv`, vẽ `warmup_ts.png` (`python manage.py warmup <series.csv>`) |
| `anova.py` | ANOVA hai factor có lặp cho TN1: SS, % biến thiên, F, p (`python manage.py anova <tn1.csv> --y ts_mean ts_p99 X u_core`) |
| `tn2.py` | TN2 (và TN1 với `--tn1`): bảng t_s (trung bình, độ lệch chuẩn, p99) ± KTC 95%, tiêu chí dừng 5%, capacity (nominal, knee, usable theo p99 ≤ t_out, efficiency), hồi quy t_s theo λ ở vùng chưa quá tải, hồi quy x (validation), seed independence, continuity test, hiệu theo cặp cùng seed, thời gian chạy; ghi `analysis/out/tn2_tables.md` (`python manage.py tn2 <tn2.csv> [--tn1 <tn1.csv>]`) |
| `report.py` | Sinh mọi bảng và hình cho báo cáo từ `results/raw/` (`python manage.py report [--figdir report/phase2/figures]`), ghi ra `analysis/out/` |

Lệnh mẫu:

```
python manage.py summarize "results/raw/channel_mode_x_load__*.csv" --by mode,lam --metrics X,latency_mean,P_drop --out analysis/out/channel.md
```

Lệnh đầy đủ cho TN2 (gộp phần chạy thêm của ô KT) và TN1:

```
python manage.py tn2 results/raw/tn2__20261127-142223__py3.13.3-gil.csv results/raw/tn2_extra_kt07__20261127-142902__py3.13.3-gil.csv --tn1 results/raw/tn1__20261127-135601__py3.13.3-gil.csv
```

- `tn2_extra_kt07` chạy thêm 120 lần lặp (seed 11–130) cho ô KT λ = 0.7; luôn đưa cùng CSV tn2.
- `anova.py` cần scipy để in F_0.95 và p chính xác; không có scipy thì F_0.95 để trống và p là xấp xỉ Wilson-Hilferty.
