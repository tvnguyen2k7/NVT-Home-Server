import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch
import tx3_emmc as t


class BootOrder(unittest.TestCase):
    def test_images(self):
        for a,b in [(t.usb.NEW,t.TARGET),(t.TARGET,t.usb.NEW)]:
            data=t.script(a,b)
            self.assertEqual(zlib.crc32(data[:4]+bytes(4)+data[8:64]),int.from_bytes(data[4:8],'big'))
            self.assertEqual(zlib.crc32(data[64:]),int.from_bytes(data[24:28],'big'))
            self.assertEqual(len(data)-72,int.from_bytes(data[64:68],'big'))
            self.assertIn(("setenv bootcmd '"+b+"'").encode(),data)
            self.assertEqual(data.count(b'saveenv'),1)
        self.assertLess(t.TARGET.index('nvtboot.bin'),t.TARGET.index('nvtmmc.bin'))
        self.assertLess(t.OFFSET+t.SIZE,2048*t.M)
        with self.assertRaises(SystemExit):
            t.script('unexpected',t.TARGET)

    def test_verify(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(t,'BOOT',Path(folder)), patch.object(t.usb,'BOOT',Path(folder)), patch.object(t,'hardware') as hw, patch.object(t.os,'sync'), patch.object(t.os,'umask'):
            path=Path(folder)/'aml_autoscript'
            path.write_bytes(t.script(t.usb.NEW,t.TARGET))
            (Path(folder)/'nvt-test.bin').write_bytes(b'rescue')
            hw.return_value=(b'',t.usb.NEW)
            with self.assertRaises(SystemExit):
                t.main('verify')
            self.assertEqual(path.read_bytes(),t.script(t.usb.NEW,t.TARGET))
            hw.return_value=(b'',t.TARGET)
            t.main('verify')
            self.assertEqual(path.read_bytes(),b'rescue')
            path.write_bytes(b'unknown')
            with self.assertRaises(SystemExit):
                t.main('verify')
            self.assertEqual(path.read_bytes(),b'unknown')

    def test_update_guard(self):
        import install
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        def path(name,*args):
            p=MagicMock()
            p.is_symlink.return_value=False
            p.stat.return_value=SimpleNamespace(st_uid=0,st_mode=0o600)
            p.read_text.return_value={'/sys/block/mmcblk1/device/type':'MMC',
                '/sys/block/mmcblk1/device/name':'RS016G',
                '/etc/nvt-tx3-emmc.json':'{"root":"R","boot":"B"}'}.get(name,'')
            p.read_bytes.return_value=b'oranth,tx3-mini'
            return p
        boot='/dev/mmcblk1p1'
        def output(*args):
            if args[0]=='dpkg': return 'arm64'
            if args[0]=='lsblk': return 'R' if 'UUID' in args else 'mmcblk1'
            if 'UUID' in args: return 'B'
            return boot if args[-1]=='/boot' else '/dev/mmcblk1p2'
        with patch.object(install,'Path',path),patch.object(install,'output',output),patch.object(install,'HOME',MagicMock()),patch.object(install.platform,'machine',return_value='aarch64'),patch.object(install.shutil,'disk_usage',return_value=SimpleNamespace(free=2**32)):
            install.check('R')
            with self.assertRaises(SystemExit):
                install.check('wrong')
            boot='/dev/sda1'
            with self.assertRaises(SystemExit):
                install.check('R')
