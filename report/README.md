# report – Báo cáo (TV4 ghép, mỗi người viết phần của mình)

Đặt mã nguồn LaTeX ở đây, dùng template của nhóm. Hình và bảng lấy từ `analysis/out/` do script sinh ra.

## Phase 1: `Spe-Ass-Spec-<GroupName>.pdf` (kèm mã nguồn)

Đề yêu cầu: project specification, performance metrics, system factors and study parameters.

| Mục | Bước | Người viết | Nguồn trong repo |
|---|---|---|---|
| Mục tiêu, ranh giới hệ thống | 1 | TV2 | – |
| Dịch vụ và kết quả | 2 | TV2 | – |
| Metric | 3 | TV4 | `analysis/metrics.md` |
| Tham số hệ thống và workload | 4 | TV2 | bảng ánh xạ tham số |
| Factor và mức | 5 | TV2 + TV4 | `experiments/configs/` |
| Kỹ thuật đánh giá | 6 | TV1 | `sim/README.md` |
| Workload | 7 | TV3 | `scenarios/README.md` |

## Bài nộp phần develop: PDF báo cáo + mã nguồn `.zip`

Như các BTL khác, bài nộp gồm **một file PDF báo cáo kết quả thực thi và đánh giá đo đạc** và **mã nguồn dạng `.zip`** (tên theo mục 6.2 của đề: `Spe-Ass-final-<GroupName>.zip`, kèm bài Phase 1). Mã nguồn `.zip` không chứa code bkitevsim của thầy. Nội dung PDF bao đủ các thành phần mục 6.2:

| Thành phần đề yêu cầu | Người phụ trách | Nguồn |
|---|---|---|
| Bài Phase 1 | TV4 | – |
| Sơ đồ kiến trúc và sơ đồ lớp | TV1 | `sim/`, `models/`, `scenarios/` |
| Mô tả workload | TV3 | `scenarios/README.md` |
| Mô tả thí nghiệm | TV4 + TV3 | `experiments/configs/` |
| Validation và đánh giá | TV2 + TV4 | `tests/`, `results/raw/`, `analysis/out/` |
| User manual | TV4 | `README.md` gốc + `manage.py` |

## Phase 3: chấm chéo

Chuẩn bị sẵn để nhóm khác kiểm tra:
- **Verification:** `python manage.py verify` cùng `sim/BUGS.md`.
- **Validation:** bảng so giải tích và mô phỏng.
- **Kiểm chứng số liệu:** mỗi con số trong báo cáo có file CSV nguồn.
