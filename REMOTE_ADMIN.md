# NVT Remote Admin (thử nghiệm, cài riêng)

Dành cho TX3 đã chạy nvt-admin và NVT Cloud (kể cả chế độ Dashboard Personal).
Không thay mã Admin/Dashboard hiện tại, không cài thêm cloudflared, không mở cổng
router hoặc Public Hostname. Worker và VPC Service Admin riêng dùng Tunnel đang chạy.

```text
nvt-home Worker -> VPC nvt-dashboard -> 127.0.0.1:18746 (giữ nguyên)
nvt-admin Worker -> VPC nvt-admin -> 127.0.0.1:18748 -> HTTPS IP TX3:8445/admin
                          (cùng Tunnel nvt-tx3)
```

## 1. Cloudflare (chưa deploy tự động)

- Tạo Worker **nvt-admin** (tên ví dụ), khác nvt-home. Bật Cloudflare Access
  cho URL workers.dev của Worker mới, tắt preview URL hoặc bảo vệ bằng Access.
- Tạo/chỉnh ứng dụng Access riêng cho Admin với Allow chỉ email của chủ máy,
  không Everyone, không Bypass; dùng One-time PIN hoặc IdP có MFA. Lấy
  hostname Worker, tên Zero Trust team, Application Audience (AUD) riêng và email.
  Không dùng Audience của Dashboard.
- Networking / Workers VPC / Services: tạo HTTP service **nvt-admin**,
  chọn Tunnel TX3 đang dùng, IPv4 `127.0.0.1`, HTTP port **18748**.
  Không cấu hình cổng 8445 trực tiếp, không thêm public hostname.
- Worker Settings / Bindings: thêm VPC Service binding **ADMIN_VPC** chọn
  service nvt-admin vừa tạo. Chưa deploy mã cho tới khi có secret bước 2.

## 2. TX3 (SSH trong LAN, lần đầu)

Từ thư mục clone dự án, lấy nhánh có bản này. Không chạy installer Admin cũ,
không reset hoặc restart Tunnel. Cần python3-aiohttp, python3-jwt và
python3-cryptography (NVT Cloud thường đã cài); cần đồng hồ đúng.

```sh
sudo systemctl is-active nvt-admin.service
sudo systemctl is-active nvt-link.service
sudo python3 -I -c 'import aiohttp, jwt'
sudo python3 -I nvt_remote_admin.py install
sudo python3 -I nvt_remote_admin.py status
```

Nếu thiếu thư viện: `sudo apt-get install python3-aiohttp python3-jwt python3-cryptography`.
Cài đặt yêu cầu hostname, team, AUD và email; tạo mật khẩu Remote Admin riêng
(tối thiểu 12 ký tự) và khóa Authenticator riêng. Nhập mã 6 số để xác nhận.
Sử dụng khóa theo thời gian, không chia sẻ khóa hoặc chụp ảnh gửi chat.
Xác nhận YES; installer kiểm tra chứng chỉ thực tế, cài systemd service
nvt-remote-admin độc lập và kiểm tra port loopback từ chối yêu cầu không xác thực.
Chép secret ADMIN_EDGE_KEY từ terminal riêng, không đưa vào mã hoặc GitHub.

## 3. Deploy Worker

Trong Worker mới, Settings / Variables and Secrets, tạo **Secret** ADMIN_EDGE_KEY
với giá trị terminal bước 2. Edit code: chép toàn bộ
[nvt_admin_worker.mjs](nvt_admin_worker.mjs) vào Worker Admin và Deploy.
Không thay code/binding/secret của nvt-home. VPC chỉ tới cổng 18748.
Tham khảo [VPC Services](https://developers.cloudflare.com/workers-vpc/configuration/vpc-services/)
và [workers.dev Access](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/).

## 4. Kiểm tra bắt buộc trước khi phụ thuộc Remote Admin

- Từ 4G, cửa sổ riêng tư, mở https://HOST-ADMIN.workers.dev/:
  Access yêu cầu xác thực email; trang Remote Admin yêu cầu mật khẩu riêng + OTP;
  sau đó trang Admin quen thuộc vẫn tự yêu cầu mật khẩu Admin TX3 hiện tại.
- Sai OTP, mã đã dùng hoặc sai mật khẩu không được qua. Phiên Remote Admin
  hết hạn sau 30 phút, đăng nhập mới thu hồi phiên cũ; nút Thoát Remote Admin
  ở cuối trang thu hồi phiên riêng. Không dùng máy không tin cậy.
- Mở Tổng quan, kiểm tra dữ liệu; thử thay cấu hình vô hại và đọc lại.
  Với phiên kiểm thử riêng, kiểm tra Tailscale trong Tiện ích/Store:
  Start/Restart (và Auto nếu có). Chờ BackendState Running, thử thiết bị Tailscale.
  Không reset state, logout, thay authkey, đổi DNS hoặc chạy lệnh tùy ý.
  Việc phục hồi ở đây là thủ công có xác nhận trong Admin, không phải watchdog.
  Nếu hết hạn đăng ký cần xác thực lại Tailscale theo hướng dẫn Tailscale;
  không tự động đăng ký lại hay thay cấu hình VPN.
- Kiểm tra Dashboard hiện tại trên LAN, iPad và Worker cũ vẫn hoạt động.
  Chỉ khi các bài kiểm tra 4G thành công mới coi như đã triển khai.

## Giới hạn có chủ ý

Gateway chỉ tiếp nhận /admin GET/POST như Admin hiện có; dùng IP LAN và chứng
chỉ SHA256 pin, không chuyển tiếp cookie Dashboard. Access JWT kiểm tra RS256,
issuer, audience, hạn dùng, email và subject; Worker còn có secret riêng.
Session và OTP riêng; 5 lượt thử/60 giây toàn máy, mã đã dùng lưu trên đĩa.
Dịch vụ DynamicUser, không có quyền chạy systemctl trực tiếp; phục hồi Tailscale
dùng hành động tool sẵn có của Admin (vẫn cần mật khẩu Admin TX3).
Chặn các hành động cloud31 (tắt Tunnel), ops4/check/update (nâng cấp),
studio/adminHome29/adminOther30 (ticket Dashboard LAN), và dừng/tắt tự khởi động
Tailscale. Các liên kết LAN, camera, Dashboard Studio có thể không dùng được
qua Worker Admin; giữ chúng trên LAN/Tailscale. Không phải bản sao toàn bộ
Dashboard và không phải cổng SSH. Admin thông thường vẫn có quyền sửa hệ thống;
chỉ thực hiện thao tác có chủ đích, một số thao tác có thể ảnh hưởng dịch vụ.
Tailscale hỏng không ngăn đường Cloudflare nếu TX3, Internet, Tunnel, Admin
và VPC bridge còn hoạt động. Tắt Tunnel chung từ Admin LAN vẫn làm mất cả hai
Worker. Không thử tắt Tunnel để kiểm tra.

## Chẩn đoán và gỡ

```sh
sudo python3 -I nvt_remote_admin.py status
sudo journalctl -u nvt-remote-admin -n 60 --no-pager
curl -i http://127.0.0.1:18748/
# Kỳ vọng HTTP 403 vì không có Worker secret/JWT.
sudo systemctl restart nvt-remote-admin.service
# Nếu cần gỡ riêng:
sudo python3 -I nvt_remote_admin.py rollback
```

Gỡ chỉ dịch vụ Remote Admin, không đụng Tunnel, Dashboard, Tailscale; xóa riêng
Worker/VPC/Admin Access app sau khi gỡ. StateDirectory giữ lại để chống dùng lại
OTP; cài mới cần khóa/mật khẩu/secret mới. Khi đổi IP LAN hoặc chứng chỉ Admin,
gỡ và cài lại riêng bridge trong LAN, cập nhật secret Worker. Không bỏ pin TLS.

## Kiểm thử tại máy phát triển

```sh
python3 -m unittest -v test_remote_admin
node --test test_admin_worker.mjs
```
Các test dùng Access/token giả lập hoặc JWT RSA ký cục bộ và Admin upstream
giả lập. Không thay thế kiểm thử Cloudflare/TX3 thực tế.
