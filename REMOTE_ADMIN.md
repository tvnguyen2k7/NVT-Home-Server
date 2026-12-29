# NVT Remote Admin (thử nghiệm, cài riêng)

Dành cho TX3 đã chạy nvt-admin và NVT Cloud (kể cả chế độ Dashboard Personal).
Bản Personal này **không dùng Cloudflare Access / Zero Trust checkout**;
không cần nhập thẻ Visa cho luồng xác thực này. Dùng gói hiện tại, không bật dịch vụ trả phí.
Không thay mã Admin/Dashboard hiện tại, không cài thêm cloudflared, không mở cổng
router hoặc Public Hostname. Worker và VPC Service Admin riêng dùng Tunnel đang chạy.

```text
nvt-home Worker -> VPC nvt-dashboard -> 127.0.0.1:18746 (giữ nguyên)
nvt-admin Worker -> VPC nvt-admin -> 127.0.0.1:18748 -> HTTPS IP TX3:8445/admin
                          (cùng Tunnel nvt-tx3)
```

## 1. Cloudflare (chưa deploy tự động)

- Tạo Worker **nvt-admin** (tên ví dụ), khác nvt-home. Giữ Production
  workers.dev bật, Preview URL tắt. Không chọn Enable Access/Set up Zero Trust.
  Ghi lại hostname chính xác (ví dụ nvt-admin.tvnguyen2k7.workers.dev).
  Trang đăng nhập sẽ công khai, nhưng không có quyền Admin nếu thiếu mật khẩu,
  OTP và phiên hợp lệ. Bảo vệ tài khoản Cloudflare bằng MFA.
- Networking / Workers VPC / Services: tạo HTTP service **nvt-admin**,
  chọn Tunnel TX3 đang dùng, IPv4 `127.0.0.1`, HTTP port **18748**.
  Không cấu hình cổng 8445 trực tiếp, không thêm public hostname.
- Worker Settings / Bindings: thêm VPC Service binding **ADMIN_VPC** chọn
  service nvt-admin vừa tạo. Chưa deploy mã cho tới khi có secret bước 2.

## 2. TX3 (SSH trong LAN, lần đầu)

Từ thư mục clone dự án, lấy nhánh có bản này. Không chạy installer Admin cũ,
không reset hoặc restart Tunnel. Cần python3-aiohttp (NVT Cloud thường đã cài);
cần đồng hồ đúng. Nếu chưa cài bản Remote Admin nào, chạy:

```sh
cd ~/NVT-Home-Server
git fetch origin nvt-remote-admin
git worktree add --detach ../NVT-Remote-Admin FETCH_HEAD
cd ../NVT-Remote-Admin
```

Nếu đã tạo worktree nhưng chưa cài, vào ../NVT-Remote-Admin và chạy
`git fetch origin nvt-remote-admin && git switch --detach FETCH_HEAD`.
Nếu đã cài bản Access cũ, dùng rollback từ LAN rồi cài lại Personal;
không có chuyển đổi âm thầm hạ cấp xác thực.

```sh
sudo systemctl is-active nvt-admin.service
sudo systemctl is-active nvt-link.service
sudo python3 -I -c 'import aiohttp'
sudo python3 -I nvt_remote_admin.py install
sudo python3 -I nvt_remote_admin.py status
```

Nếu thiếu thư viện: `sudo apt-get install python3-aiohttp`.
Cài đặt chỉ yêu cầu hostname Worker, mật khẩu Remote Admin riêng
(từ 8 đến 128 ký tự, khuyến nghị chuỗi ngẫu nhiên từ 16 ký tự trở lên, không
trùng mật khẩu Admin/Dashboard), khóa Authenticator riêng. Nhập mã 6 số để xác nhận.
Sử dụng khóa theo thời gian, không chia sẻ khóa hoặc chụp ảnh gửi chat.
Xác nhận YES; installer kiểm tra chứng chỉ thực tế, cài systemd service
nvt-remote-admin độc lập và kiểm tra port loopback từ chối yêu cầu không xác thực.
Chép secret ADMIN_EDGE_KEY từ terminal riêng, không đưa vào mã hoặc GitHub.
Nếu cần lấy lại khóa, chạy `sudo python3 -I nvt_remote_admin.py secret` trong terminal riêng.

## 3. Deploy Worker

Trong Worker mới, Settings / Variables and Secrets, tạo **Secret** ADMIN_EDGE_KEY
với giá trị terminal bước 2. Edit code: chép toàn bộ
[nvt_admin_worker.mjs](nvt_admin_worker.mjs) vào Worker Admin và Deploy.
Không thay code/binding/secret của nvt-home. VPC chỉ tới cổng 18748.
Tham khảo [VPC Services](https://developers.cloudflare.com/workers-vpc/configuration/vpc-services/)
và [workers.dev](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/).

## 4. Kiểm tra bắt buộc trước khi phụ thuộc Remote Admin

- Từ 4G, cửa sổ riêng tư, mở https://HOST-ADMIN.workers.dev/:
  trang Remote Admin yêu cầu mật khẩu riêng + OTP (không qua email Access);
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

## 2026.12.29.1 — Cập nhật qua NVT Update Center

Sau khi cấu hình Worker Cloudflare trong NVT Update Center 1.0.5 trở lên,
chọn Kiểm tra NVT Remote Admin và Cập nhật TX3 + Worker. Không cần SSH
hoặc dán mã Worker thủ công nếu Update Center đã được cấu hình đúng.
Xem trạng thái và thử đăng nhập Remote Admin sau cập nhật; rollback TX3 + Worker
qua Update Center nếu cần.

Đường /recovery độc lập với Dashboard và Tailscale, yêu cầu phiên Remote Admin
(mật khẩu + OTP), sau đó mật khẩu Admin TX3 cho mỗi thao tác. Chỉ kiểm tra
trạng thái, start, restart và bật tự khởi động tailscaled thông qua Admin hiện có.
Kết quả queued chỉ xác nhận nhận yêu cầu; kiểm tra lại trạng thái để biết
dịch vụ và BackendState Tailscale. Không tự đăng nhập lại tailnet, không mở
Funnel, không tắt Tunnel, không khởi động lại máy. Không chuyển ticket/quyền
LAN hoặc các thông tin riêng trong kết quả status tới trình duyệt.

Dashboard có thêm lựa chọn trực tiếp loại màn hình; dữ liệu vẫn dùng chung
hồ sơ @admin theo từng loại, không đổi màn hình khi đang chỉnh/lưu.

## Đã cài Personal: Dashboard Admin và lựa chọn tài khoản

Nút Về Dashboard có hai lựa chọn như LAN:
- Tiếp tục Dashboard admin: mở bố cục @admin trên cùng Worker Admin tại /dashboard.
  Gateway xác thực lại mật khẩu Admin TX3, dùng vé LAN do Admin cấp **chỉ trong
  bộ nhớ TX3**, xác minh UID @admin, không chuyển cookie LAN ra Internet.
  Phiên Dashboard phụ thuộc phiên Remote Admin và hết hạn cùng phiên đó.
  Dashboard từ xa **chỉnh sửa bố cục @admin** và tự lưu trực tiếp vào hồ sơ
  UI3 trên TX3. Nút Chỉnh bố cục, Quản lý tab và Giao diện gọi trực tiếp
  trình chỉnh sửa của Dashboard TX3, không phụ thuộc menu Admin LAN.
  Dữ liệu chung với LAN theo từng loại màn hình (phone, tablet,
  desktop, wall). Có thể sao chép bố cục từ tài khoản khác nếu TX3 đã có
  tính năng Admin Layout Copy. Nếu revision thay đổi đồng thời, TX3 trả 409
  để tránh ghi đè; tải lại trước khi chỉnh tiếp. Solar, BMS widget, thông số
  sức khỏe và lịch sử vẫn xem được; điều khiển thiết bị, camera và BMS Control
  chưa được mở từ Dashboard Remote Admin.
- Đăng nhập tài khoản khác: mở Worker Dashboard đang dùng, đăng nhập độc lập.

```sh
cd ~/NVT-Remote-Admin
git fetch origin nvt-remote-admin
git switch --detach FETCH_HEAD
sudo python3 -I nvt_remote_admin.py upgrade
```

Chạy qua SSH trong LAN; gõ YES. Bộ cập nhật giữ mật khẩu, OTP, secret Worker và
dữ liệu xác thực; chỉ restart dịch vụ nvt-remote-admin, phiên Admin hiện tại hết
hạn và cần đăng nhập lại. Không thay Dashboard hiện tại.
**Với tính năng Dashboard Admin, phải deploy lại nvt_admin_worker.mjs của
Worker nvt-admin** (giữ binding và Secret). Worker mới cho phép GET
Dashboard và POST lưu/copy bố cục; Worker cũ sẽ trả lỗi 404. Không chỉnh Worker Dashboard cũ.
Nếu gateway probe thất bại, bộ cập nhật thử phục hồi code/config trước đó.

MQ Solar: hai ảnh nhà ngày/đêm được truy xuất từ TX3 qua /mq-day.png và
/mq-night.png (có thể kèm đúng ?v=1.0.0). Vẫn cần phiên Dashboard Admin hợp lệ;
không mở truy cập ảnh công khai. Cập nhật cả Worker và gateway để tránh 404.

## Giới hạn có chủ ý

Gateway chỉ tiếp nhận /admin GET/POST như Admin hiện có; dùng IP LAN và chứng
chỉ SHA256 pin, không chuyển tiếp cookie Dashboard. Secret Worker 256 bit
xác thực kết nối Worker–TX3; kiểm tra hostname, Origin và IP do Worker đưa tới.
IP chỉ dùng giới hạn đăng nhập, không phải xác thực người dùng.
Session riêng cookie Secure/HttpOnly/SameSite=Strict, OTP chống dùng lại.
Giới hạn 5 lượt thử/60 giây trên mỗi IPv4 hoặc IPv6 /64, và 20 lượt/60 giây
toàn hệ thống; lưu bộ đếm và OTP đã dùng trên đĩa, không reset khi restart.
Đăng nhập đúng thu hồi phiên cũ, hết hạn tuyệt đối sau 30 phút.
Mật khẩu dùng PBKDF2-SHA256 600.000 vòng và salt riêng.
Không có lớp lọc email của Access; kẻ tấn công có thể thấy form đăng nhập
và gây gián đoạn tạm thời bằng cách làm đầy giới hạn chung. Giữ LAN/Tailscale,
không coi đây là đường cứu hộ duy nhất, và tắt Production nếu nghi ngờ sự cố.
Dịch vụ DynamicUser, không có quyền chạy systemctl trực tiếp; phục hồi Tailscale
dùng hành động tool sẵn có của Admin (vẫn cần mật khẩu Admin TX3).
Chặn các hành động cloud31 (tắt Tunnel), ops4/check/update (nâng cấp),
studio/adminOther30 (ticket Dashboard LAN), và dừng/tắt tự khởi động
Tailscale. adminHome29 chỉ được dùng riêng sau khi có phiên Remote Admin và mật khẩu Admin TX3; cookie LAN không gửi tới trình duyệt. Dashboard Admin đọc/ghi đúng hồ sơ @admin trên Worker Admin; tài khoản khác chuyển sang Worker Dashboard riêng (đăng nhập độc lập). Các liên kết LAN, camera, Dashboard Studio có thể không dùng được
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
# Kỳ vọng HTTP 403 vì không có Worker secret.
sudo systemctl restart nvt-remote-admin.service
# Nếu cần gỡ riêng:
sudo python3 -I nvt_remote_admin.py rollback
```

Gỡ chỉ dịch vụ Remote Admin, không đụng Tunnel, Dashboard, Tailscale; xóa riêng
Worker/VPC Admin sau khi gỡ. StateDirectory giữ lại để chống dùng lại
OTP; cài mới cần khóa/mật khẩu/secret mới. Khi đổi IP LAN hoặc chứng chỉ Admin,
gỡ và cài lại riêng bridge trong LAN, cập nhật secret Worker. Không bỏ pin TLS.

## Kiểm thử tại máy phát triển

```sh
python3 -m unittest -v test_remote_admin
node --test test_admin_worker.mjs
```
Các test dùng Worker/VPC và Admin upstream giả lập; kiểm tra OTP, giới hạn
đăng nhập qua restart, phiên, CSRF, route và Secret. Không thay thế kiểm thử
Cloudflare/TX3 thực tế.
