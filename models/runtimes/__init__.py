"""Mô hình DES của các hệ thống bất đồng bộ, chia theo ba cách tiếp cận của thầy.

    event_loop.py      event loop: Python asyncio, Node.js 1 process, Node.js cluster
    kernel_thread.py   multi kernel thread: Bun (nhiều Worker), Python bỏ GIL / có GIL,
                       Spring tắt virtual thread (mốc so sánh cho Loom)
    virtual_thread.py  multi virtual thread: Spring + Loom (carrier, pinning)
    message_queue.py   hàng đợi tin nhắn M/M/c/K (ca kiểm chứng buffer, không thuộc ba nhóm trên)
    registry.py        bảng tên runtime -> lớp + tham số mặc định + nhóm, dùng bởi scenarios/loadgen.py

Mọi mô hình là một LP non-blocking (sim.nbloop.NBProcess) chạy trên NBEventLoop; các trạm là SimResource
(FIFO, c server) và trạm trễ (sleep, M/M/inf). Đơn vị thời gian: mili giây.
Đây là MÔ HÌNH của hệ thống thật, không phải hệ thống thật; số đo hệ thống thật nằm ở bench/.
"""
