# TV4 – Metric, phân tích, đối chiếu và báo cáo

**Mục đề phụ trách:** 6–7 (nộp bài, chấm điểm); bước 3 (metric), 9 (phân tích), 10 (trình bày); kiểm soát AI.
**Review chéo:** TV3.

## Đã có sẵn trong folder

| File | Nội dung |
|---|---|
| `metrics.md` | Định nghĩa các metric đang được code tính, kèm công thức và nơi tính |
| `summarize.py` | Bảng trung bình ± KTC 95% theo tổ hợp factor, xuất markdown |

Lệnh mẫu:

```
python manage.py summarize "results/raw/channel_mode_x_load__*.csv" --by mode,lam --metrics X,latency_mean,P_drop --out analysis/out/channel.md
```

## Việc cần làm

- [ ] **Bước 3:** hoàn thiện `metrics.md` theo khung thời gian – tốc độ – tài nguyên của slide PE3. Mỗi metric có công thức, đơn vị, lý do chọn, và cách lấy từ log. Đây là phần bắt buộc của Phase 1.
- [ ] **Đối chiếu bên ngoài:** đọc các so sánh Node.js / Bun / Spring Loom, kể cả repo nhóm đã tìm (folder `java-virtual-thread-nodejs-bun-comparision`). Ghi lại họ đo thế nào và đo đã chuẩn chưa, theo 10 bước và các lỗi thường gặp trong slide PE2.
    - Lưu ý: repo đó chỉ là tài liệu tham khảo nhóm tự đề xuất, **không phải yêu cầu BTL**.
- [ ] **Bước 8:** chốt ma trận thí nghiệm (2^k r hoặc quét tham số), số lần lặp và bộ seed. Viết vào `experiments/configs/` trước khi TV3 chạy thí nghiệm chính.
- [ ] **Bước 9:**
    - [ ] KTC 95%;
    - [ ] so sánh cặp nhờ CRN;
    - [ ] phân bổ biến thiên theo factor (2^k r);
    - [ ] kiểm tra kết quả với các giới hạn giải tích, ví dụ thông lượng không vượt quá năng lực của tài nguyên nghẽn.
- [ ] **Bước 10:** biểu đồ. Mọi hình được sinh lại từ `results/raw/` bằng script trong folder này, không vẽ tay.
- [ ] Ghép báo cáo LaTeX trong `report/`, viết user manual, đóng gói đúng tên file.
- [ ] **Kiểm soát AI:** trước mỗi lần nộp, chọn ngẫu nhiên 10 con số trong báo cáo và truy ngược về file CSV và dòng tương ứng.

## Định nghĩa hoàn thành

Mỗi bảng và hình trong báo cáo ghi rõ file CSV nguồn và lệnh sinh ra nó.
