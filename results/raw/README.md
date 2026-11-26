# results/raw – Kết quả thô

- File ở đây chỉ được tạo bởi `manage.py matrix` hoặc `manage.py gil`. **Không sửa tay.** `manage.py report` chỉ dùng lần chạy mới nhất có `git_dirty = false` của mỗi thí nghiệm.
- Tên file có dạng `<tên thí nghiệm>__<thời gian>__py<phiên bản>-<gil|nogil>.csv`.
- Mỗi dòng là một lần chạy: factor, seed, metric, thời gian chạy thật, phiên bản Python, trạng thái GIL.
- Mỗi file CSV có file `<cùng tên>.meta.json` đi kèm: commit (`git_commit`), có thay đổi chưa commit lúc chạy không (`git_dirty`), toàn bộ cấu hình (kể cả tham số cố định), phiên bản Python, GIL, kiến trúc và số CPU. Không ghi tên máy hay tên người.
