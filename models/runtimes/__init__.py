"""Mô hình hàng đợi của 3 cách hiện thực bất đồng bộ (TV2: thread based, TV3: function based, TV1: data based).

    thread_based.py    Spring tắt virtual thread (Tomcat + Hikari), Spring + Loom (carrier, pinning)
    function_based.py  Node.js 1 process, Node.js cluster, Bun (event loop + libuv thread pool)
    data_based.py      hàng đợi tin nhắn có sức chứa K và c consumer (M/M/c/K)
    registry.py        bảng tên runtime -> lớp + tham số mặc định, dùng bởi scenarios/loadgen.py

Mọi mô hình là một LP non-blocking (sim.nbloop.NBProcess) chạy trên NBEventLoop; các trạm là SimResource
(FIFO, c server) và trạm trễ (sleep, M/M/inf). Đơn vị thời gian: mili giây.
"""
