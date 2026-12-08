"""Offline unit smoke tests. They do not compile OpenWrt."""
from pathlib import Path
import subprocess, sys, tempfile
root=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    base=t/'base'; base.write_text('CONFIG_TARGET_mediatek_mt7981=y\nCONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_other=y\nCONFIG_MTK_CHIP_MT7981=y\n')
    cfg=t/'config'
    def run(script,*args,ok=True):
        p=subprocess.run([sys.executable,str(root/script),*map(str,args)],capture_output=True,text=True)
        assert (p.returncode==0)==ok,(p.stdout,p.stderr)
    run('configure.py',base,root/'packages.txt',cfg)
    assert 'CONFIG_MTK_CHIP_MT7981=y' in cfg.read_text()
    run('check.py','config',cfg,root/'packages.txt')
    cfg.write_text(cfg.read_text().replace('CONFIG_PACKAGE_luci-app-fancontrol=y',''))
    run('check.py','config',cfg,root/'packages.txt',ok=False)
    pkgs=[p for p in (root/'packages.txt').read_text().splitlines() if p and not p.startswith('#')]
    versions={'luci-app-ssclash':'4.7.1-r1','kmod-amneziawg':'6.6.123~3.1.20261113.02-r1','amneziawg-tools':'3.1.20260812-r1','luci-proto-amneziawg':'3.1.1-r1','luci-app-fancontrol':'1.0-r1'}
    mf=t/'manifest'; mf.write_text(''.join(f'{p} - {versions.get(p,"1.0-r1")}\n' for p in pkgs))
    info=t/'packageinfo'; lock=t/'lock'; proof=t/'proof.json'
    native='Source-Makefile: package/luci-app-fancontrol/Makefile\nPackage: luci-app-fancontrol\nVersion: 1.0-r1\n'
    info.write_text(native); lock.write_text('src '+'a'*40+'\n')
    run('verify-fan-source.py',info,lock,proof)
    run('check.py','manifest',mf,root/'packages.txt',proof)
    run('check.py','manifest',mf,root/'packages.txt',ok=False)
    original=mf.read_text()
    for wrong in ('6.6.133.3.1.20261113.020-r1','6.6.133.3.1.20261113.02-r1'):
        mf.write_text(original.replace('6.6.123~3.1.20261113.02-r1',wrong))
        run('check.py','manifest',mf,root/'packages.txt',proof,ok=wrong.endswith('.02-r1'))
    mf.write_text(original.replace('luci-app-fancontrol - 1.0-r1','luci-app-fancontrol - 3.1.3-r1'))
    run('check.py','manifest',mf,root/'packages.txt',proof,ok=False)
    mf.write_text(original.replace('4.7.1-r1','4.7.10-r1'))
    run('check.py','manifest',mf,root/'packages.txt',proof,ok=False)
    info.write_text(native.replace('package/luci-app-fancontrol','package/custom/luci-app-fancontrol'))
    run('verify-fan-source.py',info,lock,proof,ok=False)
    info.write_text(native+native.replace('package/luci-app-fancontrol','package/other'))
    run('verify-fan-source.py',info,lock,proof,ok=False)
    info.write_text(native); lock.write_text('src bad\n')
    run('verify-fan-source.py',info,lock,proof,ok=False)
    # Native package follows the base source version, not a hardcoded release.
    lock.write_text('src '+'a'*40+'\n'); info.write_text(native.replace('1.0-r1','1.1-r2'))
    run('verify-fan-source.py',info,lock,proof)
    mf.write_text(original.replace('luci-app-fancontrol - 1.0-r1','luci-app-fancontrol - 1.1-r2'))
    run('check.py','manifest',mf,root/'packages.txt',proof)
    # Exercise exact recursion messages from the failed run, using feed links.
    src=t/'src'; src.mkdir()
    feed=t/'feed'; feed.mkdir()
    (feed/'Makefile').write_text('# test recipe')
    links=src/'package/feeds/packages'; links.mkdir(parents=True)
    recipe=links/'dnsdist'; recipe.symlink_to(feed, target_is_directory=True)
    klog=t/'kconfig.log'
    klog.write_text('tmp/.config-package.in:102568:error: recursive dependency detected!\n'
                    'tmp/.config-package.in:102568:\tsymbol PACKAGE_dnsdist depends on PACKAGE_dnsdist\n'
                    'For a resolution refer to Documentation/kbuild/kconfig-language.rst\n')
    meta=t/'kconfig.info'; meta.write_text('Source-Makefile: package/feeds/packages/dnsdist/Makefile\nPackage: dnsdist\nPackage: dnsdist-full\n')
    active=t/'active'; active.write_text('CONFIG_PACKAGE_dnsdist-full=m\n')
    backup=t/'quarantine'
    def resolve(ok):
        proc=subprocess.run([sys.executable,str(root/'resolve-kconfig.py'),str(klog),str(meta),str(active),str(root/'packages.txt'),str(backup)],cwd=src,capture_output=True,text=True)
        assert (proc.returncode==0)==ok,(proc.stdout,proc.stderr)
    resolve(False)
    assert recipe.is_symlink()
    active.write_text('# CONFIG_PACKAGE_dnsdist-full is not set\n')
    klog.write_text(klog.read_text().replace('PACKAGE_dnsdist depends on PACKAGE_dnsdist','PACKAGE_dnsdist depends on PACKAGE_other'))
    resolve(False)
    assert recipe.is_symlink()
    klog.write_text(klog.read_text().replace('PACKAGE_dnsdist depends on PACKAGE_other','PACKAGE_dnsdist depends on PACKAGE_dnsdist'))
    resolve(True)
    assert not recipe.is_symlink() and (feed/'Makefile').is_file()
    assert (backup/'package/feeds/packages/dnsdist').is_symlink()
    # Confirm profile and image checks fail closed for NAND and other boards.
    import io, json, tarfile
    mk=t/'filogic.mk'; dts=t/'board.dts'
    mk.write_text('define Device/huasifei_wh3000-pro\n IMAGE/sysupgrade.bin := sysupgrade-tar | append-metadata\nendef\n')
    dts.write_text('compatible = "huasifei,wh3000-pro"; pinctrl = <&emmc_45>;')
    run('check-device.py',mk,dts)
    dts.write_text('compatible = "huasifei,wh3000-pro-nand";')
    run('check-device.py',mk,dts,ok=False)
    image=t/'image.bin'; meta=t/'meta.json'
    with tarfile.open(image,'w') as archive:
        for name in ('kernel','root'):
            entry=tarfile.TarInfo('sysupgrade-huasifei_wh3000-pro/'+name); entry.size=3
            archive.addfile(entry,io.BytesIO(b'abc'))
    meta.write_text(json.dumps({'supported_devices':['huasifei,wh3000-pro'],'version':{'target':'mediatek/filogic'}}))
    run('check-image.py',image,meta)
    meta.write_text(json.dumps({'supported_devices':['huasifei,wh3000-pro-nand'],'version':{'target':'mediatek/filogic'}}))
    run('check-image.py',image,meta,ok=False)
print('Offline smoke tests passed (no actual upstream build).')

# Reference selection and merge tests.
from baseline import candidates, status_manifest, FAMILIES
prefix=FAMILIES['usb']+'/'
valid=prefix+'immortalwrt-mediatek-filogic-huasifei_wh3000-pro-squashfs-sysupgrade.bin'
assert candidates([valid,valid.replace('-pro-','-pro-nand-'),valid.replace('wh3000-pro','wh3000'),valid.replace(prefix,FAMILIES['home']+'/')],'usb')==[valid]
s='\n\n'.join('Package: '+p+'\nVersion: 1.0\nStatus: install ok installed' for p in ['kernel','base-files','luci-app-fancontrol','kmod-mt_wifi'])
assert len(status_manifest(s))==4
try:
    status_manifest(s.replace('kmod-mt_wifi','kmod-mt7915e'))
    raise AssertionError('open driver must fail')
except ValueError: pass
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    ref=t/'ref'; ref.write_text('kernel - 6.6.1\nbase-files - 1\nfoo - 2\nlibxyz123 - 1\n')
    info=t/'info'; info.write_text('Package: base-files\nPackage: foo\nPackage: bar\n')
    must=t/'must'; must.write_text('bar\n'); exc=t/'exc'; exc.write_text('')
    req=t/'req'; report=t/'report'; new=t/'new'
    def run_merge(*args,ok=True):
        p=subprocess.run([sys.executable,str(root/'merge-reference.py'),*map(str,args)],capture_output=True,text=True)
        assert (p.returncode==0)==ok,(p.stdout,p.stderr)
    run_merge('merge',ref,info,must,exc,req,report)
    assert set(req.read_text().split())=={'base-files','foo','bar'}
    new.write_text('kernel - 6.6.2\nbase-files - 2\nfoo - 3\nbar - 1\n')
    run_merge('compare',ref,new,exc,report,ok=False)
    exc.write_text('libxyz123\n'); run_merge('compare',ref,new,exc,report)
    exc.write_text('bar\n'); run_merge('merge',ref,info,must,exc,req,report,ok=False)
print('Reference selection and inventory tests passed.')
