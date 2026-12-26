# NVT Personal · Dashboard từ xa trên TX3

Dành cho TX3 đã cài nvt_cloud.py, có Tunnel riêng đang kết nối, VPC Service HTTP trỏ đến 127.0.0.1 cổng 18746 và Worker riêng với binding NVT. Bản này không dùng Cloudflare Access. Không cần hoàn tất checkout Zero Trust cho luồng đăng nhập này. Kết nối vẫn phụ thuộc vào Cloudflare, hạn mức tài khoản và tình trạng Workers VPC. Không bật dịch vụ trả phí. Giữ SSH/Tailscale và LAN để khôi phục.

## Cài qua SSH trên TX3

Chỉ áp dụng khi chưa chạy authorize và dịch vụ Cloudflare đang bật. Không dùng Worker đang phục vụ Smart Life hay eWeLink. Không tạo route công khai vào TX3.

```bash
cd ~/NVT-Home-Server
git pull --ff-only
sudo python3 -I nvt_remote.py check
sudo python3 -I nvt_remote.py install
sudo python3 -I nvt_remote.py status
```

Nhập YES khi được hỏi. Bộ cài sao lưu Admin và service trong /etc/nvt-cloud/personal32, khởi động lại nvt-cloud và nvt-admin. Quá trình cài kiểm tra socket quản lý, trạng thái Admin và phản hồi 403 khi thiếu khóa. Nếu thay đổi không thành công, bộ cài thử hoàn tác. Dừng nếu không thấy Personal mode: control OK, edge protection OK.

## Cấp quyền trong NVT Admin

1. Dùng mạng nhà hoặc Tailscale. Tải lại Admin, đăng nhập lại. Tìm danh sách tài khoản Dashboard. Nên chọn tài khoản cá nhân có quyền tối thiểu, tránh tài khoản màn hình chung iPad.
2. Chọn Truy cập từ xa → Thiết lập 2FA. Khóa đăng ký tồn tại 5 phút. Trong Google Authenticator chọn + → Nhập khóa thiết lập → Theo thời gian. Nhập khóa riêng của tài khoản trên thiết bị của người dùng. Không chia sẻ ảnh khóa.
3. Nhập mã 6 số trên trang Admin rồi bấm Xác minh và bật. Chờ mã mới trước khi đăng nhập. Đồng hồ TX3 và điện thoại cần chính xác. Nếu mất điện thoại, quản trị viên có thể khóa truy cập và đăng ký lại qua LAN/Tailscale.
4. Mặc định chỉ xem. Muốn điều khiển, chọn Chọn kênh điều khiển rồi tích từng kênh và Lưu quyền. TX3 áp dụng cả quyền Dashboard gốc và danh sách từ xa. Một kênh đã cấp có thể thực hiện mọi thao tác mà Dashboard cho phép trên kênh đó. Không cấp kênh cổng hoặc cửa cuốn khi chưa có cách quan sát an toàn. Không kiểm thử trên thiết bị thật bằng cách gửi lệnh mở cửa.
5. Cùng màn hình có Ngắt phiên, Khóa từ xa, Đổi khóa 2FA và lịch sử gần đây. Đổi khóa thành công sẽ thu hồi các phiên từ xa và đưa quyền về chỉ xem. Khóa từ xa xóa khóa 2FA của tài khoản. Nếu dịch vụ đang tắt, bật lại trong Tổng quan để quản lý tài khoản.

## Kết nối Worker

Trên cửa sổ SSH riêng, dùng lệnh dưới đây để hiện khóa kết nối. Tránh chia sẻ màn hình, ghi log terminal hay chụp ảnh khóa.

```bash
sudo python3 -I nvt_remote.py secret
```

Trong Worker riêng, vào Settings → Variables and Secrets → Add. Chọn kiểu Secret, tên NVT_EDGE_KEY. Dán khóa vừa lấy rồi Deploy. Khóa này khác token Tunnel và khóa Authenticator. Xóa nội dung clipboard sau khi dùng. Giữ binding VPC Service NVT trỏ đến nvt-dashboard. Giữ Preview tắt.

Mở [nvt_remote.js](nvt_remote.js) và dùng Copy raw file. Chọn Edit code của đúng Worker, thay toàn bộ mã mẫu rồi Deploy. Giữ nguyên Worker tích hợp thiết bị cũ. Kiểm tra hostname Worker Production khớp host in trên TX3. Chỉ gửi đăng nhập qua HTTPS đúng tên miền. Không dùng nvt_worker.js hoặc nvt_cloud.py authorize cho chế độ này.

## Thử bằng 4G

Mở tab riêng tư, tắt Wi-Fi và VPN. Vào URL Production. Cần thấy biểu mẫu NVT với tài khoản Dashboard, mật khẩu và mã 6 số. Thử mã sai trước, sau đó dùng mã mới đúng. Kiểm tra Solar, BMS nếu có, kiểm tra /admin và /camera.jpg bị từ chối. Từ Admin ngắt phiên vừa mở rồi tải lại trang trên điện thoại. Phải trở về đăng nhập. Kiểm tra iPad LAN vẫn hoạt động.

- 403 khi mở trang chủ thường liên quan tên miền hoặc NVT_EDGE_KEY. 503 có thể do thiếu secret hoặc binding. 502 có thể do Tunnel, cổng, VPC hoặc chứng chỉ Dashboard.
- 429 khi vượt ngưỡng thử đăng nhập. Chờ 60 giây. Mỗi mã đúng chỉ dùng một lần, kể cả khi sau đó nhập sai mật khẩu. Phiên từ xa tối đa 8 giờ, mất khi khởi động lại dịch vụ. Việc thu hồi chặn yêu cầu tiếp theo, không hủy lệnh đã gửi.
- Nhật ký cục bộ giữ tối đa 80 sự kiện chung và hiển thị tối đa 12 sự kiện gần đây của từng tài khoản. Dấu cảnh báo IP hoặc trình duyệt mới chỉ hiển thị trong Admin. Không có thông báo đẩy. Đổi mạng có thể làm xuất hiện cảnh báo. Không lưu mật khẩu Dashboard trong bộ xác thực từ xa.
- Bố cục từ xa dùng bố cục tài khoản đã lưu. Chỉnh sửa bố cục trên LAN. Không mở Admin, SSH hoặc camera qua Worker. Giữ các bản cập nhật bảo mật cho TX3. Bảo vệ tài khoản Cloudflare bằng MFA vì Worker xử lý yêu cầu đăng nhập.

## Tạm ngắt và hoàn tác

Dùng nút tắt Cloudflare trong Tổng quan để ngắt Tunnel. Nếu cần hoàn tác, tắt Production trên Cloudflare trước. Chạy lệnh sau qua SSH.

```bash
cd ~/NVT-Home-Server
sudo python3 -I nvt_remote.py rollback
```

Nhập YES để khôi phục bản Admin và service trước khi cài. Nếu Admin đã thay đổi, script dừng để tránh ghi đè bản mới. Sau khi hoàn tác, xóa Secret NVT_EDGE_KEY và khôi phục mã Worker cũ. Dữ liệu đăng ký 2FA, quyền và nhật ký vẫn được giữ trong thư mục riêng của dịch vụ trên TX3 và sẽ được dùng lại khi cài lại. Muốn xóa quyền trước khi gỡ, chọn Khóa từ xa cho từng tài khoản. Không chạy rollback của nvt_cloud.py khi NVT Personal còn cài.
