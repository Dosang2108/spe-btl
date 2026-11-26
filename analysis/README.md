# analysis – Metric, tổng hợp và báo cáo

## Nội dung

| File | Nội dung |
|---|---|
| `metrics.md` | Định nghĩa các metric đang được code tính, kèm công thức và nơi tính |
| `summarize.py` | Bảng trung bình ± KTC 95% theo tổ hợp factor, xuất markdown |
| `report.py` | Sinh mọi bảng và hình cho báo cáo từ `results/raw/` (`python manage.py report [--figdir report/phase2/figures]`), ghi ra `analysis/out/` |

Lệnh mẫu:

```
python manage.py summarize "results/raw/channel_mode_x_load__*.csv" --by mode,lam --metrics X,latency_mean,P_drop --out analysis/out/channel.md
```
