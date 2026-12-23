"""TX3 phase 1: validate layout, back up, stage USB-first / MMC1 fallback.
No raw block device is ever opened for writing by this program.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path
import tx3_multiboot as usb
from tx3_env_backup import check, save, decode, OFFSET, SIZE, ROOT

M = 1024**2
DISK = Path('/dev/mmcblk1')
SYS = Path('/sys/block/mmcblk1')
BOOT = Path('/boot')
TARGET = usb.NEW.removesuffix(usb.OLD) + 'if fatload mmc 1 0x1000000 nvtmmc.bin; then go 0x1000000; fi; run storeboot'
TESTBOOT = 'if fatload usb 0 0x1000000 u-boot.ext; then go 0x1000000; fi;'


def script(before, after):
    check((before, after) in [(usb.NEW,TARGET),(TARGET,usb.NEW)], 'invalid transition')
    return usb.image('echo NVT TX3 boot order\n'
                     f'if test "${{bootcmd}}" = "{before}"; then\n'
                     f"if setenv bootcmd '{after}'; then\n"
                     'if saveenv; then echo NVT saved; else echo NVT save failed; fi;\n'
                     'fi;\nfi;\n' + TESTBOOT + '\n')


def hardware():
    check(os.geteuid()==0, 'sudo required')
    for mount, uuid, src in [('/',ROOT,'/dev/sda2'),('/boot','4891-EF1F','/dev/sda1')]:
        for key, value in [('UUID',uuid),('SOURCE',src)]:
            check(usb.cmd('findmnt','-no',key,'-M',mount)==value, mount+' '+key)
    check(usb.cmd('findmnt','-no','SOURCE','-T','/root')=='/dev/sda2' and
          usb.cmd('lsblk','-dnro','TRAN','/dev/sda')=='usb', 'USB root')
    check(b'oranth,tx3-mini' in Path('/proc/device-tree/compatible').read_bytes() and
          (SYS/'device/name').read_text().strip()=='RS016G' and
          (SYS/'device/type').read_text().strip()=='MMC' and
          int((SYS/'size').read_text())==30212096 and
          int((SYS/'queue/logical_block_size').read_text())==512, 'board or eMMC')
    for name in ['nvtboot.bin','u-boot.ext']:
        check(usb.sha((BOOT/name).read_bytes())==usb.LOADER,name)
    check(usb.sha((BOOT/'nvt-test.bin').read_bytes())==usb.TEST,'USB rescue')
    conf=(BOOT/'extlinux/extlinux.conf').read_text()
    check(conf.count('root=')==1 and 'root=UUID='+ROOT in conf and
          'meson-gxl-s905w-tx3-mini.dtb' in conf,'extlinux')
    with DISK.open('rb') as f:
        raw=os.pread(f.fileno(),SIZE,OFFSET)
    value=decode(raw)[b'bootcmd']
    check(value in (usb.NEW.encode(),TARGET.encode()),'unexpected bootcmd')
    print('Saved order:', 'USB > MMC1 > storeboot' if value==TARGET.encode() else 'USB > storeboot')
    return raw,value.decode()


def preflight():
    check(not list(SYS.glob('mmcblk1p*')) and not list((SYS/'holders').iterdir()),'eMMC busy or partitioned')
    check(shutil.disk_usage('/root').free>2*1024**3,'USB space')
    for name in ('rsync','mkfs.vfat','mkfs.ext4','blkid','blockdev','udevadm'):
        check(shutil.which(name),name)
    with DISK.open('rb') as f:
        prefix=f.read(4*M)
    check(len(prefix)==4*M and prefix[512:520]!=b'EFI PART','unexpected GPT')
    print('Sector 0 signature:',prefix[510:512].hex(),'| entries nonzero:',any(prefix[446:510]))
    print('Prefix SHA256:',usb.sha(prefix))
    for line in Path('/etc/fstab').read_text().splitlines():
        fields=line.split()
        if fields and not line.lstrip().startswith('#'):
            check(len(fields)>=3,'fstab syntax')
            print('fstab:',fields[1],fields[2],'USB UUID' if fields[0] in
                  ['UUID='+ROOT,'UUID=4891-EF1F'] else 'other')
    text=(BOOT/'emmc_autoscript').read_bytes()[72:]
    check(b'fatload mmc 1 0x1000000 u-boot.emmc' in text,'wrong MMC index')
    print('Proposed MiB: reserved 0..2048, FAT 2048..2560, ext4 2560..14752')
    print('Environment at',OFFSET//M,'MiB inside reserved area')
    return prefix


def stage(raw,prefix):
    import update_tx3
    folder=save(raw,'/root')
    p=folder/'prefix-4MiB.bin'
    p.write_bytes(prefix)
    archive=update_tx3.snapshot(folder/'app')
    os.sync()
    check(p.read_bytes()==prefix,'prefix backup')
    print('Private NVT snapshot:',archive)
    with DISK.open('rb') as f:
        check(os.pread(f.fileno(),SIZE,OFFSET)==raw,'environment changed')
    current=(BOOT/'aml_autoscript').read_bytes()
    check(current in (usb.activation(),(BOOT/'nvt-test.bin').read_bytes(),script(usb.NEW,TARGET)),
          'unknown recovery')
    usb.put('nvtback.bin',script(TARGET,usb.NEW))
    usb.put('aml_autoscript',script(usb.NEW,TARGET),(current,))
    print('READY FOR RESET | USB staged | Android intact')


def main(mode):
    os.umask(0o077)
    raw,value=hardware()
    if mode=='verify':
        check(value==TARGET,'new order not saved; keep USB attached')
        rescue=(BOOT/'nvt-test.bin').read_bytes()
        usb.put('aml_autoscript',rescue,(script(usb.NEW,TARGET),))
        print('BOOT ORDER VERIFIED | USB rescue restored | MMC boot untested')
        return
    check(value==usb.NEW,'already staged; use verify')
    prefix=preflight()
    if mode=='prepare':
        stage(raw,prefix)


if __name__=='__main__':
    check(sys.argv[1:] in (['check'],['prepare'],['verify']),'check | prepare | verify')
    main(sys.argv[1])
