# NVT Home Server · 0.2.4 thử nghiệm

Bộ cài dịch vụ cho Linux ARM64 đã chạy trên microSD. Chưa thử trên TX3 Mini thật. Không kèm firmware, image, DTB hoặc công cụ ghi eMMC.

## 1. Xác định bo mạch trước khi boot

Trong terminal Android chạy `sh /sdcard/Download/android-info.sh` sau khi tải file vào Download, hoặc dùng `adb shell sh < android-info.sh` từ Linux. Gửi kết quả kèm ảnh nhãn đáy và mã PCB nếu có. Không gửi mật khẩu, URL chứa khóa hay số serial.

Đối chiếu SoC, RAM, Ethernet, chip lưu trữ và mã PCB với hướng dẫn của đúng image. Chỉ thử bản Armbian arm64 có quy trình boot ngoài đã kiểm chứng cho bo đó. Kiểm tra checksum của nhà phát hành. Một số cách kích hoạt multiboot có thể đổi môi trường boot trong máy. Nếu chưa rõ, dừng ở đây. Không chạy update.zip, cài vào eMMC hay sửa bootloader.

Sau khi boot SD kiểm tra `lsblk -o NAME,SIZE,TYPE,MOUNTPOINTS`, `swapon --show`, Ethernet, nhiệt độ và khởi động nguội. Không cho mount hay dùng swap trên bộ nhớ trong. Tắt máy, tháo SD và xác nhận Android vẫn chạy trước khi triển khai.

## 2. Cài từ Linux trên box

Dùng hệ thống riêng, ưu tiên Debian 12 arm64 với systemd 252 trở lên, Python 3.11+, CA certificates, mạng LAN tin cậy và IP đặt trước trên router. Tải ZIP từ GitHub rồi giải nén hoặc clone repo bằng Git. Từ thư mục mã nguồn chạy

```sh
python3 install.py
python3 -m unittest -v
sudo python3 install.py --install
```

Lệnh đầu chỉ kiểm tra. Trình cài từ chối nếu không nhận diện được phân vùng gốc trực tiếp trên SD qua sysfs. Kiểm tra này không bảo đảm hành vi của firmware hay mọi mount phụ. Lệnh cuối cài gói apt, tải MediaMTX v1.22.1 ARM64 từ GitHub và kiểm tra SHA256 theo metadata release. Cần Internet khi cài. Nhập IP TX3, URL RTSP đầy đủ đã thử được với C1C (mã hóa URL ký tự đặc biệt trong thông tin đăng nhập) và mật khẩu mới riêng cho NVT. Dùng video H.264. Không chuyển mã.

Cấu hình riêng nằm trong /opt/nvt/*.json, chỉ root đọc. Chạy lại bộ cài sẽ thay cấu hình, giữ SQLite. Nếu apt cài Mosquitto dở dang, kiểm tra dịch vụ trước khi thử lại. Không dùng chung broker có sẵn.

## 3. Vận hành và tích hợp

Thay BOX bằng IP TX3. Dùng tài khoản admin. HTTP Basic không mã hóa thông tin đăng nhập. Chỉ dùng trong LAN cô lập, không mở cổng Internet, không đưa mật khẩu vào mã frontend. Không dùng chung mật khẩu Android hoặc camera.

| Địa chỉ | Chức năng |
|---|---|
| http://BOX:8080/ | Trạng thái MQTT và Solar, điều khiển xem camera và bật chế độ tự mở khi có chuông |
| http://BOX:8888/c1c/ | Đăng nhập trước trên Safari, thử phát HLS |
| http://BOX:8888/c1c/index.m3u8 | Luồng HLS MPEG-TS cho iPad |
| http://BOX:8889/c1c/ | WebRTC, cần UDP 8189 trong LAN |
| GET /api/status | JSON gồm mqtt, now, ring, watts và age tính bằng giây |
| GET /api/history | Cặp [Unix giây, W] trong 24 giờ qua |

API dùng cổng 8080. Thử từ LAN sau khi cài, curl sẽ hỏi mật khẩu. Lệnh thứ hai tạo sự kiện chuông thử, không điều khiển cổng.

```sh
curl -u admin -H 'Content-Type: application/json' -d '{"watts":850}' http://BOX:8080/api/solar
curl -u admin -H 'Content-Type: text/plain' -d 1 http://BOX:8080/api/doorbell
curl -u admin http://BOX:8080/api/status
```

HTTP 202 nghĩa là đã xếp hàng. Broker chỉ nghe 127.0.0.1:1883. Tiến trình cục bộ có thể gửi cùng payload đến nvt/solar và nvt/doorbell, không retain. Mỗi phút lưu mẫu đầu, dọn mẫu quá 30 ngày khi ghi. Trang ẩn số sau 120 giây mất dữ liệu. Chuông cách nhau dưới 3 giây được gộp. Dashboard cục bộ có thể nghe nvt/dashboard/camera với {"open_seconds":30} hoặc đọc trường ring mỗi 2 giây. Trang NVT cần mở, bật tùy chọn tự xem và cho phép phát video. Safari có thể yêu cầu thao tác phát và đăng nhập riêng từng cổng.

Chưa sửa các ứng dụng hiện hữu. Cần bộ gửi LAN chuyển charge_power_sum (W) sang watts và chuyển tín hiệu chuông sang POST. Trang Cloudflare HTTPS cần proxy HTTPS cùng nguồn có xác thực để tránh trộn HTTP, không nhúng thẳng URL LAN vào Worker. Chưa tích hợp điều khiển thiết bị thật.

## 4. Kiểm tra sau cài

```sh
systemctl status nvt nvt-camera mosquitto
sudo journalctl -u nvt -u nvt-camera -n 50 --no-pager
mosquitto_sub -h 127.0.0.1 -t nvt/dashboard/camera -C 1
```

Mở terminal thứ hai gửi chuông thử. Kiểm tra phát HLS trên iPad, WebRTC trên trình duyệt mới, ngắt rồi nối mạng camera, kiểm tra lịch sử sau reboot. Che thông tin nhạy cảm trước khi chia sẻ log. Sao lưu /var/lib/nvt/history.db khi đã dừng nvt. Dừng và tắt tự chạy bằng `sudo systemctl disable --now nvt nvt-camera mosquitto` trên box chuyên dụng.

systemd bật dịch vụ khi Linux đã boot. Thử tắt máy đúng cách rồi ngắt và cấp lại nguồn để xác minh box tự bật và chọn SD. Theo dõi nhiệt, bộ nhớ, dung lượng và video ít nhất 24 giờ trước khi dùng thường xuyên.


## MJPEG cho iPad

Trên máy đã cài từ đầu đọc USB, chạy `sudo python3 install.py --upgrade-preview --usb-root-uuid UUID` với UUID ext4 của phân vùng gốc. Giữ nguyên các tệp JSON. Dịch vụ nvt đọc thêm cấu hình camera qua systemd và dùng PyAV cùng Pillow. Mở trang 8080 và chọn Xem MJPEG. Từ v0.2.1, nút Xem MJPEG dùng /camera.jpg có xác thực để lấy từng ảnh mới, 768×432, mục tiêu 8 hình/giây, không âm thanh. Trình duyệt chỉ gửi yêu cầu tiếp khi đã vẽ ảnh trước hoặc hết thời gian chờ. Trang tạm dừng lấy ảnh khi ẩn và tự thử lại khi mất tín hiệu. Chuông vẫn mở camera 30 giây nếu bật tùy chọn. Luồng /camera.mjpg cũ vẫn dùng được cho tối đa hai kết nối đồng thời.

Các lượt xem dùng chung một kết nối RTSP bổ sung tới C1C. Khi không còn người xem, bộ giải mã dừng sau vài giây. Kiểm tra tải bằng htop và so thời gian với EZVIZ. Nếu camera giới hạn kết nối hoặc TX3 giải mã không kịp, đóng MJPEG và chọn HLS.


### v0.2.2

TX3 đọc RTSP và nén JPEG trên hai luồng xử lý riêng. Bộ nén lấy khung mới nhất, bỏ các khung trung gian và giữ kết nối thêm 15 giây sau yêu cầu cuối. Khi không nhận được khung nào trước lúc ngắt, lần thử kế tiếp dùng thông số mở RTSP cũ.

Mở /api/preview sau khi xem ít nhất 10 giây. fps_5s là tốc độ tạo JPEG trung bình trong 5 giây. skipped tính cả khung chủ động bỏ khi chuyển từ 20 xuống 8 hình/giây. retries đếm lần thử lại. jpeg_age_ms là tuổi ảnh trên máy chủ tính từ khi nén xong. drift_ms đo mức trễ tăng thêm theo thời gian video so với thời điểm tốt nhất trong cùng phiên. Số này không đo độ trễ tuyệt đối từ camera đến iPad. fallback cho biết có đang dùng cấu hình mở RTSP dự phòng hay không.


### v0.2.3

Khôi phục cách giải mã và nén của v0.2.1, giữ 768×432 và mục tiêu 8 hình/giây. Dừng sau khoảng 5 giây không có yêu cầu. Trong /api/preview, mode classic xác nhận bản sửa. decoded_fps_5s đo tốc độ giải mã đầu vào. fps_5s đo tốc độ tạo JPEG. max_gap_ms là khoảng ngắt dài nhất giữa các ảnh gần đây hoặc từ ảnh cuối tới lúc đo trong cửa sổ 5 giây, trả về null khi không có mẫu. Các số này đo trên TX3.


### v0.2.4

MJPEG ưu tiên /Streaming/Channels/102 (mode sub-102), sau đó /h264/ch1/sub/av_stream (sub-h264) nếu chưa nhận được ảnh. Khi cả hai không hoạt động, dùng URL gốc (main). HLS và WebRTC giữ nguyên. Với C1C 768×432, mục tiêu 10 FPS cho luồng phụ. Xem mode và input_size tại /api/preview trong khi mở MJPEG. Khi dừng, mode trở về idle.


## Dashboard iPad v1.0.1 trên TX3

Yêu cầu NVT v0.2.4 đang chạy. Từ thư mục dự án, chạy `sudo python3 dashboard.py --usb-root-uuid UUID` với UUID gốc đã kiểm tra. Lệnh xác minh ổ USB, tải giao diện từ mq-dashboard-ipad.tvnguyen2k7.workers.dev và chỉ chấp nhận đúng SHA256 đã kiểm tra. Khi nội dung thay đổi, lệnh dừng để tránh vá nhầm. Cần Internet khi cài. Không thay đổi nvt-camera, nvt, Android hay Worker. Dịch vụ riêng nvt-dashboard chạy trên cổng 8443.

Mở https://IP-TX3:8443 trong LAN. Chứng chỉ cục bộ tự ký cho IP, hạn 365 ngày. Đối chiếu SHA256 chứng chỉ với kết quả SSH trước khi nhập thông tin. Xem lại bằng `sudo openssl x509 -in /opt/nvt/dashboard.crt -noout -fingerprint -sha256`. Nếu Safari không cho xác minh, dừng trước khi gửi mật khẩu. Không mở cổng ra Internet. Dùng admin NVT. Chọn Chỉ xem camera TX3 để thử riêng hoặc ghép Gateway Token từ Smart Home Control. Trình duyệt lưu bố cục riêng theo địa chỉ. Sử dụng đồng bộ cài đặt trên bản Cloudflare trước và khôi phục tại bản TX3 nếu đã có bản lưu. Kiểm tra lại ánh xạ cổng. Cookie phiên Cloudflare nằm trong RAM của dịch vụ, có thể cần ghép lại sau khi khởi động lại hoặc hết phiên.

Chạm nút Camera trên đầu trang. Trong Cài đặt → Camera cổng và chuông cửa, chọn khung phải, thời gian tự đóng và tự mở theo chuông. Khi Dashboard mở ở tiền cảnh, sự kiện nvt/doorbell hiển thị camera. Kiểm tra bằng `mosquitto_pub -t nvt/doorbell -m 1`. Chuông không tự điều khiển cổng. Mở cổng là lệnh thật và hiển thị camera. Hình ảnh và trạng thái chuông đi qua TX3 nội bộ. API thiết bị, cài đặt và WebSocket Solar dùng Worker qua HTTPS/WSS. Thời tiết dùng Open-Meteo. Dừng dịch vụ riêng bằng `sudo systemctl disable --now nvt-dashboard`.


### Safari cũ

Khi 8443 hoạt động trên máy tính nhưng Safari gặp lỗi, trên TX3 đã cài Dashboard và NVT v0.2.4 chạy `sudo python3 ipad_update.py UUID` với UUID USB gốc. Mở http://IP-TX3:8080/ipad trên LAN tin cậy để xem camera và nhận chuông. Trang HTTP dùng xác thực hiện có của 8080, không nhập Gateway Token tại đó. Nút Dashboard mở https://IP-TX3:8444/ với TLS 1.2 và HTTP/1.1. Cổng này dùng chung chứng chỉ tự ký với 8443, cần xác minh trước khi đăng nhập. Cài đặt trình duyệt riêng theo cổng. Dừng listener phụ bằng `sudo systemctl disable --now nvt-ipad`. Không mở cổng ra Internet.


### Dashboard LAN v1.0.2 trên iPad

Yêu cầu bản NVT có /ipad và Dashboard HTTPS đã cài. Chạy `sudo python3 lan.py install UUID` trong thư mục dự án trên TX3, thay UUID bằng UUID phân vùng gốc USB. Dịch vụ nvt dùng aiohttp thay cho Waitress qua systemd drop-in. Các đường dẫn cũ vẫn dùng được. Truy cập http://IP-TX3:8080/dashboard với tài khoản NVT trên mạng nhà riêng. Không mở cổng này ra Internet. HTTP không mã hóa mật khẩu Basic, hình ảnh hay lệnh. Nếu mạng có thiết bị không tin cậy, dùng HTTPS.

Lịch, thời tiết và camera dùng được khi chưa ghép. Để xem thêm trạng thái thiết bị, chạy qua SSH `sudo python3 lan.py pair IP-IPAD` với IP Wi-Fi của iPad. Nhập Gateway Token ở lời nhắc ẩn. Phiên Gateway được lưu phía TX3 với quyền 0600, giới hạn một IP, ghép lại khi IP thay đổi hoặc phiên hết hạn. Cấu hình MQ và sao lưu bố cục trên bản HTTPS. Bản LAN có thể đọc cài đặt đã lưu nếu Gateway hỗ trợ. Dùng `pair-control` thay `pair` chỉ khi chấp nhận cho phép lệnh điều khiển qua HTTP trên mạng riêng. Giới hạn IP không bảo vệ khỏi người có khả năng can thiệp lưu lượng LAN. Không gửi mã Gateway từ trang HTTP. Các cổng HTTPS vẫn hoạt động độc lập.

Gỡ chế độ LAN và phiên ghép bằng `sudo python3 lan.py remove`. Dịch vụ nvt trở về cách chạy cũ.


### Dashboard LAN v1.0.3

Cài lại bằng `sudo python3 lan.py install UUID` sau khi cập nhật mã nguồn. Trình cài tải và kiểm tra SHA256 của hai ảnh MQ Solar từ Worker, lưu trên TX3. Dashboard phục vụ ảnh ban ngày và ban đêm ngay cả khi chưa ghép Gateway. Các cài đặt HTTPS mới cũng có hai đường dẫn ảnh.


### Dashboard LAN v1.0.4 · Thu thập Solar trên TX3

Cài bằng lệnh install của lan.py như trên. Chạy `sudo python3 lan.py setup IP-IPAD` trong SSH. Nếu đã có phiên Gateway cho IP này, lệnh giữ nguyên phiên và quyền. Nếu chưa ghép, nhập Gateway Token của Smart Home Control để ghép chỉ xem. Sau đó nhập danh sách Device ID thật theo thứ tự CHG, GTIL 1, GTIL 2 cách nhau bằng dấu phẩy và API Token của MQ Solar Widget. Cả hai token đều hiển thị dạng dấu sao. Ctrl+C dừng bước hiện tại.

Kiểm tra phiên lưu bằng `sudo python3 lan.py status`. Dùng `sudo python3 lan.py mq` để cập nhật riêng MQ. Khi phiên Gateway hết hạn, ghép lại bằng pair rồi cấu hình lại MQ. Mỗi lần pair thay thế phiên cũ. Cookie lưu trên TX3, không gửi cho trình duyệt.

TX3 duy trì WebSocket qua Worker khi đã cấu hình, kể cả khi đóng iPad. Dashboard lấy dữ liệu từ TX3 mỗi 2 giây. Tổng charge_power được gửi qua MQTT nvt/solar khi tất cả CHG có số liệu trong 15 giây gần nhất. GTIL ngoại tuyến không chặn ghi lịch sử. Dịch vụ NVT lưu một mẫu mỗi phút. Có thể xem lịch sử 24 giờ từ trang gốc 8080. Cần Internet và phiên Worker còn hiệu lực.

### v1.0.9 · Quản trị HTTPS

Từ thư mục dự án trên TX3 chạy `sudo python3 admin.py install UUID` với UUID USB hiện dùng. Cần bản LAN đã cài, chứng chỉ Dashboard, systemd và thư mục /var/lib/private/nvt. Lần đầu tạo mật khẩu quản trị riêng 8–128 ký tự ASCII. Truy cập https://IP-TX3:8445/admin trên máy tính trong LAN, đối chiếu dấu vân tay SHA256 do lệnh cài đặt in ra trước khi nhập mật khẩu. /admin ở cổng 8080 chuyển hướng sang HTTPS. Không mở cổng này ra Internet. Dùng `sudo systemctl disable --now nvt-admin` để tắt riêng trang quản trị.

Nút sao lưu tạo tệp .nvt bảo vệ bằng AES-GCM với mật khẩu riêng (PBKDF2-HMAC-SHA256). Lưu mật khẩu này ngoài máy chủ. Tệp gồm nguồn RTSP chứa thông tin đăng nhập, phiên Gateway, IP và quyền iPad cùng danh sách ID MQ. Không gồm hệ điều hành, Wi-Fi, mật khẩu quản trị, chứng chỉ, lịch sử Solar, bố cục trình duyệt hoặc token do Worker giữ. Khôi phục sau khi cài nền NVT và Dashboard LAN trên cùng mạng. Chỉ dùng bản sao tin cậy với địa chỉ RTSP IPv4 nội bộ. Phiên hết hạn cần ghép lại. Khôi phục thay thế dữ liệu và khởi động lại camera cùng NVT. Sao lưu trạng thái hiện tại trước khi thay đổi.

Kiểm tra GitHub đọc nhánh main của tvnguyen2k7/NVT-Home-Server. Nút cập nhật áp dụng riêng lan.py vào /opt/nvt khi phiên bản tăng, khóa theo commit đã kiểm tra và thử hoàn nguyên nếu dịch vụ hoặc kiểm tra HTTP lỗi. Chỉ dùng cho bản tương thích độc lập. Thư mục git, dịch vụ quản trị, thư viện, hệ điều hành và các unit không đổi. Khi bản mới yêu cầu thay đổi các thành phần đó cần cài qua SSH. Sau khi cập nhật hãy tải lại Dashboard.

### v1.1.0 · Quản trị TX3

Từ bản 1.0.9 dùng SSH chạy `git pull --ff-only && sudo python3 admin.py install UUID` trong thư mục dự án. Thay UUID bằng UUID phân vùng gốc USB. Giữ lại mật khẩu quản trị cũ. Nút cập nhật trong Admin 1.0.9 chỉ thay lan.py. Kiểm tra tiêu đề ADMIN 1.1.0 tại https://IP-TX3:8445/admin sau khi cài.

- Trang quản trị tự làm mới mỗi 15 giây khi hiện trên màn hình và đăng xuất sau 5 phút không thao tác. Biểu đồ CPU, RAM sử dụng và nhiệt độ có một mẫu mỗi phút, tối đa 24 giờ trong RAM của nvt-admin. CPU cần hai mẫu. Nút dịch vụ hiển thị trạng thái systemd, không xác nhận camera phát hình.
- Mỗi 24 giờ và trước thay đổi quan trọng, TX3 tạo bản sao cục bộ ở /opt/nvt/archive, tối đa 7 tệp chung. Khóa giải mã nằm trên cùng ổ nên vẫn cần tải bản sao riêng về máy khác. Không sao lưu hệ điều hành, Wi-Fi, mật khẩu quản trị hay lịch sử. Bản tải về 1.0.9 chỉ thay nguồn camera cổng và phiên iPad. Bản 1.1.0 khôi phục cả các camera bổ sung.
- Chỉ nhập token khi ghép mới hoặc cập nhật. Đổi ID cần token MQ. Nếu ghép Gateway mới khi đã có MQ, nhập cả hai token. TX3 xác minh danh sách thiết bị trước khi lưu. Khi bật điều khiển, chỉ dùng Dashboard HTTP trên mạng nội bộ tin cậy.
- Thêm tối đa ba camera phụ qua RTSP IPv4 riêng. Lưu và gỡ camera sẽ khởi động lại MediaMTX. Nguồn phụ mở theo yêu cầu, xem HLS tại http://IP-TX3:8888/cam2/ và tương tự cho cam3, cam4. C1C vẫn là camera nhận chuông. Kiểm tra hình trực tiếp sau khi lưu, trạng thái chạy của dịch vụ không xác nhận URL hoặc mật khẩu RTSP đúng.
- Kiểm tra GitHub và xác nhận để cập nhật nhóm lan.py, server.py, dashboard.py, mq_house.py cùng commit main khi phiên bản LAN tăng. Các tệp chạy dưới dịch vụ người dùng động. Nếu kiểm tra khởi động lỗi, hệ thống thử khôi phục tệp cũ. Bộ cài, nvt-admin có quyền cao, phụ thuộc, dịch vụ systemd, MediaMTX, HTML đã tạo và HĐH cần cập nhật riêng. Không đưa trang quản trị ra Internet.

### v1.1.1 · Theo dõi khởi động và bảo vệ luồng MQTT

Từ ADMIN 1.1.0 chọn Kiểm tra GitHub rồi Cài phiên bản mới. Sau khi NVT chạy lại, mở /health hoặc tải lại /dashboard và kiểm tra LAN v1.1.1. Tiêu đề ADMIN vẫn là 1.1.0. Quá trình này chỉ cập nhật các module chạy trên TX3. Không đổi mật khẩu, quyền, cấu hình Wi-Fi, camera hay hệ điều hành.

Trang /health đọc cấu hình tự khởi động của 6 dịch vụ mỗi phút qua systemd. nvt-wifi được nvt kéo lên qua Wants. NRestarts là số lần tự khởi động lại do systemd ghi nhận, không phải số lần mất điện. Cần thử khởi động thực tế để xác nhận thiết bị tự khởi động từ USB và lấy lại đúng IP.

Nhật ký 64 sự kiện gần nhất lưu trong /var/lib/nvt/incidents.json, ghi khi có thay đổi, tối đa mỗi phút và khi dừng bình thường. Có thể mất sự kiện chưa ghi nếu mất điện. Thẻ Nhật ký trong RAM tại Admin vẫn hiển thị phiên hiện tại. Khi SQLite bận hoặc lỗi, luồng ghi riêng thử lại sau 15 giây với số liệu mới nhất. Không khôi phục toàn bộ mẫu bị thiếu trong thời gian lỗi.

### v1.1.2 · Quyền truy cập nhiều thiết bị

Cập nhật cả Admin và LAN bằng SSH trong thư mục dự án với `git pull --ff-only && sudo python3 admin.py install UUID`. Dùng UUID phân vùng USB đang hoạt động. Nút cập nhật trên Admin cũ chỉ thay các module ứng dụng nên không thêm được trình quản lý IP mới. Mở lại https://IP-TX3:8445/admin và kiểm tra ADMIN 1.1.2.

Bảng Quyền truy cập Dashboard hiển thị IP của máy đang mở Admin. Giữ iPad chính trong phần Gateway và MQ Solar. Thêm tối đa 16 IP riêng khác. Chế độ mặc định Chỉ xem đọc được trạng thái, Solar và cài đặt dùng chung. Điều khiển cho phép cả điều khiển cổng, đồng bộ và thay đổi cài đặt chung. Thay đổi quyền được lưu vào cùng phiên Gateway, có trong bản sao mới. Khôi phục bản cũ sẽ thay thế danh sách quyền. Khi IP vừa được thêm, tải lại /dashboard. Nếu đổi quyền, Dashboard đang hoạt động cập nhật theo lần đọc trạng thái tiếp theo. Mỗi màn hình hoạt động hỏi Gateway khoảng 2 giây/lần. Khi đổi IP thiết bị cần thu hồi IP cũ và thêm IP mới.

Chỉ cấp quyền trong LAN tin cậy, nên đặt DHCP cố định cho từng máy. IP không xác minh danh tính người dùng. Cổng 8080 dùng HTTP. Phân quyền áp dụng cho truy vấn Gateway/MQ của Dashboard và lệnh ghi dữ liệu, không thay thế mật khẩu web NVT hoặc phân quyền camera độc lập. Camera, trạng thái hệ thống và lịch sử Solar trên trang gốc vẫn theo xác thực hiện có. Máy ngoài TX3 gửi HTTP POST tới /api/doorbell và /api/solar cần quyền điều khiển. MQTT cục bộ không thay đổi. Không nhập lại token khi chỉ thêm thiết bị. Dấu sao là chỉ báo đã cấu hình và không xác nhận token còn hiệu lực.

### v1.1.3 · Mật khẩu từ 8 ký tự

Cập nhật bằng SSH với `git pull --ff-only && sudo python3 admin.py install UUID` trong thư mục dự án. Giữ nguyên mật khẩu hiện có. Dùng `sudo python3 admin.py passwd admin` để đổi mật khẩu quản trị HTTPS (8–128 ký tự ASCII), hoặc `sudo python3 admin.py passwd web` để đổi mật khẩu chung của Dashboard và luồng camera NVT (8–96 chữ hoặc số ASCII). Chạy từng lệnh theo nhu cầu. Việc đổi mật khẩu khởi động lại các dịch vụ liên quan, yêu cầu đăng nhập lại. Mật khẩu sao lưu cho từng tệp dài 8–128 ký tự. Mở tệp cũ bằng mật khẩu lúc tạo. Không thay đổi SSH, token, PIN bố cục hoặc tài khoản EZVIZ.

### v1.1.4 · Đổi mật khẩu trên trang Admin HTTPS

Cài qua SSH như v1.1.3 để cập nhật cả dịch vụ Admin. Trên trang quản trị cổng 8445, chọn Đổi mật khẩu, chọn tài khoản, nhập lại mật khẩu Admin hiện tại rồi nhập mật khẩu mới hai lần. Admin dùng 8–128 ký tự ASCII in được. Dashboard và luồng camera NVT dùng chung 8–96 chữ cái ASCII hoặc chữ số. Chọn mật khẩu khác cả hai mật khẩu hiện tại. Sau khi đổi, đăng nhập lại. Đổi mật khẩu Dashboard sẽ khởi động lại các dịch vụ liên quan. Mật khẩu SSH và EZVIZ giữ nguyên.

### Admin 1.1.5 · Kho tiện ích và ngữ cảnh

Cài bằng SSH trong thư mục NVT-Home-Server trên USB hiện tại với `git pull --ff-only && sudo python3 admin.py install "$(findmnt -no UUID /)"`. Trang Admin HTTPS cổng 8445 hiển thị 1.1.5, LAN vẫn là 1.1.4. Cài bản này chỉ thêm các unit systemd dùng theo yêu cầu, không tự cài tiện ích.

- Kho cho phép cài, nâng cấp và gỡ vnStat hoặc smartmontools nếu nguồn APT đã cấu hình có gói tương ứng. Cài gói có thể tự chạy dịch vụ theo mặc định của hệ điều hành. Gỡ bằng dpkg giữ lại cấu hình. Không tháo ổ hoặc tắt nguồn trong khi cập nhật. Khi gặp lỗi xem nhật ký bằng `sudo journalctl -u nvt-tool-vnstat-install.service -n 30` và thay tên gói, thao tác cho phù hợp.
- Node-RED, Tailscale, Samba, go2rtc, Grafana, Zigbee2MQTT và AdGuard Home cần cài riêng theo dịch vụ systemd tương ứng. Có thể chạy, dừng, khởi động lại, đổi chế độ tự khởi động và xem số liệu khi systemd cung cấp. Liên kết dùng cổng mặc định, hãy kiểm tra cấu hình thực tế. Không quản lý container.
- Ngữ cảnh chạy trong nvt-admin. Tải thiết bị, chọn công tắc và ngày trong tuần, lưu rồi kích hoạt. Mỗi lần sửa sẽ tắt ngữ cảnh đó. Chỉ chọn thiết bị an toàn, tránh cổng, khóa hay tải cần giám sát. Bộ lọc tên và cấu hình Gateway không nhận biết được mọi thiết bị. Không tạo lịch đối nghịch cùng kênh.
- Chọn giờ Việt Nam, chuông cửa hoặc ngưỡng công suất MPPT. Sự kiện chuông có hiệu lực dưới 10 giây. Ngưỡng dùng mẫu dưới 15 giây trong 30 giây liên tục, kích hoạt một lần mỗi đợt và cách nhau ít nhất 5 phút. Không chạy bù lịch đã qua. Ngữ cảnh yêu cầu Internet và Gateway hoạt động, độc lập với quyền HTTP của iPad. Khi ghép lại Gateway hãy tắt rồi kích hoạt lại sau khi kiểm tra kênh. Đã gửi lệnh không xác nhận trạng thái vật lý.
- Tối đa 32 ngữ cảnh, lưu tại /opt/nvt/scenes.json, chưa nằm trong bản sao cấu hình Admin. Không ghi mật khẩu hoặc token vào tên ngữ cảnh.

### Dashboard LAN 2.0.0 · Tab cho iPad

Cập nhật ứng dụng NVT trong Admin bằng Kiểm tra GitHub, sau đó tải lại /dashboard trên cổng 8080. Phiên bản Admin độc lập. Không thay đổi giao diện HTTPS 8443 hoặc 8444.

Vào Cài đặt → Tab Dashboard → Thêm bộ gợi ý → Lưu. Khi không có tab phụ, Dashboard dùng toàn bộ diện tích cũ. Có thể thêm tối đa 12 tab, đổi tên, sắp xếp, chọn bố cục và nhóm thiết bị. Thiết lập phòng trong Nhóm và sắp xếp thiết bị. Tab camera mở luồng khi đang xem. Tự trở về Nhà mình sau 1, 3 hoặc 5 phút là tùy chọn trên từng máy. Chỉ giữ Nhà mình rồi Lưu để bỏ thanh tab. Hoàn tác lần lưu dùng được trong phiên trang hiện tại.

Tab lưu trong trình duyệt. Để chuyển sang máy khác, lưu rồi mở lại Tab Dashboard và chọn Chia sẻ bản đã lưu trên thiết bị có quyền điều khiển. Trên iPad chọn Tải từ TX3. Đây là một bản chung tại /var/lib/nvt/dashboard-tabs.json, không gồm PIN, token, phân phòng, lựa chọn yêu thích hay thời gian tự trở về. Việc tải thay thế danh sách tab cục bộ. Quyền truy cập từng máy vẫn do Admin cấp.

### Dashboard LAN 2.1.0 · Chỉnh trang trực tiếp

Trên /dashboard chọn trang cần sửa, mở Cài đặt → Chỉnh trang hiện tại. Nếu đã bật PIN, nhập PIN như khi mở cài đặt. Chạm để chọn ô, kéo góc ↘ để co giãn, kéo thân ô đến vùng trống hoặc thả vào ô khác để đổi chỗ. Dùng Thuộc tính để đổi màu nền, cỡ chữ cơ bản, độ rõ, bo góc và kích thước. Một số thành phần bên trong widget có kiểu hiển thị riêng. Khi thêm widget vào trang đầy, vùng lớn nhất có thể được chia đôi. Nên đặt MQ Solar trong vùng rộng.

- Lưới 24 cột × 16 hàng, tối đa 18 ô mỗi trang. Các vùng gốc gồm MQ Solar, thời tiết, lịch, camera và nhóm thiết bị. Mỗi vùng gốc xuất hiện một lần trên trang. Có thể thêm từng thiết bị của nhóm, đồng hồ số hoặc kim, ảnh, văn bản, trạng thái TX3 và biểu đồ công suất 24 giờ. Công tắc riêng vẫn tuân theo quyền LAN, bộ lọc và thiết lập ẩn của Dashboard.
- Hoàn tác hoặc làm lại trong khi sửa. Xem thử để ẩn khung chỉnh sửa. Hủy không áp dụng thay đổi. Lưu ghi vào trình duyệt. Mặc định xóa tùy chỉnh của trang đang mở sau khi xác nhận. Cài đặt → Tab Dashboard cho phép nhân đôi tab phụ, chia sẻ bản đã lưu hoặc tải lại từ TX3.
- Chỉ chia sẻ ảnh và ghi chú phù hợp cho tất cả thiết bị được cấp quyền. Ảnh được thu nhỏ và chuyển sang JPEG trong trình duyệt. Giới hạn bản chia sẻ là 1 MiB. Không lưu bí mật trong widget. Việc chia sẻ là thủ công, thay toàn bộ bố cục chung, không gồm PIN hay phân nhóm thiết bị.
- Khi nâng cấp từ bản cũ trên USB đã cài Dashboard và Admin, có thể lấy bản mới nhất một lần bằng SSH trong thư mục dự án với `git pull --ff-only && sudo python3 admin.py install "$(findmnt -no UUID /)"`. Không cần cài từng bản trung gian. Phiên bản Admin 1.1.5 và Dashboard LAN 2.1.0 có số phiên bản riêng.

### Dashboard và Admin 2.2.0 · Tài khoản đa thiết bị

Có thể nâng cấp một lần từ bản cũ trên TX3 đã cài LAN, Admin và Dashboard HTTPS. Sao lưu cấu hình trước khi nâng cấp. Trong thư mục dự án dùng `git pull --ff-only && sudo python3 admin.py install "$(findmnt -no UUID /)"`. Cài qua SSH lần đầu để cập nhật cả Admin và cấu hình systemd cấp chứng chỉ cho cổng mới. Nút cập nhật ứng dụng trong bản Admin cũ chỉ cập nhật mã ứng dụng.

1. Mở trang Admin HTTPS trên cổng 8445 bằng máy tính. Trong Tài khoản Dashboard, tạo tài khoản riêng với mật khẩu 8–128 ký tự. Chọn Chỉ xem, Theo kênh hoặc Tất cả. Bật riêng quyền camera và quyền sửa bố cục. Tất cả tài khoản đều xem được trạng thái thiết bị và số liệu Solar. Tất cả bao gồm cả cổng và thiết bị mới. Ưu tiên cấp theo kênh nếu chỉ cần điều khiển một số thiết bị. Khi đổi Gateway cần rà soát lại các quyền.
2. Đăng nhập tại https://192.168.115.225:8446/ nếu IP TX3 vẫn giữ nguyên. Dùng chứng chỉ Dashboard đã cấp. Với chứng chỉ nội bộ, đối chiếu dấu vân tay SHA-256 do trình cài đặt in ra trước khi tin cậy trên máy của mình. Phiên thường tối đa 8 giờ, tùy chọn ghi nhớ tối đa 30 ngày. Đăng xuất từ menu ☰. Admin có thể thu hồi từng phiên hoặc mọi phiên. Sửa tài khoản buộc đăng nhập lại. Xóa tài khoản chặn truy cập nhưng không dọn các tệp bố cục cũ.
3. Bố cục mặc định theo kích thước màn hình. Trong ☰ có Điện thoại, Máy tính bảng, Máy tính, Màn hình treo tường và tùy chọn nhận diện lại. Trên màn hình rộng từ 850 px có thể chọn một hồ sơ và mở bản xem trước để chỉnh. Bản xem trước vô hiệu hóa nút điều khiển. Tài khoản có quyền sửa tự lưu lên TX3. Chờ thông báo lưu thành công trước khi đóng. Thiết bị cùng tài khoản và hồ sơ kiểm tra phiên bản sau mỗi 20 giây khi trang đang hiển thị và không bận chỉnh sửa. Nếu xung đột, bản đã lưu trên máy chủ được giữ lại. Bố cục có cả ảnh và ghi chú nên giữ tổng dữ liệu dưới 1 MiB. Mã PIN, token, mật khẩu và thiết lập chuông cục bộ không đồng bộ.
4. Đường dẫn http://192.168.115.225:8080/dashboard vẫn dùng quyền IP, mật khẩu và bố cục riêng cho iPad cũ. Bố cục trình duyệt LAN không tự chuyển vào tài khoản mới. Các cổng 8443 và 8444 không đổi. Tài khoản Dashboard không cấp quyền quản trị hay thay thế ACL của các cổng cũ. Các tệp tài khoản, phiên và hồ sơ mới nằm trong thư mục trạng thái nvt. Chúng chưa được đưa vào tệp sao lưu Admin. Không sao chép tệp phiên sang máy khác.

#### Tùy chọn truy cập từ xa

Mặc định Dashboard mới chỉ nhận Host nội bộ. Chưa có tác nhân tunnel hay bản ghi DNS được tạo tự động. Nếu dùng Cloudflare Tunnel, tạo chính sách Cloudflare Access cho tên miền riêng, giới hạn người được phép và bật xác minh Access JWT trong cloudflared. Chỉ định tuyến tên miền Dashboard đến dịch vụ HTTPS của TX3 cổng 8446. Giữ Host bên ngoài trùng tên miền khai báo trong Admin. Cấu hình xác thực chứng chỉ gốc bằng CA phù hợp và tên máy chủ khớp chứng chỉ, dùng chứng chỉ riêng cho đường hầm nếu cần. Không bỏ kiểm tra TLS, không mở port trên router, không định tuyến đến cổng Admin, camera hoặc LAN cũ. Bỏ qua cache cho toàn bộ hostname. Thử bằng tài khoản chỉ xem trước. Xóa tên miền trong Admin để từ chối truy cập qua Host ngoài và tắt route trong Cloudflare. Xem https://developers.cloudflare.com/tunnel/reference/origin-parameters/ .

### NVT 2.3.0 · Cập nhật gộp cho TX3 đang chạy từ USB

Dùng cho TX3 đã cài Armbian, Dashboard LAN và Admin. Trên phiên SSH của TX3 chạy

```bash
cd ~/NVT-Home-Server && git pull --ff-only && sudo python3 update_tx3.py
```

Trình cập nhật xác minh USB gốc và UUID, sao lưu tệp ứng dụng, cấu hình, tài khoản, bố cục, lịch sử SQLite và các unit NVT trước khi cài. Không sao chép phiên đăng nhập Dashboard. Bản sao nằm trong thư mục riêng của root tại /root/nvt-pre-update-YYYYMMDD-HHMMSS, có SHA256SUMS. Tệp tar chứa mật khẩu, token và khóa riêng, không mã hóa. Giữ kín, chỉ sao chép sang nơi lưu trữ được bảo vệ. Không đưa tệp lên GitHub. Đây là bản sao ứng dụng, không chứa hệ điều hành, bootloader hoặc Android.

Dịch vụ NVT và Admin khởi động lại. Các bước tự động đang chờ sẽ dừng. Cài lúc không có kịch bản quan trọng đang chạy. Kết quả mong đợi là OK cho 8080, 8445 và 8446, sau đó NVT 2.3.0 OK. Nếu kiểm tra thất bại, giữ lại bản sao và kiểm tra `sudo systemctl status nvt nvt-admin --no-pager`. Trình cài không tự khôi phục toàn bộ hệ thống nếu kiểm tra cuối thất bại.

- Admin → Ngữ cảnh tự động → Điều kiện bổ sung và chuỗi hành động. Chọn tối đa 6 điều kiện trạng thái công tắc theo AND hoặc OR. Kiểm tra điều kiện lúc kích hoạt, bỏ qua nếu kênh điều kiện chưa sẵn sàng. Thêm tối đa 5 bước sau bước đầu, mỗi bước chờ 0–3600 giây. Tạm dừng, sửa, xóa ngữ cảnh hoặc khởi động lại Admin hủy bước chờ. Không tự chạy lại các lệnh đã gửi. Chỉ dùng cho công tắc phù hợp, không dùng làm bộ hẹn giờ an toàn.
- Dashboard → Cài đặt → Chỉnh trang hiện tại → + Widget → Ngữ cảnh nhanh. Tạo nút riêng trên bố cục, chọn tối đa 6 kênh. Bấm nút rồi xác nhận để gửi lệnh lần lượt. Giữ trang mở cho đến khi hoàn tất. Nút độc lập với lịch tự động của Admin. Lệnh đã gửi không được hoàn tác nếu bước sau lỗi.
- Widget Trung tâm thông báo hiển thị sự kiện TX3, cảnh báo MQTT, lỗi ghi lịch sử và dung lượng còn dưới 2 GiB. Đây là tiện ích trong Dashboard, không gửi thông báo đẩy.

### Lưu trữ và dự phòng

Chạy `sudo python3 storage_check.py` khi ít người xem camera. Đo đọc trực tiếp tuần tự và ngẫu nhiên 4 KiB ở độ sâu hàng đợi 1 trên ổ Armbian và eMMC nhận diện được. Máy có thể chậm tạm thời. Không ghi vào thiết bị được đo. Không suy luận tốc độ ghi hoặc tuổi thọ từ phép đo này.

Để tạo bản sao ứng dụng khi không nâng cấp, chạy `sudo python3 update_tx3.py --backup-only`. Tại thư mục bản sao, kiểm tra bằng `sudo sha256sum -c SHA256SUMS`. Để dự phòng hỏng thẻ hoặc TX3, giữ một bản ngoài thiết bị. Định kỳ tắt máy đúng cách, tháo thẻ sau khi máy đã tắt và dùng đầu đọc trên máy tính tạo ảnh toàn bộ ổ gồm cả /boot và phân vùng gốc. Thử phục hồi trên thẻ dự phòng cùng dung lượng thực hoặc lớn hơn và kiểm tra khởi động trên TX3 khi đã rút thẻ gốc. Không dùng ảnh Android để khôi phục NVT. Nếu thay box khác, kiểm tra tương thích boot, địa chỉ IP, chứng chỉ và quyền tệp trước khi khôi phục cấu hình.

### Widget BMS · Pin lưu trữ (TX3, độc lập Mika)

Cần BMS Monitor TX3 0.5.7 trở lên (không nạp lại ESP32). Cập nhật hai kho trên TX3 theo thứ tự:

```bash
cd ~/NVT-BMS-Monitor
git pull --ff-only && sudo python3 -I deploy_tx3.py
cd ~/NVT-Home-Server
git pull --ff-only
sudo python3 -I install_bms_widget.py --check
sudo python3 -I install_bms_widget.py
```

Bộ cài kiểm tra tương thích với `/opt/nvt/lan.py` đang chạy, cả UI3 nếu có, thêm đúng điểm tích hợp và tự hoàn tác mã nếu kiểm tra khởi động thất bại. Không dùng update_tx3.py để thay toàn bộ UI3; không sửa các tab, bố cục, tài khoản, camera hay MQ Solar cũ. Có thể phải sửa bộ cài nếu bản UI3 tại TX3 khác với các điểm tích hợp đã kiểm thử. Chạy lúc không có tác vụ tự động quan trọng đang chạy vì dịch vụ NVT sẽ khởi động lại.

Dashboard → Chỉnh trang hiện tại → + Widget → **BMS · Pin lưu trữ**. Kéo và tăng kích thước nếu cần để thấy toàn bộ SOC, điện áp, dòng/công suất, năng lượng và các pack. Chạm pack để xem nhiệt độ, Δ Cell và thời gian sử dụng. Widget tự tìm số pack, tên pack; lần tải sau tài khoản đang hoạt động sẽ lưu theo cơ chế bố cục hiện có. Có thể thêm vào tab Điện mặt trời cạnh MQ Solar. Không tự chèn vào bố cục của các tài khoản khác.

Luồng riêng: Dashboard HTTPS (tài khoản NVT) → NVT Home Server GET /api/bms → API đọc BMS Monitor qua loopback 127.0.0.1:8765. Token ngẫu nhiên hoặc có sẵn được giữ ở /etc/nvt-bms-monitor/widget.env (root 0600) và cấp qua systemd LoadCredential cho nvt.service. Không chuyển token ra trình duyệt, không cần mở cổng 8765 ra Internet. Tài khoản chỉ xem đọc được widget sau đăng nhập. Nếu Dashboard đã được cấu hình truy cập từ xa hợp lệ thì widget đi cùng Dashboard.

Lấy dữ liệu khi widget hiển thị khoảng mỗi 1 giây; các client dùng chung cache TX3, không gửi yêu cầu BLE mới. Khi mất liên lạc, không hiển thị số 0 giả. SOC tổng chỉ khi đủ pack, cùng nhóm song song đã xác nhận hoặc một pack. Nếu chưa xác nhận nhóm nhiều pack, vẫn xem từng pack nhưng không suy đoán SOC tổng. Đơn vị năng lượng là ước tính từ BMS; tốc độ thực phụ thuộc chu kỳ BLE và mạng.

Gỡ widget khỏi bố cục trước khi hoàn tác. Dùng `sudo python3 -I install_bms_widget.py --rollback`; giữ token đọc BMS để không ảnh hưởng các ứng dụng khác. Biện pháp kiểm thử giả lập không xác nhận phiên bản UI3 cài thực tế hoặc kết nối phần cứng.

### Dashboard admin · Lựa chọn tài khoản và sao chép bố cục

Dành cho TX3 đã cài UI3, `dashboard_views.py` và `admin_home.py`. Chỉ vá hai dịch vụ hiện có; không cài đè UI3, không sửa firmware ESP32 hoặc BMS Monitor.

```bash
cd ~/NVT-Home-Server
git pull --ff-only
sudo python3 -I admin_dashboard_options.py --check
sudo python3 -I admin_dashboard_options.py --yes
```

Chỉ chạy lệnh cài đặt sau khi kiểm tra tương thích thành công. Tham số `--yes` xác nhận cài đặt và khởi động lại dịch vụ, không cần nhập YES qua terminal. Dịch vụ NVT và Admin khởi động lại; nên thực hiện khi không có tác vụ tự động quan trọng đang chạy. Bộ cài tự hoàn tác mã nếu kiểm tra khởi động thất bại.

- Admin → Về Dashboard → **Tiếp tục Dashboard admin** (không nhập lại mật khẩu) hoặc **Đăng nhập tài khoản khác** (mở trang đăng nhập Dashboard, kết thúc phiên Dashboard hiện tại trên trình duyệt này).
- Dashboard admin → **Sao chép bố cục** ở thanh đầu trang → chọn loại màn hình → chọn tài khoản nguồn, ví dụ `nvthiem` → xác nhận. Chỉ tài khoản admin có chức năng này. Danh sách chỉ hiện tài khoản có bố cục đã lưu hợp lệ cho loại màn hình đã chọn.
- Sao chép tab và lưới widget sang hồ sơ admin riêng, giữ nguyên cài đặt, thời gian chờ, quyền và dữ liệu tài khoản nguồn. Lặp lại với từng loại màn hình nếu muốn đồng bộ cả bốn bố cục. Tránh thực hiện khi đang chỉnh sửa hoặc chờ lưu; các phiên bản bố cục khác nhau sẽ báo xung đột.
- Bản sao bố cục admin trước lần sao chép gần nhất được lưu bên TX3; không có nút hoàn tác bố cục trên giao diện ở bản này. Có thể hoàn tác **mã ứng dụng** bằng `sudo python3 -I admin_dashboard_options.py --rollback` nếu chưa áp dụng bản vá khác sau đó. Hoàn tác mã không hoàn tác dữ liệu bố cục đã sao chép.

Kiểm thử logic bằng `python3 -m unittest test_admin_dashboard_options -v` (cần aiohttp), cú pháp JavaScript bằng Node; chưa xác minh bản UI3 đang chạy trên TX3 thực tế. Nếu `--check` báo không tương thích, dừng tại đó và gửi lỗi để điều chỉnh bộ cài.
