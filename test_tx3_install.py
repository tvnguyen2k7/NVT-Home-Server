import unittest
from unittest.mock import patch
import tempfile
from pathlib import Path
import struct
import tx3_install_emmc as x


class Migration(unittest.TestCase):
    def test_table(self):
        first=bytes(range(223))*2+bytes(66)
        new=x.sector(first)
        self.assertEqual(new[:446],first[:446])
        self.assertEqual(new[478:],bytes(32)+b'\x55\xaa')
        self.assertEqual(len(new),512)
        self.assertEqual(struct.unpack_from('<II',new,454),(4194304,1048576))
        self.assertEqual(struct.unpack_from('<II',new,470),(5242880,24969216))
        self.assertLess(x.t.OFFSET+x.t.SIZE,4194304*512)
        for bad in [first[:511],new,bytes(450)+b'X'+bytes(61)]:
            with self.assertRaises(SystemExit):
                x.sector(bad)

    def test_uuid(self):
        source=f'UUID={x.ROOT} / ext4 defaults 0 1\nUUID=4891-EF1F /boot vfat defaults 0 2\ntmpfs /tmp tmpfs defaults 0 0'
        result=x.fstab(source,'newroot','newboot')
        self.assertNotIn(x.ROOT,result)
        self.assertIn('UUID=newboot /boot',result)
        self.assertIn('UUID=newroot / ext4',result)
        for bad in [source.replace('4891','1111'),source+'\n/dev/foo /var ext4 ro',source.splitlines()[0]]:
            with self.assertRaises(SystemExit):
                x.fstab(bad,'r','b')

    def test_disk_changed(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(x,'run') as run:
            disk=Path(tmp)/'disk'
            disk.write_bytes(bytes(512))
            with patch.object(x,'DISK',disk), self.assertRaises(SystemExit):
                x.partition(b'env',bytes(512))
            run.assert_not_called()
            self.assertEqual(disk.read_bytes(),bytes(512))

    def test_partition_dry_fixture(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(x,'run') as run,patch.object(x,'validate_part'),patch.object(x.t,'OFFSET',1024),patch.object(x.t,'SIZE',3):
            disk=Path(tmp)/'disk'
            disk.write_bytes(bytes(1024)+b'env')
            with patch.object(x,'DISK',disk):
                x.partition(b'env',bytes(512))
            self.assertEqual(disk.read_bytes()[512:],bytes(512)+b'env')
            self.assertEqual(run.call_args_list[2].args[-1],x.PART[0])
            self.assertEqual(run.call_args_list[3].args[-1],x.PART[1])
