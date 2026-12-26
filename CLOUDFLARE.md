# NVT Cloud trên TX3

Dùng Worker riêng. [Mở mã Worker để sao chép](nvt_worker.js).

```text
NVT Cloud · TX3 / Armbian ARM64

1. Cập nhật bằng git pull --ff-only trong ~/NVT-Home-Server.
   sudo python3 -I nvt_cloud.py check
   Cần UI3, NVT Ops, HTTPS 8446, curl và systemd. BMS cần widget đã cài.
2. Cloudflare Dashboard > Networking > Tunnels. Tạo Cloudflare Tunnel riêng
   nvt-tx3, loại cloudflared quản lý từ xa. Không thêm Public Hostname, IP route
   hoặc Published Application. Chỉ lấy token cuối lệnh cài connector.
   sudo python3 -I nvt_cloud.py install
   Nhập tên Worker mới trong tài khoản, ví dụ nvt-home.tvnguyen2k7.workers.dev,
   dán token vào lời nhắc ẩn, gõ YES. Không gửi token lên GitHub hoặc chat.
   Tự cài cloudflared từ kho APT chính thức. Không chạy thêm service install.
3. Chờ Tunnel Healthy. Cloudflare > Workers VPC > Services > Create:
   tên nvt-dashboard, HTTP, IPv4 127.0.0.1, HTTP port 18746, tunnel nvt-tx3.
   Không dùng 8080, 8445, 8446 hay IP của thiết bị khác.
4. Workers & Pages > Create Worker > Hello World. Đặt đúng tên nvt-home
   (hoặc tên riêng đã chọn). Dùng Worker mới, không thay Worker Smart Home cũ.
   Worker > Settings > Domains & Routes > workers.dev > Enable Cloudflare Access.
   Zero Trust > Access > Applications > ứng dụng Worker: thay chính sách mặc định
   bằng Allow chỉ email cá nhân, đăng nhập One-time PIN. Không dùng Everyone
   hay Bypass. Kiểm tra không có chính sách khác cho phép rộng hơn.
   Worker > Bindings > Add binding > VPC Service, tên biến NVT, chọn nvt-dashboard.
   Edit code: thay toàn bộ mã bằng kết quả lệnh sau và Deploy:
   python3 -I nvt_cloud.py worker
   Nếu thiếu mục binding, xem lệnh export bên dưới.
5. Sao chép Application Audience (AUD) của ứng dụng Access và tên team từ
   <team>.cloudflareaccess.com. Trên TX3:
   sudo python3 -I nvt_cloud.py authorize
   sudo python3 -I nvt_cloud.py status
   Kiểm tra cả hai lớp đăng nhập từ 4G. Không nhập mật khẩu NVT nếu chưa có
   màn hình Cloudflare Access trong cửa sổ riêng tư mới. Dùng tài khoản Dashboard
   riêng với quyền tối thiểu. Không dùng khi điều khiển cổng mà không thấy cổng.
6. Admin > Tổng quan > Kết nối TX3 > Truy cập từ xa: tắt/bật Tunnel.
   Trạng thái Healthy chỉ phản ánh connector. Số yêu cầu qua TX3 theo UTC là
   ước tính, không tính yêu cầu bị chặn ở edge hoặc các Worker khác. Xem tổng
   thực trên trang Workers & Pages. Đóng tab khi không dùng, giữ iPad chạy LAN.
   Không bật Workers Paid hoặc dịch vụ tính phí. Kiểm tra lại khi VPC hết beta.
   Nếu 403: kiểm tra email, team, AUD, tên Worker, đồng hồ TX3 và Access policy.
   Nếu 502/503: kiểm tra Tunnel, binding NVT, chứng chỉ Dashboard và dịch vụ.
   Khi đổi chứng chỉ hoặc IP LAN, chạy lại lệnh refresh.
   sudo python3 -I nvt_cloud.py refresh
   sudo python3 -I nvt_cloud.py rollback
   Hoàn tác giữ gói APT, dữ liệu đếm và bản sao Admin. Xóa tài nguyên Cloudflare
   riêng sau khi gỡ. Không xóa Worker đang phục vụ các thiết bị cũ.

Tùy chọn khi Dashboard Cloudflare thiếu giao diện gắn VPC:
  Trên máy có Python 3, Node.js và Wrangler 4 hỗ trợ VPC, chạy trong bản clone:
  python nvt_cloud.py export
  cd nvt-worker
  npx wrangler@4 login
  npx wrangler@4 deploy
  Chỉ deploy tên Worker mới đã tạo. Kiểm tra lại Access sau deploy.

```
