Các hình cần đặt vào thư mục này (thiếu hình nào thì PDF hiện khung đỏ báo chỗ trống):

logo.png                       logo trường cho trang bìa
kien_truc_tong_the.png         kiến trúc phân tầng: bkitevsim và các module của nhóm
so_do_lop.png                  sơ đồ lớp (NBEventLoop, NBProcess, Station, các runtime)
mang_hang_doi_runtime.png      mạng hàng đợi của event loop, multi kernel thread, multi virtual thread
luong_request.png              sơ đồ tuần tự xử lý một request
ketqua_latency_theo_lambda.png độ trễ theo tải, vẽ từ results/raw/ sau khi chạy runtime_compare_v2
ketqua_goodput_theo_lambda.png goodput theo tải (python manage.py report sinh ra)
spring_threads.png             ảnh hưởng số thread Tomcat (python manage.py report sinh ra)

Ba hình kết quả có thể sinh tự động: python manage.py report --figdir report/phase2/figures
