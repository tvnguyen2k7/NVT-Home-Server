# NVT Update Center 1.0.9 — TX3

Từ 1.0.9: kết nối trực tiếp HTTPS LAN trên subnet đã cấu hình không cần mật khẩu; Cloudflare, Tailscale và backend loopback vẫn cần phiên đăng nhập. Thiết bị trong LAN được phép kiểm tra, cập nhật và khôi phục. Không mở cổng LAN ra Internet; vẫn giữ HTTPS và xác nhận thao tác. Nâng cấp chính Update Center qua SSH: `cd ~/NVT-Home-Server && git pull --ff-only && sudo python3 -I update-center/center.py install`.

Trung tâm cập nhật độc lập cho TX3 Armbian/Debian, điều khiển từ trình duyệt điện thoại qua **HTTPS LAN, Tailscale Serve hoặc Cloudflare Workers**. Cài một lần, sau đó không cần PowerShell hoặc máy tính cho các bản phát hành được đăng ký trong danh mục. Không thay đổi Dashboard, Remote Admin, Cloudflare, ESP32 hoặc BMS khi chỉ cài Update Center.

## Hub qua Cloudflare với mật khẩu riêng (1.0.8)

Không cần Zero Trust, OTP hoặc Tailscale. Trang đăng nhập mở ra Internet. Người có mật khẩu từ xa có quyền quản trị cập nhật. Dùng mật khẩu ngẫu nhiên riêng, lưu trong trình quản lý mật khẩu. Phiên kéo dài 30 phút. Sau 5 lần sai trong 2 phút, đăng nhập từ xa tạm bị giới hạn cho mọi người, độc lập với LAN.

1. Tạo Worker riêng trên workers.dev, tắt preview. Gắn duy nhất biến HUB kiểu VPC Service vào dịch vụ HTTP riêng trên Tunnel TX3, đích 127.0.0.1 cổng 18750. Không mở cổng router. Triển khai hub_worker.mjs trên Worker này.
2. Khi không có tác vụ đang chạy, thực hiện trên TX3, thay tên miền mẫu bằng tên Worker thật.

        cd ~/NVT-Home-Server && git pull --ff-only && sudo python3 -I update-center/center.py install
        sudo python3 -I /opt/nvt-update-center/center.py hub-direct --hub-host nvt-hub.example.workers.dev

3. Đặt và xác nhận mật khẩu riêng 8–128 ký tự. Chạy lại hub-direct để đổi mật khẩu từ xa. Lệnh lưu cấu hình cả khi Worker chưa sẵn sàng. Nếu đã cấu hình token Workers, có thể chạy hub-publish để triển khai mã thay cho chỉnh sửa thủ công.
4. Thử qua 4G ở /hub/, mở Update Center để đăng nhập, sau đó mở NVT Hub. Chạy hub-disable trên TX3 để tắt từ xa. Cài lại giữ nguyên chế độ cũ. Cấu hình Access cũ vẫn kiểm tra chữ ký nếu chưa chuyển chế độ.

## Tùy chọn cũ dành cho hệ thống có Cloudflare Access (1.0.6)

Dành cho TX3 đã cài Hub. Chạy khi không có tác vụ đang xử lý.

    cd ~/NVT-Home-Server && git pull --ff-only && sudo python3 -I update-center/center.py install

1. Trong Cloudflare Workers & Pages tạo Worker Hello World riêng, ví dụ nvt-hub, cùng tài khoản với Dashboard. Dùng hostname workers.dev chính thức và bật Cloudflare Access cho toàn bộ hostname. Tắt URL preview không cần thiết. Tạo chính sách Allow chỉ email chủ nhà với OTP, bỏ chính sách rộng hơn hoặc Bypass. Sao chép AUD của ứng dụng riêng, dùng đúng tên team Zero Trust. Cửa sổ ẩn danh phải được chuyển đến trang đăng nhập Access. Chưa gắn dịch vụ nào vào Worker khác.
2. Workers VPC → Services tạo dịch vụ HTTP tên nvt-hub-tx3 qua Tunnel TX3 hiện hữu, đích 127.0.0.1 cổng 18750. Worker Hub → Bindings → VPC Service → biến HUB → chọn dịch vụ này. Không tạo public hostname cho Tunnel, không dùng 18749, không mở port router. Worker mới chỉ cần binding HUB.
3. Trên TX3 (cần gói Debian python3-jwt và python3-cryptography, thường có sẵn khi dùng Dashboard Cloudflare) chạy lần lượt

    sudo python3 -I /opt/nvt-update-center/center.py hub-configure
    sudo python3 -I /opt/nvt-update-center/center.py hub-publish

Lệnh đầu hỏi hostname Worker, tên team, AUD rồi email. Lệnh thứ hai dùng token Workers của cloud-configure, cần có quyền chỉnh sửa Worker mới. Xác nhận đúng hostname bằng HUB. Lệnh chỉ thay mã Worker riêng đã có binding, có kiểm tra redirect Access trước và sau deploy. Nếu chưa có token, có thể triển khai nội dung hub_worker.mjs trong Edit code của riêng Worker Hub sau khi bật Access và gắn HUB. Không dán token vào Worker hay chat. Để đồng bộ Worker Hub cho các bản mới, chạy lại hub-publish từ bản Update Center đã cài. Ba Worker ứng dụng khác vẫn đi kèm release riêng.

4. Dùng 4G, tắt Tailscale, mở https://TEN-WORKER.TEN-TAI-KHOAN.workers.dev/hub/ trong cửa sổ riêng tư. Xác thực Access, mở Update Center, đăng nhập rồi Mở NVT Hub. Thử Kiểm tra tất cả và mở từng trang. Kiểm tra chuyển hướng Access chưa chứng minh đường truyền VPC hoặc quyền đăng nhập. Tại Hub LAN, đăng nhập Update Center và bấm Đồng bộ liên kết để cập nhật danh sách đã lưu. Cloudflare không lưu danh sách ngoại tuyến. Quyền cập nhật/khôi phục sau hai lớp đăng nhập tương đương LAN. Không dùng trên máy dùng chung. Đăng xuất NVT và Access khi xong.
5. Tắt riêng cổng Cloudflare trên TX3 bằng sudo python3 -I /opt/nvt-update-center/center.py hub-disable. Gỡ binding HUB nếu ngừng sử dụng. Khi cần phục hồi Worker, dùng Deployments trên Cloudflare. LAN và Tailscale vẫn độc lập.

Bản 1.0.5 ghép Worker Cloudflare vào release TX3 tương ứng, xác minh Git commit, mã và binding; chỉ triển khai khi quản trị viên nhấn Cập nhật. Hỗ trợ đồng bộ riêng Worker nếu TX3 đã đúng bản.

Bản 1.0.4 thêm NVT Hub: trang điều hướng LAN/từ xa, cài lên màn hình chính và lưu danh sách liên kết trên chính điện thoại. Không công khai URL riêng, không lưu mật khẩu hay token.

Bản 1.0.3 bổ sung đường HTTPS LAN trực tiếp, không cần bật Tailscale khi ở nhà. Chỉ bật LAN khi quản trị viên dùng `--enable-lan`, giữ nguyên mật khẩu, lịch sử và đường truy cập từ xa.

Bản 1.0.2 hỗ trợ cập nhật từ BMS TX3 0.5.18 chưa có OTA: chỉ chấp nhận khi xác minh mã cài trên TX3, nhận dạng dịch vụ đang chạy và cổng xác thực nội bộ. Bản 0.5.19 trở lên vẫn phải kiểm tra được trạng thái OTA.

Bản 1.0.1 giảm độ dài mật khẩu tối thiểu từ 12 xuống 8 ký tự; mật khẩu cũ vẫn dùng được. Nên đặt mật khẩu riêng, khó đoán và dài hơn nếu có thể.

## 1. Cài trên TX3 (một lần)

Điện thoại Android/iOS: bật Tailscale đã đăng nhập tài khoản của chủ TX3, mở ứng dụng SSH đến tài khoản TX3 qua IP Tailscale hoặc IP LAN của thiết bị. Cũng có thể dùng SSH hiện tại từ máy tính. Không đưa mật khẩu hoặc private key vào chat.

Chạy:

```bash
cd ~/NVT-Home-Server
git pull --ff-only
sudo python3 -I update-center/center.py check
sudo python3 -I update-center/center.py install --import-bms-key --bms-repo OWNER/PRIVATE_BMS_REPO
```

Lệnh cuối tạo mật khẩu riêng 8–128 ký tự, đăng ký kho BMS riêng (thay OWNER/PRIVATE_BMS_REPO bằng tên kho thực tế, lưu chỉ trên TX3), sao chép deploy key BMS đã có tại `~nvt/.ssh/nvt_bms_deploy` vào thư mục riêng của root (không in key) nếu file tồn tại với quyền đúng, kiểm tra GitHub và cài hai systemd service tự khởi động. Không cài gói apt, không ghi đè repo Home/BMS đang chạy, không thay đổi các service cũ. Cần systemd, Python 3.9+, Git, OpenSSH và ít nhất 512 MiB dung lượng trống. Để dùng Tailscale từ xa cần kết nối Tailscale; HTTPS LAN cần openssl và ip. Nếu GitHub BMS lỗi, Home/Remote vẫn dùng được; chạy lại `sudo python3 -I /opt/nvt-update-center/center.py import-bms-key --bms-repo OWNER/PRIVATE_BMS_REPO` sau khi xác minh deploy key read-only trên GitHub.

**Chỉ tiếp tục khi thấy `NVT UPDATE CENTER 1.0.6 OK`.**

```bash
sudo tailscale serve status
sudo tailscale funnel status
```

Nếu cổng 9444 đã dùng, hoặc không chắc kết quả, dừng lại để kiểm tra — không chạy reset. Nếu chưa được dùng:

```bash
sudo tailscale serve --bg --https=9444 http://127.0.0.1:18749
sudo tailscale serve status
```

Cần bật MagicDNS và HTTPS certificates cho tailnet nếu chưa có. Nếu Tailscale yêu cầu bật HTTPS, làm theo liên kết đăng nhập của Tailscale, sau đó chạy lại. Không dùng Funnel, không chuyển tiếp cổng router, không đưa cổng 18749/9444 vào Cloudflare Tunnel. Giữ nguyên cấu hình Serve cổng 9443/8446 đã có. Tailnet ACL/grants nên giới hạn 9444 cho thiết bị/tài khoản của chủ TX3.

Điện thoại bật Tailscale rồi mở URL được bộ cài in ra. Thêm vào màn hình chính nếu muốn. Kiểm tra chứng chỉ HTTPS hợp lệ trước khi nhập mật khẩu.

## 1b. Bổ sung HTTPS LAN (tùy chọn)

Với Update Center đã cài, chỉ khi không có tác vụ đang chạy, thực hiện từ SSH trong LAN:

```bash
cd ~/NVT-Home-Server
git pull --ff-only
sudo python3 -I update-center/center.py install --enable-lan
```

Bộ cài mặc định lấy IP LAN từ cấu hình Home Server, đối chiếu địa chỉ thực trên interface TX3 và subnet RFC1918. Có thể dùng `--enable-lan --lan-ip IP_LAN` (thay IP_LAN bằng IP của TX3) nếu cần. Mặc định cổng LAN 9444, chỉ bind vào IP LAN cụ thể, không bind 0.0.0.0 hoặc IP Tailscale. Nếu cổng trùng dịch vụ khác, bộ cài kiểm tra không đạt và khôi phục bản trước; có thể chọn `--lan-port 9445` sau khi kiểm tra xung đột. Địa chỉ từ xa vẫn cổng 9444. Không thay đổi router, không mở port Internet, không dùng Funnel. Giữ IP LAN cố định/reservation.

**Bước tin cậy chứng chỉ, một lần trên điện thoại:**

1. Dùng kết nối Tailscale HTTPS hợp lệ đã có để đăng nhập Update Center. Cuối trang mục **Truy cập Update Center** chọn **Tải chứng chỉ LAN**, hoặc mở URL Tailscale ở đường dẫn `/lan-ca.crt`. Đây chỉ là chứng chỉ CA công khai khớp với HTTPS LAN của TX3, không phải khóa bí mật. Nếu muốn không bật Tailscale ngay cả lúc lấy chứng chỉ, quản trị viên có thể chuyển file `/etc/nvt-update-center/lan-ca.crt` từ TX3 qua SSH/SFTP tin cậy.
2. Android: Cài đặt → Bảo mật và quyền riêng tư → Cài đặt bảo mật khác → Mã hóa và thông tin xác thực → Cài đặt chứng chỉ → Chứng chỉ CA. Tên menu có thể khác theo hãng máy. Chọn `NVT-Update-LAN-CA.crt` đã lấy từ TX3. Chỉ tin cậy đúng CA riêng của TX3; không bỏ qua cảnh báo HTTPS hoặc cài CA không rõ nguồn gốc.
3. Tắt Tailscale trên điện thoại, vào Wi-Fi nhà và mở URL LAN do bộ cài in ra. Đăng nhập bằng mật khẩu Update Center hiện có.

Cổng LAN dùng TLS tối thiểu 1.2, cấm peer ngoài subnet, kiểm tra Host/Origin riêng. Chứng chỉ CA dành riêng cho Update Center, giới hạn tên IP; khóa ký CA được tạo trong thư mục tạm root-only và xóa sau khi ký duy nhất một chứng chỉ máy chủ. Không dùng/copy khóa của Home Server. Mật khẩu, giới hạn đăng nhập, lịch sử dùng chung; cookie và phiên theo từng địa chỉ. Chứng chỉ được giữ khi nâng cấp nếu đúng IP và còn hạn; nếu IP đổi hoặc chứng chỉ gần hết hạn (14 ngày), chạy lại install để cấp mới và cài CA mới lên điện thoại. Chu kỳ 365 ngày. Xóa CA cũ ở điện thoại khi không còn dùng.

Xem cổng LAN, trạng thái TLS và fingerprint CA bằng:

```bash
sudo python3 -I /opt/nvt-update-center/center.py status
```

Tắt riêng LAN, giữ Tailscale: chạy lại `sudo python3 -I update-center/center.py install --disable-lan` từ repo đã cập nhật. Nếu cần bỏ tin cậy CA trên điện thoại, xóa chứng chỉ NVT Update Center LAN CA trong cài đặt Android.

## 1c. NVT Hub — một trang truy cập TX3

Sau khi cài Update Center 1.0.3 và mở LAN thành công, cập nhật lên 1.0.4 khi không có tác vụ đang chạy:

```bash
cd ~/NVT-Home-Server
git pull --ff-only
sudo python3 -I update-center/center.py install --hub-cloud-dashboard https://dashboard.example.org --hub-cloud-admin https://admin.example.org --hub-cloud-bms https://bms.example.org
```

Thay 3 URL ví dụ bằng URL Cloudflare thực tế của hệ thống; bỏ tùy chọn không sử dụng. Các giá trị chỉ ghi vào cấu hình riêng trên TX3, giữ khi nâng cấp; dùng `off` để xóa một địa chỉ. NVT Hub tự lấy IP LAN, cổng Update Center, hostname/IP Tailscale đã cấu hình. Các cổng Dashboard 8446, Admin 8445 LAN / 9443 Tailscale và BMS 8765 là cấu hình chuẩn của dự án. Không tự mở hoặc đổi port, không kiểm tra tình trạng dịch vụ chỉ bằng việc có liên kết.

1. Đăng nhập Update Center qua HTTPS LAN đã tin cậy. Bấm **Mở NVT Hub · Tất cả trang TX3**. Trang ở đường dẫn `/hub/`.
2. Đợi thông báo **Sẵn sàng mở trang khi đổi mạng**. Chrome → menu ba chấm → **Thêm vào màn hình chính** hoặc **Cài đặt ứng dụng**. Nếu trình duyệt không hỗ trợ Service Worker hoặc bộ nhớ lưu trữ, trang báo chưa sẵn sàng.
3. Mở biểu tượng NVT Hub, chọn **Trong nhà · LAN** hoặc **Ngoài nhà**. Dashboard và Admin có liên kết Cloudflare / Tailscale tùy cấu hình, BMS Monitor dùng LAN / Tailscale, BMS Web Cloudflare mở đường dẫn /web/; bridge vẫn phục vụ app BMS; Update Center từ xa dùng Cloudflare nếu đã bật, hoặc Tailscale. Các dịch vụ tự yêu cầu đăng nhập của riêng chúng.
4. Khi đổi liên kết: cập nhật cấu hình riêng từ SSH, mở Update Center, đăng nhập, mở Hub và nhấn **Đồng bộ liên kết**. Xóa danh sách lưu trên điện thoại nếu không còn dùng.

Service Worker chỉ lưu bộ khởi chạy tĩnh và chỉ trong scope `/hub/`; không chặn trang Update Center hay API, không lưu cookie, mật khẩu, token, trạng thái thiết bị hoặc lịch sử. Danh sách URL không chứa bí mật được tải từ `/api/hub` yêu cầu phiên đăng nhập, lưu localStorage của riêng origin; cập nhật không xóa danh sách mạng đã lưu. Không đưa địa chỉ riêng lên GitHub, không công khai Hub qua Cloudflare. Chỉ Hub mở ngoại tuyến; các dịch vụ đích vẫn cần mạng thích hợp. Nếu xóa dữ liệu Chrome hoặc hệ điều hành thu hồi bộ nhớ đệm, mở Hub qua mạng LAN lại để đồng bộ. Khi sửa bộ khởi chạy, tăng tên cache trong cả hub.js và hub-sw.js để nhận phiên bản mới.

## 1d. Ghép Worker Cloudflare với release (1.0.5)

Không cần Cloudflare Git auto-deploy riêng: Update Center quản lý triển khai theo **cùng Git commit** của từng thành phần. Không bật cơ chế deploy độc lập cho các Worker này vì có thể làm lệch phiên bản TX3.

| Thành phần | Worker trong Git archive | Binding bắt buộc hiện hữu |
| --- | --- | --- |
| NVT Home Server | nvt_worker.js | NVT (VPC service) |
| NVT BMS Monitor | bms_app_worker.js | APP (VPC service), EDGE (secret) |
| NVT Remote Admin | nvt_admin_worker.mjs | ADMIN_VPC (VPC service), ADMIN_EDGE_KEY (secret) |

**Thiết lập một lần**: Cloudflare Dashboard → API Tokens → Create Custom Token. Chọn quyền Account → Workers Scripts → Edit (tên quyền có thể là Workers Scripts Write, hoặc Individual Workers Editor nếu tài khoản hỗ trợ phạm vi từng Worker). Giới hạn tài khoản/Worker đúng mục đích; không cần quyền Tunnel, DNS, Access, storage, billing. Lấy Account ID từ trang tổng quan Workers. Không đưa token vào chat, GitHub, câu lệnh, hoặc ảnh màn hình. Không dùng Global API Key.

Sau khi nâng cấp Update Center từ SSH khi không có tác vụ đang chạy:

    cd ~/NVT-Home-Server
    git pull --ff-only
    sudo python3 -I update-center/center.py install
    sudo python3 -I /opt/nvt-update-center/center.py cloud-configure

Nhập Account ID, dán API token vào lời nhắc ẩn, kiểm tra Worker/binding và gõ YES. Ánh xạ tên Worker tự lấy từ 3 URL Cloudflare đã lưu tại NVT Hub; cấu hình lưu file root:600 riêng trên TX3. Lệnh thiết lập chỉ gọi GET để kiểm tra, không triển khai hoặc thay đổi Cloudflare. Token không xuất hiện trong lịch sử, API web hoặc GitHub. Nếu đổi token, chạy lại cloud-configure; nếu không sử dụng nữa, thu hồi token tại Cloudflare. Có thể kiểm tra lại bằng:

    sudo python3 -I /opt/nvt-update-center/center.py cloud-status

Mở Update Center → **Kiểm tra tất cả**. Mỗi thành phần có dòng Worker Cloudflare: mã băm 12 ký tự đang chạy và mã của release tương ứng. Khi có bản mới, **Cập nhật TX3 + Worker**; khi chỉ Worker khác mã, **Đồng bộ Worker**. Nếu cấu hình Cloudflare chưa có/không hợp lệ mà thành phần đang dùng Cloudflare, Update Center không cho cập nhật riêng TX3 để tránh trượt phiên bản. Thành phần thật sự không dùng Cloudflare vẫn hỗ trợ cập nhật TX3 riêng.

Quy trình: kiểm tra release đã khóa commit, xác minh deployment một version 100% traffic, kiểm tra binding và settings; tải version Cloudflare mới **chưa deploy**, kế thừa binding từ version đang phục vụ bằng ID cụ thể (inherit), không sao chép giá trị secret. Kiểm tra version mới có đúng mã và cấu hình; cài/health check TX3 trước khi chuyển Cloudflare 100% traffic. Xác minh deployment đang hoạt động, kiểm tra HTTPS chưa đăng nhập, lưu mã TX3 và version ID cũ để khôi phục. Mã Worker thay đổi thì mới tạo version. Rollback cố gắng phục hồi cả TX3 và Worker; nếu chưa xác nhận được, khóa tác vụ mới để kiểm tra bằng SSH. Không ghi đè deployment bên ngoài đã thay đổi. Không cập nhật DNS, route, tunnel, Access policy, quyền người dùng, firmware OTA, hoặc gói hệ điều hành. Không khai báo Worker mới/đổi tên, không hỗ trợ multi-module, assets, Durable Object/migration, traffic split hoặc binding ngoài phạm vi đã kiểm thử.

**Giới hạn:** đây không phải giao dịch nguyên tử xuyên TX3 và Cloudflare. Không triển khai song song từ dashboard/Git integration; có thể có gián đoạn ngắn khi chuyển phiên bản. API hiện hành: GET/POST script deployments, GET/POST Worker versions (JSON, include=modules, deploy=false). Không thể xác minh đăng nhập Cloudflare Access/OTP mà không dùng thông tin đăng nhập; kiểm tra HTTPS chỉ xác minh phản hồi chưa đăng nhập và Worker API, người dùng cần mở thử Dashboard/Admin/BMS sau cập nhật. Phiên bản cũ phải còn trên Cloudflare để khôi phục. Khi mất điện/mạng giữa giao dịch, Update Center tự khóa và không tự chạy lại; xem log root và /var/lib/nvt-update-center/backups/<job-id>/cloud.json để đối chiếu version/deployment, không dùng CLEAR trước khi xác minh hai phía. Backup trước 1.0.5 không có version Worker nên không cung cấp nút rollback ghép cặp.

Phát hành Home/Remote: thêm trường worker đúng tên file vào catalog (hoặc dùng adapter cố định); file Worker phải nằm trong cùng commit được duyệt với bộ cài. BMS dùng cùng commit main đã khóa tại kho riêng. Khi thay mã TX3 Home cần tăng release/marker theo quy ước. Không đưa token, binding ID thực tế, hostname riêng, URL hoặc commit kho BMS riêng vào kho công khai.

## 2. Sử dụng

- **Kiểm tra tất cả:** đọc danh mục `update-center/releases.json` từ nhánh main của Home Server; BMS đọc phiên bản từ main của kho BMS riêng đã đăng ký trực tiếp trên TX3. Tải/pin các Git commit trong kho riêng của root, kiểm tra chúng thuộc đúng nhánh, kiểm tra tương thích. Có thể kiểm tra từng thành phần.
- **Cập nhật:** chỉ bật nếu thấy bản phát hành đã kiểm tra trong 1 giờ. Xác nhận đúng commit và không có thao tác quan trọng. Cài tuần tự, có thể thoát trang hoặc mất mạng điện thoại mà TX3 vẫn tiếp tục xử lý.
- **Khôi phục:** nếu cập nhật trước đó do Update Center thực hiện và mã/cấu hình liên quan chưa thay đổi, phục hồi mã trước đó. Home dùng cơ chế rollback của bộ cài. BMS/Remote dùng bộ sao lưu cố định, kiểm tra health; lịch sử hiện tại không bị chép đè.
- **Nhật ký:** các bước, ngày giờ, trạng thái, mã commit; xuất JSON. Log thô từ installer chỉ lưu root trên TX3, không đưa ra trình duyệt vì có thể chứa thông tin nội bộ.
- **ESP32 OTA:** vào BMS Monitor → Cài đặt → Thiết bị → Cập nhật FW OTA. Update Center không nạp firmware, không tự thay đổi chế độ radio. Tránh cập nhật TX3 trong lúc ESP32 OTA; BMS bridge đang có cho phép kiểm tra trạng thái OTA qua loopback. Nếu chưa có bridge, cần tự xác nhận ESP32 không OTA.
- **AdGuard, Tailscale, Cloudflare:** chỉ đọc trạng thái. Không cập nhật OS/kernel hoặc thành phần mạng tự động nhằm giữ đường truy cập từ xa.

## 3. Bản phát hành đã đăng ký ban đầu

| Thành phần | Version | Git branch | Bộ cài |
| --- | --- | --- | --- |
| NVT Home Server | 36 | main | dashboard36.py check/install/rollback |
| NVT BMS Monitor (TX3 + bridge nếu đã cài) | Đọc từ kho BMS private trên TX3 | main của repo BMS riêng | deploy_tx3.py + bms_app_bridge.py upgrade |
| NVT Remote Admin | commit 158c3f3 (2026.12.26) | nvt-remote-admin | nvt_remote_admin.py upgrade |

Danh mục lấy từ đúng repo `tvnguyen2k7/NVT-Home-Server`. Mỗi release Home/Remote cần SHA commit đầy đủ, version, installer, ghi chú và file Worker tương ứng trong cùng commit. Thay danh mục khi phát hành bản mới; không tự lấy commit HEAD chưa đăng ký cho hai thành phần đó. Riêng BMS, chỉ đọc commit main và phiên bản trong kho BMS private đã cấu hình tại TX3; mã commit private không xuất hiện trong kho công khai. Bản BMS đang được kiểm tra phải được người dùng xác nhận trước khi cài. Home adapter hỗ trợ bộ cài dạng `dashboardNN.py check/install/rollback` với marker `nvtReleaseNN` tương ứng; BMS/Remote giữ adapter cố định. Các bản cài khác hoặc dịch vụ mới cần bổ sung adapter đã kiểm thử; không nhập lệnh shell tùy ý từ web. Không tự cập nhật Update Center hoặc hệ thống mạng từ web ở bản 1.0.5. Tự cập nhật center bằng cách chạy lại lệnh install trên SSH sau khi cập nhật kho, giữ mật khẩu/lịch sử.

## 4. Kiến trúc và dự phòng

- Web user không có sudo; backend Tailscale chỉ bind 127.0.0.1:18749, LAN HTTPS (khi đã bật) chỉ bind đúng IP nội bộ và nhận peer trong subnet. Cả hai bảo vệ bởi mật khẩu riêng (PBKDF2-SHA256), giới hạn đăng nhập, phiên 30 phút, cookie Secure/HttpOnly/SameSite và kiểm tra Origin cho POST. Web giao tiếp qua Unix socket chỉ cho tài khoản dịch vụ với root worker.
- Worker chỉ chấp nhận check/apply/rollback của các thành phần cố định, không nhận lệnh/URL/đường dẫn tùy ý từ trình duyệt. GitHub HTTPS xác thực chứng chỉ TLS; private repo dùng deploy key và SSH host key Ed25519 của GitHub đã ghim. Kho Git mirror của root tách khỏi checkout thường; gói được xuất theo đúng commit, từ chối đường dẫn ngoài thư mục, symlink và file đặc biệt.
- **Ranh giới tin cậy:** chủ repo GitHub/nhánh/danh mục là nhà phát hành có quyền cung cấp mã cài mới chạy root. Khuyến nghị bật 2FA và bảo vệ nhánh/giới hạn người được push. Pin commit đảm bảo đúng phiên bản được xác nhận, không thay thế chữ ký phát hành độc lập.
- Tự khóa worker nếu mất điện/khởi động lại giữa tác vụ hoặc không xác minh được rollback. Không tự chạy lại tác vụ. Các bản sao của center ở `/var/lib/nvt-update-center/backups` (root-only); bao gồm tệp ứng dụng và một số cấu hình bridge có bí mật, không gửi nguyên thư mục. BMS installer tự sao lưu SQLite/config riêng; rollback mã không đảo ngược migration DB, vì vậy chỉ nên sử dụng bản tương thích.
- Không cập nhật cùng lúc từ SSH và web, không thực hiện OTA hoặc ngữ cảnh quan trọng trong thời gian cài. Không tự phục hồi dữ liệu/OS nếu lỗi nguồn điện. Giữ bản sao hệ thống ngoài TX3.

Kiểm tra:

```bash
sudo python3 -I /opt/nvt-update-center/center.py status
sudo systemctl status nvt-update-worker nvt-update-web --no-pager
sudo journalctl -u nvt-update-worker -u nvt-update-web -n 50 --no-pager
```

Đổi mật khẩu (8–128 ký tự, hủy phiên đăng nhập): `sudo python3 -I /opt/nvt-update-center/center.py password`.

Nếu job bị gián đoạn, kiểm tra service, file backup và log root `/var/lib/nvt-update-center/logs/<job-id>.log` qua SSH. Chỉ khi đã khôi phục và xác minh hệ thống, dùng `sudo python3 -I /opt/nvt-update-center/center.py clear-interrupted`, gõ CLEAR. Không gửi log thô chưa che thông tin nhạy cảm.

Tắt riêng Update Center (giữ các app, dữ liệu và bản sao):

```bash
sudo tailscale serve --https=9444 off
sudo systemctl disable --now nvt-update-web nvt-update-worker
```

## 5. Kiểm thử

```bash
cd update-center
python3 -m unittest -v test_center
node --check app.js  # nếu có Node
```

Kiểm thử tự động: HTTPS thực tế với CA riêng và TLS, IP/subnet, phân tách phiên, kiểm tra Host/Origin, từ chối chứng chỉ sai, danh mục, chống traversal/symlink, commit/phiên hết hạn, khóa cập nhật đồng thời, khóa khi gián đoạn, guard thay đổi ngoài Update Center, đăng nhập, cookie, CSRF, API whitelist. Chưa kiểm chứng trực tiếp TX3, Tailscale Serve hoặc quyền deploy key thật. Thử kiểm tra từng thành phần trên TX3 trước khi bấm cập nhật.
