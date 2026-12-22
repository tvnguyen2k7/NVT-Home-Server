import struct,zlib,hashlib,zipfile,pathlib
import tempfile
p=pathlib.Path(tempfile.mkdtemp(prefix='nvt-usb-'))
(p/'kiem-tra.cmd').write_text('@echo off\nsetlocal\npowershell.exe -NoProfile -Command "$ErrorActionPreference=\'Stop\'; try { $found=0; foreach($v in Get-Volume){if(!$v.DriveLetter -or $v.FileSystem -notin \'FAT\',\'FAT32\'){continue}; $r=$v.DriveLetter+\':/\'; if(!(Test-Path ($r+\'extlinux/extlinux.conf\'))){continue}; $found++; $p=Get-Partition -DriveLetter $v.DriveLetter; $d=Get-Disk -Number $p.DiskNumber; Write-Host \'BOOT\' $r \'Disk\' $d.Number $d.BusType ([math]::Round($d.Size/1GB,2)) \'GiB\'; $parts=@(Get-Partition -DiskNumber $d.Number); $parts | Format-Table PartitionNumber,DriveLetter,Type,Size; if($d.IsBoot -or $d.IsSystem -or $d.Size -lt 27GB -or $d.Size -gt 32GB -or $p.PartitionNumber -ne 1 -or $parts.Count -ne 2 -or $d.BusType -ne \'USB\'){throw \'Kiem tra lai phan vung va dau doc USB\'}; foreach($f in \'Image\',\'uInitrd\',\'dtb/amlogic/meson-gxl-s905w-tx3-mini.dtb\',\'aml_autoscript\',\'s905_autoscript\',\'u-boot.ext\',\'u-boot-s905x-s912\'){if((Get-Item -LiteralPath ($r+$f)).Length -lt 64){throw $f}}; foreach($f in \'boot_android\',\'aml_sdc_burn.ini\',\'recovery.img\',\'aml_autoscript.original\'){if(Test-Path ($r+$f)){throw (\'Can kiem tra \'+$f)}}; $c=Get-Content ($r+\'extlinux/extlinux.conf\') -Raw; Write-Host $c; if(!$c.Contains(\'/dtb/amlogic/meson-gxl-s905w-tx3-mini.dtb\') -or !$c.Contains(\'root=UUID=bd27bc1d-bd4e-4684-bee9-c3a6c03f6d16\')){throw \'Sai DTB hoac UUID\'}; foreach($f in \'u-boot.ext\',\'u-boot-s905x-s912\'){if((Get-FileHash ($r+$f)).Hash -ne \'207CDBE16145BEA4602D62CDE4C5E1083F30C5742BEEF714BEC259D15C94545C\'){throw \'Sai U-Boot\'}}; if(![Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($r+\'aml_autoscript\')).Contains(\'saveenv\')){throw \'Khong phai aml_autoscript goc\'}}; if($found -ne 1){throw \'Khong tim thay duy nhat mot the BOOT\'}; Write-Host \'OK - Da kiem tra BOOT. Chua ghi gi len the.\' -ForegroundColor Green } catch { Write-Host \'DUNG LAI:\' $_.Exception.Message -ForegroundColor Yellow }"\npause\n',encoding='utf-8')
(p/'HUONG-DAN.txt').write_text('NVT Home Server | TX3 Mini P281 | Thử qua đầu đọc USB\nChỉ dùng cho thẻ đã chuẩn bị trong dự án này. Không cài vào eMMC.\n1. Giải nén trên máy Windows. Chạy kiem-tra.cmd. Lệnh chỉ đọc. Nếu DUNG LAI, gửi ảnh, không sửa thẻ.\n2. Khi OK, dùng ổ BOOT mà công cụ báo. Sao lưu aml_autoscript gốc lên máy tính. Bật hiển thị phần mở rộng tên tệp. Đổi tên tệp gốc trên thẻ thành aml_autoscript.original.\n3. Chép duy nhất tệp aml_autoscript trong gói vào gốc BOOT. Không chép cả thư mục. Không thay s905_autoscript hay u-boot.ext.\n4. Eject. Tắt nguồn TX3. Khe microSD để trống. Dùng đầu đọc USB chứa chính thẻ này, rút các ổ USB khác. Kết nối HDMI. Giữ nút Reset khi cấp nguồn, thả khi hiện logo đầu tiên. Nếu vào Recovery, không chọn Wipe hay Update. Chọn Power off. Có thể thử cổng USB khác khi đã tắt.\n5. Nếu thấy Armbian, để máy hoàn tất khởi động. Không chạy lệnh cài vào bộ nhớ trong. Ghi nhận uname -m, findmnt / và lsblk. Chụp màn hình.\n6. Sau khi tắt hẳn, tháo đầu đọc để thử lại Android. Muốn trả thẻ về trạng thái ban đầu, đưa tệp thử ra khỏi thẻ rồi đổi tên aml_autoscript.original về aml_autoscript. Bản gốc có saveenv nên không dùng nó để thử một lần.\nTệp thử chỉ nạp u-boot.ext từ usb 0 và chuyển quyền điều khiển. Không có lệnh lưu ENV. Tệp vẫn ở trên thẻ sau mỗi lần dùng. Đây không phải bảo đảm về hành vi của firmware, U-Boot tiếp theo hay Linux. Sao lưu dữ liệu quan trọng trước khi thử. Chưa kiểm chứng trên máy thật.\n',encoding='utf-8')

script=b'echo NVT TX3 USB test\nif fatload usb 0 0x1000000 u-boot.ext; then go 0x1000000; fi;\n'
data=struct.pack('>II',len(script),0)+script
head=struct.pack('>7I4B32s',0x27051956,0,0,len(data),0,0,zlib.crc32(data),5,2,6,0,b'NVT TX3 USB test')
blob=head[:4]+struct.pack('>I',zlib.crc32(head))+head[8:]+data
(p/'aml_autoscript').write_bytes(blob)
(p/'source.cmd.txt').write_bytes(script)
f=p/'kiem-tra.cmd'
f.write_bytes(f.read_text(encoding='ascii').replace('\n','\r\n').encode('ascii'))
dest='NVT-TX3-USB-Test.zip'
with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
 for f in p.iterdir():z.write(f,f.name)
with zipfile.ZipFile(dest) as z:
 assert not z.testzip()
 b=z.read('aml_autoscript')
 assert zlib.crc32(b[:4]+bytes(4)+b[8:64])==int.from_bytes(b[4:8],'big')
 assert zlib.crc32(b[64:])==int.from_bytes(b[24:28],'big')
 assert len(b)-72==int.from_bytes(b[64:68],'big') and b[72:]==script and b'saveenv' not in b
 print(z.namelist(),hashlib.sha256(b).hexdigest())
