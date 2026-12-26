# BMS trên NVT Dashboard

Cần NVT UI3, BMS Monitor trên TX3 và hai thư mục Git đã clone. Dùng SSH ở nhà hoặc qua Tailscale. Cập nhật BMS trước để cổng nội bộ 8765 hỗ trợ cell và lịch sử. Lệnh deploy có thể ngắt theo dõi trong lúc dịch vụ khởi động lại.

```bash
cd ~/NVT-BMS-Monitor &&
git pull --ff-only &&
sudo python3 -I deploy_tx3.py &&
cd ~/NVT-Home-Server &&
git pull --ff-only &&
sudo python3 -I install_bms_widget.py &&
sudo python3 -I install_bms_panel.py check &&
sudo python3 -I install_bms_panel.py install
```

Gõ YES ở bước xác nhận cuối. Chờ NVT BMS Dashboard OK. Tải lại Dashboard. Nếu khâu nào lỗi, dừng và kiểm tra thông báo trước khi làm tiếp. Không chạy lại bộ cài Panel khi đã cài thành công.

## Xem BMS

Mở Menu → Giám sát BMS, bấm phần tổng của widget Pin lưu trữ hoặc mở [trang giám sát từ xa](https://nvthome.tvnguyen2k7.workers.dev/?bms=1) trong phiên đã đăng nhập. Nút pack nhỏ trong widget vẫn mở tóm tắt nhanh. Trang chi tiết dùng phiên hiện tại và hai đường dẫn GET đã có trong Worker NVT Personal. Không cần mở cổng 8765 qua Internet hoặc đổi Worker.

Dashboard admin luôn có quyền. Tài khoản nvthiem mặc định có quyền xem chi tiết tất cả pack, tài khoản thường khác mặc định tắt. Trong Admin → danh sách tài khoản Dashboard, nhấn nút Chi tiết BMS để thay đổi. Tải lại trang sau khi cấp quyền. Quyền này áp dụng cho trang chi tiết và lịch sử. Widget tóm tắt cũ vẫn giữ nguyên. Khi truy cập qua Cloudflare, cần bật truy cập từ xa và 2FA riêng cho tài khoản.

## Quản trị

Để quản trị ngoài nhà, bật Tailscale trên thiết bị quản trị, mở NVT Admin cổng 9443 theo URL của tailscale serve status, đăng nhập rồi bấm Về Dashboard → Tiếp tục Dashboard admin. Bản Admin Home cũ chuyển thẳng vào Dashboard admin. Phiên @admin có thời hạn 30 phút. Không dùng tài khoản quản trị trên màn hình chung.

Trong Giám sát BMS, chọn Cài đặt ESP32 / JK rồi đăng nhập bằng mật khẩu BMS Monitor hiện có. Kênh này dùng phiên admin riêng và yêu cầu xác thực BMS. Đường dẫn cấu hình không công bố qua Worker. Chức năng quản lý ESP phụ thuộc firmware và trạng thái BLE. Trang BMS cũ tại 8765 vẫn giữ xác thực riêng trong mạng nhà.

- Tab Cell pin cho phép admin lưu ngưỡng cảnh báo trên TX3 theo từng pack. Các cảnh báo chỉ hiện khi trang giám sát đang mở.
- Cài đặt → Thông số JK BMS → chọn pack → Đọc thông số cần ESP có chức năng đọc cài đặt (FW 0.5.6). Nút Xuất JSON đối chiếu JK xuất các trường số đã giải mã, model, phần cứng, firmware và thời gian. Bản xuất không có mật khẩu, mã ghép, số sê-ri hoặc địa chỉ mạng. Đây là dữ liệu để đối chiếu, không phải bản sao có thể nạp ngược.
- Không có lệnh ghi ngưỡng bảo vệ JK. Cần xác minh giao thức ghi và đọc lại trên đúng phiên bản phần cứng, firmware, đối chiếu thông số và đơn vị với app chính hãng trước khi bổ sung.
- Nếu cần gỡ riêng phần tích hợp, chạy sudo python3 -I install_bms_panel.py rollback trong thư mục NVT-Home-Server. Bộ cài giữ bản sao Admin và Dashboard, dừng nếu có thay đổi sau cài. Hoàn tác panel không gỡ widget, dịch vụ BMS, dữ liệu lịch sử hoặc cấu hình trước đó.
