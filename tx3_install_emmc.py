"""One TX3 Mini only. Explicit install mode replaces Android; never reboot."""
import os, sys, json, struct, subprocess, shutil, tempfile, fcntl
from pathlib import Path
from contextlib import contextmanager
import tx3_emmc as t
from tx3_emmc import BOOT, DISK, SYS, M, ROOT, check, usb

LAYOUT = [(2048*2048,512*2048,12),(2560*2048,30212096-2560*2048,131)]
PART = [Path(str(DISK)+'p'+str(i)) for i in (1,2)]
UNITS = ['nvt-admin','nvt-dashboard','nvt-camera','nvt','nvt-wifi','mosquitto']
FLAGS = ['rsync','-aHAXx','--numeric-ids']
SKIP = ['--exclude=/home/nvt/backup-android','--exclude=/root/tx3-stage-*',
        '--exclude=/root/tx3-env-*','--exclude=/root/nvt-pre-update-*',
        '--exclude=/lost+found','--exclude=/var/lib/systemd/random-seed'] + [
        '--exclude=/'+d+'/*' for d in ('mnt','media','tmp','run','dev','sys','proc','boot','var/log','var/log.hdd')]
run=lambda *args: subprocess.run(args,check=True,stdin=subprocess.DEVNULL)
out=usb.cmd


def sector(old):
    check(len(old)==512 and old[446:]==bytes(66),'sector 0 not blank in partition area')
    entries=b''.join(struct.pack('<B3sB3sII',0,b'\xfe\xff\xff',kind,b'\xfe\xff\xff',start,length)
                     for start,length,kind in LAYOUT)
    return old[:446]+entries+bytes(32)+b'\x55\xaa'


def fstab(text,root,boot):
    lines=[]
    seen=[]
    for line in text.splitlines():
        f=line.split()
        if f and not line.lstrip().startswith('#'):
            check(len(f)>=4 and f[1] in ('/','/boot','/tmp'),'unexpected mount')
            if f[1]=='/tmp':
                check(f[2]=='tmpfs','unexpected tmp')
            else:
                old,new,fs=(ROOT,root,'ext4') if f[1]=='/' else ('4891-EF1F',boot,'vfat')
                check(f[0]=='UUID='+old and f[2]==fs,'unexpected source UUID')
                line=line.replace('UUID='+old,'UUID='+new,1)
                seen.append(f[1])
        lines.append(line)
    check(sorted(seen)==['/','/boot'],'missing mount')
    return '\n'.join(lines)+'\n'


def guard():
    raw,value=t.hardware()
    check(value==t.TARGET and usb.sha((BOOT/'aml_autoscript').read_bytes())==usb.TEST,'run verify first')
    prefix=t.preflight()
    sector(prefix[:512])
    check(any(p.read_bytes()==prefix for p in Path('/root').glob('tx3-env-*/prefix-4MiB.bin')),'prefix changed')
    check(out('blockdev','--getro',DISK)=='0' and not out('lsblk','-ndo','MOUNTPOINTS',DISK),'disk busy')
    check(not Path('/etc/nvt-tx3-emmc.json').exists(),'unexpected migration marker')
    check(not list(Path('/sys/block').glob('sd[b-z]')),'remove extra USB disks')
    fstab(Path('/etc/fstab').read_text(),'ROOT','BOOT')
    for p in ['Image','uInitrd','dtb/amlogic/meson-gxl-s905w-tx3-mini.dtb']:
        check((BOOT/p).stat().st_size>1024,p)
    for tool in ('mount','umount','systemctl','fsck.ext4','fsck.fat','cmp'):
        check(shutil.which(tool),tool)
    check(shutil.disk_usage('/root').free>5*1024*M,'USB needs 5 GiB free')
    return raw,prefix


def validate_part(i):
    p=PART[i]
    d=SYS/p.name
    start,length,_=LAYOUT[i]
    check(int((d/'start').read_text())==start and int((d/'size').read_text())==length and
          p.is_block_device() and Path('/sys/class/block',p.name).resolve()==d.resolve() and
          out('lsblk','-ndo','PKNAME',p)==DISK.name and not list((d/'holders').iterdir())
          and not out('lsblk','-ndo','MOUNTPOINTS',p),'partition mismatch or busy')


def partition(raw,prefix):
    new=sector(prefix[:512])
    fd=os.open(DISK,os.O_RDWR|os.O_EXCL)
    try:
        check(os.pread(fd,len(prefix),0)==prefix and os.pread(fd,t.SIZE,t.OFFSET)==raw,'layout changed')
        check(os.pwrite(fd,new,0)==512,'sector write')
        os.fsync(fd)
    finally:
        os.close(fd)
    run('blockdev','--rereadpt',DISK)
    run('udevadm','settle')
    for i in range(2):
        validate_part(i)
    run('mkfs.vfat','-F','32','-n','BOOT_EMMC',PART[0])
    validate_part(1)
    run('mkfs.ext4','-F','-E','nodiscard','-m','1','-L','ROOT_EMMC',PART[1])
    run('udevadm','settle')
    return new+prefix[512:]


@contextmanager
def mounted(i,folder):
    validate_part(i)
    run('mount',PART[i],folder)
    try:
        check(out('findmnt','-no','SOURCE','-M',folder)==str(PART[i]),'mount failed')
        yield
    finally:
        run('umount',folder)


def snapshot(stage):
    active=[u for u in UNITS if subprocess.call(['systemctl','is-active','--quiet',u])==0]
    check('nvt' in active,'NVT not running')
    print('Creating private staging copy on USB')
    run(*FLAGS,*SKIP,'/',str(stage)+'/')
    try:
        run('systemctl','stop',*active)
        check(stage.parent==Path('/root') and stage.name.startswith('tx3-stage-') and not stage.is_symlink(),'unsafe staging')
        run(*FLAGS,*SKIP,'--delete','/',str(stage)+'/')
        for p in ('opt/nvt/nvt.json','opt/nvt/admin.auth','var/lib/private/nvt','etc/fstab','sbin/init'):
            check((stage/p).exists(),'staging missing '+p)
        check(not (stage/'etc/fstab').is_symlink() and (stage/'etc').resolve()==stage/'etc','unsafe fstab')
        check(not (stage/'home/nvt/backup-android').exists(),'backup included')
    finally:
        run('systemctl','start',*active)


def install():
    raw,prefix=guard()
    folder=t.save(raw,'/root')
    (folder/'prefix-4MiB.bin').write_bytes(prefix)
    os.sync()
    check((folder/'prefix-4MiB.bin').read_bytes()==prefix,'prefix backup')
    stage=Path(tempfile.mkdtemp(prefix='tx3-stage-',dir='/root'))
    dest=Path(tempfile.mkdtemp(prefix='tx3-target-',dir='/run'))
    try:
        snapshot(stage)
        check(int(out('du','-sx','-B1',stage).split()[0])<8*1024*M,'root too large')
        check(guard()==(raw,prefix),'device changed')
        print('Replacing Android on /dev/mmcblk1')
        expected=partition(raw,prefix)
        boot,root=[out('blkid','-p','-s','UUID','-o','value',p) for p in PART]
        check(boot and root and len({boot,root,ROOT,'4891-EF1F'})==4,'UUID collision')
        table=stage/'etc/fstab'
        table.write_text(fstab(table.read_text(),root,boot))
        marker=stage/'etc/nvt-tx3-emmc.json'
        with marker.open('x') as f:
            json.dump(dict(root=root,boot=boot),f)
        with mounted(1,dest):
            print('Copying Linux + NVT')
            run(*FLAGS,str(stage)+'/',str(dest)+'/')
            os.sync()
        with mounted(1,dest):
            print('Comparing files')
            check(not out(*FLAGS,'-nci',str(stage)+'/',str(dest)+'/'),'root verification failed')
        run('fsck.ext4','-fn',PART[1])
        with mounted(0,dest):
            for item in ('Image','uInitrd','dtb','extlinux','boot.bmp'):
                src=BOOT/item
                if src.is_dir():
                    shutil.copytree(src,dest/item,copy_function=shutil.copyfile)
                elif src.exists():
                    shutil.copyfile(src,dest/item)
            cfg=dest/'extlinux/extlinux.conf'
            text=cfg.read_text().replace('root=UUID='+ROOT,'root=UUID='+root)
            check('root=UUID='+root in text,'wrong extlinux')
            cfg.write_text(text)
            shutil.copyfile(BOOT/'u-boot.ext',dest/'u-boot.emmc')
        with mounted(0,dest):
            for item in ('Image','uInitrd','dtb/amlogic/meson-gxl-s905w-tx3-mini.dtb'):
                run('cmp',BOOT/item,dest/item)
            check((dest/'extlinux/extlinux.conf').read_text()==text,'boot config')
            with DISK.open('rb') as f:
                check(f.read(len(expected))==expected and os.pread(f.fileno(),t.SIZE,t.OFFSET)==raw,'prefix changed')
            check(usb.sha((dest/'u-boot.emmc').read_bytes())==usb.LOADER,'loader')
            shutil.copyfile(dest/'u-boot.emmc',dest/'nvtmmc.bin')
            os.sync()
            check(usb.sha((dest/'nvtmmc.bin').read_bytes())==usb.LOADER,'MMC loader')
        run('fsck.fat','-n',PART[0])
        print('COPY VERIFIED | root UUID',root,'| boot UUID',boot,'| boot untested')
    finally:
        if not dest.is_mount():
            dest.rmdir()
        shutil.rmtree(stage)


if __name__=='__main__':
    os.umask(0o077)
    check(os.geteuid()==0,'sudo required')
    print('TX3 eMMC installer | keep USB connected')
    lock=open('/run/nvt-tx3-migration.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if sys.argv[1:]==['--install-tx3']:
        install()
    elif not sys.argv[1:]:
        guard()
        print('Preflight passed. No partition changes.')
    else:
        raise SystemExit('No arguments for check, --install-tx3 for installation')
