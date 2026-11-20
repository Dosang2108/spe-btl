# sim/patches

Nơi đặt bản vá cho bkitevsim **nếu** nhóm buộc phải sửa hành vi bên trong mà không làm được bằng kế thừa.

Quy tắc:
- Không chép đè file của thầy. Mỗi bản vá là một file `.py` tự áp dụng khi import (monkey-patch), kèm docstring ghi rõ: lỗi nào trong `sim/BUGS.md`, vì sao không kế thừa được, và test nào chứng minh.
- Hiện tại **chưa cần bản vá nào**: các lỗi B1–B10 đều được xử lý bằng `common/bk.py` và `sim/nbloop.py`.
