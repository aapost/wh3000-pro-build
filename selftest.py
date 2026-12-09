"""Offline unit smoke tests. They do not compile OpenWrt."""
from pathlib import Path
import subprocess, sys, tempfile, runpy, io, contextlib

def local_test(script,*args,ok=True):
    old=sys.argv
    sys.argv=[str(root/script),*map(str,args)]
    captured=io.StringIO()
    try:
        with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
            try:
                runpy.run_path(str(root/script),run_name="__main__")
                success=True
            except SystemExit as exc:
                success=exc.code in (0,None)
                if not success: captured.write(str(exc.code))
    finally:
        sys.argv=old
    assert success==ok,(script,captured.getvalue())
root=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    base=t/'base'; base.write_text('CONFIG_TARGET_mediatek_mt7981=y\nCONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_other=y\nCONFIG_MTK_CHIP_MT7981=y\n')
    cfg=t/'config'
    def run(script,*args,ok=True):
        local_test(script,*args,ok=ok)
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
        local_test('merge-reference.py',*args,ok=ok)
    run_merge('merge',ref,info,must,exc,req,report)
    assert set(req.read_text().split())=={'base-files','foo','bar'}
    new.write_text('kernel - 6.6.2\nbase-files - 2\nfoo - 3\nbar - 1\n')
    run_merge('compare',ref,new,exc,report,ok=False)
    exc.write_text('libxyz123\n'); run_merge('compare',ref,new,exc,report)
    exc.write_text('bar\n'); run_merge('merge',ref,info,must,exc,req,report,ok=False)
print('Reference selection and inventory tests passed.')

# Exclusions must survive both inherited configuration and final dependency resolution.
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    base=t/'base'; base.write_text('CONFIG_PACKAGE_nikki=y\nCONFIG_PACKAGE_luci-app-travelmate=y\nCONFIG_PACKAGE_luci-i18n-nikki-en=m\n')
    cfg=t/'config'
    def policy_run(script,*args,ok=True):
        local_test(script,*args,ok=ok)
    policy_run('configure.py',base,root/'packages.txt',cfg)
    clean=cfg.read_text()
    for p in ('nikki','luci-app-travelmate','luci-i18n-nikki-en'):
        assert '# CONFIG_PACKAGE_'+p+' is not set' in clean
    policy_run('check.py','config',cfg,root/'packages.txt')
    for p in ('nikki','travelmate','luci-app-nikki','luci-i18n-travelmate-ru','luci-i18n-nikki-en'):
        for state in ('y','m'):
            cfg.write_text(clean+'CONFIG_PACKAGE_'+p+'='+state+'\n')
            policy_run('check.py','config',cfg,root/'packages.txt',ok=False)
    ref=t/'ref'; ref.write_text('kernel - 6.6.1\nfoo - 1\nnikki - 1\nluci-app-nikki - 1\ntravelmate - 1\nluci-app-travelmate - 1\nluci-i18n-travelmate-ru - 1\n')
    info=t/'info'; info.write_text('Package: foo\n')
    must=t/'must'; must.write_text('foo\n'); req=t/'req'; report=t/'report'
    policy_run('merge-reference.py','merge',ref,info,must,root/'reference-exclusions.txt',req,report)
    assert req.read_text().split()==['foo']
    new=t/'new'; new.write_text('kernel - 6.6.2\nfoo - 2\n')
    policy_run('merge-reference.py','compare',ref,new,root/'reference-exclusions.txt',report)
    new.write_text(new.read_text()+'luci-i18n-nikki-en - 1\n')
    policy_run('merge-reference.py','compare',ref,new,root/'reference-exclusions.txt',report,ok=False)
print('Nikki/Travelmate exclusion tests passed.')

# v4.2: removed themes, traffic counters and Russian localization must not return.
from package_policy import REMOVED, excluded_service
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    removed=sorted(REMOVED | {'luci-i18n-base-ru','luci-i18n-amneziawg-ru',
        'luci-i18n-watchcat-ru','luci-i18n-ssclash-ru','luci-i18n-bandix-en',
        'luci-i18n-argon-config-zh-cn','luci-i18n-proton2025-fr'})
    assert all(excluded_service(p) for p in removed)
    assert not any(excluded_service(p) for p in ('luci-theme-bootstrap','luci-proto-amneziawg','luci-i18n-base-fr','luci-app-statistics'))
    base=t/'base'; base.write_text('CONFIG_LUCI_LANG_ru=y\nCONFIG_LUCI_LANG_ru_RU=m\n'+''.join('CONFIG_PACKAGE_'+p+'=y\n' for p in removed))
    cfg=t/'config'; info=t/'info'; info.write_text('Package: luci-i18n-future-ru\n')
    def run42(script,*args,ok=True):
        local_test(script,*args,ok=ok)
    run42('configure.py',base,root/'packages.txt',cfg,info)
    clean=cfg.read_text()
    for key in ['CONFIG_LUCI_LANG_ru','CONFIG_LUCI_LANG_ru_RU']+['CONFIG_PACKAGE_'+p for p in removed+['luci-i18n-future-ru']]:
        assert '# '+key+' is not set' in clean, key
        for state in ('y','m'):
            cfg.write_text(clean.replace('# '+key+' is not set',key+'='+state))
            run42('check.py','config',cfg,root/'packages.txt',ok=False)
    cfg.write_text(clean); run42('check.py','config',cfg,root/'packages.txt')
    assert 'CONFIG_PACKAGE_luci-theme-bootstrap=y' in clean
    ref=t/'ref'; ref.write_text('kernel - 6.6.1\nfoo - 1\n'+''.join(p+' - 1\n' for p in removed))
    info.write_text('Package: foo\n'); must=t/'must'; must.write_text('foo\n'); req=t/'req'; report=t/'report'; new=t/'new'
    run42('merge-reference.py','merge',ref,info,must,root/'reference-exclusions.txt',req,report)
    assert req.read_text().split()==['foo']
    new.write_text('kernel - 6.6.2\nfoo - 2\n')
    run42('merge-reference.py','compare',ref,new,root/'reference-exclusions.txt',report)
    for p in removed+['luci-i18n-future-ru']:
        new.write_text('kernel - 6.6.2\nfoo - 2\n'+p+' - 1\n')
        run42('merge-reference.py','compare',ref,new,root/'reference-exclusions.txt',report,ok=False)
    # Verify an excluded package cannot pass manifest validation either.
    pkgs=[p for p in (root/'packages.txt').read_text().splitlines() if p and not p.startswith('#')]
    versions={'luci-app-ssclash':'4.7.1-r1','kmod-amneziawg':'6.6.133.3.1.20261113.02-r1','amneziawg-tools':'3.1.20260812-r1','luci-proto-amneziawg':'3.1.1-r1','luci-app-fancontrol':'1.0-r1'}
    proof=t/'proof'; proof.write_text(json.dumps({'version':'1.0-r1','source':'package/luci-app-fancontrol/Makefile','commit':'a'*40}))
    manifest=''.join(f'{p} - {versions.get(p,"1.0-r1")}\n' for p in pkgs)
    new.write_text(manifest); run42('check.py','manifest',new,root/'packages.txt',proof)
    for p in removed+['luci-i18n-future-ru']:
        new.write_text(manifest+p+' - 1\n'); run42('check.py','manifest',new,root/'packages.txt',proof,ok=False)
print('v4.2 theme, traffic and localization exclusion tests passed.')

# v4.3: modem exclusions and exact jansson recipe/manifest mapping.
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    banned=['atinout','lpac','luci-app-epm','modemmanager','luci-proto-modemmanager',
        'xmm-modem','luci-proto-xmm','luci-proto-quectel','quectel-CM-5G',
        'kmod-usb-net-qmi-wwan-quectel','luci-proto-ncm','luci-app-3ginfo-lite',
        'luci-app-modemband','luci-i18n-sms-tool-js-ru','luci-i18n-quectel-en',
        'comgt-ncm','comgt-directip','luci-proto-3g']
    keep=['luci-proto-qmi','luci-proto-mbim','uqmi','umbim','wwan',
        'kmod-usb-net-qmi-wwan','kmod-usb-net-cdc-mbim','luci-proto-ppp','sms-tool','luci-app-sms-tool-js','comgt']
    assert all(excluded_service(p) for p in banned)
    assert not any(excluded_service(p) for p in keep)
    ref=t/'ref'; ref.write_text('kernel - 6.6.1\njansson4 - 2.14-r3\n'+''.join(p+' - 1\n' for p in banned+keep))
    info=t/'info'; info.write_text('Package: jansson\n'+''.join('Package: '+p+'\n' for p in keep))
    must=t/'must'; must.write_text('\n'.join(keep)+'\n')
    req=t/'req'; report=t/'report'; new=t/'new'
    local_test('merge-reference.py','merge',ref,info,must,root/'reference-exclusions.txt',req,report)
    assert set(req.read_text().split())==set(keep+['jansson'])
    assert json.loads(report.read_text())['recipe_aliases']=={'jansson4':'jansson'}
    new.write_text('kernel - 6.6.2\njansson4 - 2.14-r4\n'+''.join(p+' - 1\n' for p in keep))
    local_test('merge-reference.py','compare',ref,new,root/'reference-exclusions.txt',report)
    from package_policy import installed_name_present
    assert installed_name_present('jansson',{'jansson4':'2.14-r4'})
    assert not installed_name_present('jansson',{'jansson5':'2.15-r1'})
    info.write_text(info.read_text().replace('Package: jansson\n',''))
    local_test('merge-reference.py','merge',ref,info,must,root/'reference-exclusions.txt',req,report,ok=False)
    base=t/'base'; base.write_text(''.join('CONFIG_PACKAGE_'+p+'=y\n' for p in banned))
    cfg=t/'config'
    local_test('configure.py',base,root/'packages.txt',cfg)
    clean=cfg.read_text()
    for p in banned:
        assert '# CONFIG_PACKAGE_'+p+' is not set' in clean
        cfg.write_text(clean.replace('# CONFIG_PACKAGE_'+p+' is not set','CONFIG_PACKAGE_'+p+'=y'))
        local_test('check.py','config',cfg,root/'packages.txt',ok=False)
    cfg.write_text(clean)
    local_test('check.py','config',cfg,root/'packages.txt')
print('v4.3 modem policy and jansson alias tests passed.')

# v4.4: keep SMS tools mandatory, but Russian localization stays excluded.
assert {'sms-tool','luci-app-sms-tool-js'} <= set((root/'packages.txt').read_text().splitlines())
assert not excluded_service('sms-tool')
assert not excluded_service('luci-app-sms-tool-js')
assert excluded_service('luci-i18n-sms-tool-js-ru')
print('v4.4 SMS restoration tests passed.')

# v4.5 regression: actual SMS LuCI dependency seen in v4.4 diagnostics.
assert 'comgt' in (root/'packages.txt').read_text().splitlines()
assert 'comgt' not in (root/'reference-exclusions.txt').read_text().splitlines()
assert not excluded_service('comgt')
assert not excluded_service('chat')
assert all(excluded_service(p) for p in ('comgt-ncm','comgt-directip','luci-proto-3g'))
print('v4.5 SMS comgt dependency regression passed.')

# v4.6: rootfs file collision and standalone ABI library observed in v4.5 build log.
assert excluded_service('nano') and excluded_service('nano-plus')
assert not excluded_service('nano-full')
assert 'nano-full' in (root/'packages.txt').read_text().splitlines()
from package_policy import installed_name_present
assert installed_name_present('libruby', {'libruby3.3':'3.3.14-r2'})
assert not installed_name_present('libruby', {'libruby3.4':'3.4.0-r1'})
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    ref=t/'ref'; ref.write_text('nano-full - 8.6-r1\nlibruby3.3 - 3.3.9-r1\n')
    info=t/'info'; info.write_text('Package: nano-full\nPackage: nano\nPackage: nano-plus\nPackage: libruby\nABI-Version: 3.3\n')
    must=t/'must'; must.write_text('nano-full\n')
    exc=t/'exc'; exc.write_text('')
    req=t/'req'; report=t/'report'
    local_test('merge-reference.py','merge',ref,info,must,exc,req,report)
    assert set(req.read_text().split())=={'nano-full','libruby'}
    assert json.loads(report.read_text())['recipe_aliases']=={'libruby3.3':'libruby'}
    info.write_text(info.read_text().replace('ABI-Version: 3.3','ABI-Version: 3.4'))
    local_test('merge-reference.py','merge',ref,info,must,exc,req,report,ok=False)
    base=t/'base'; base.write_text('CONFIG_PACKAGE_nano=y\nCONFIG_PACKAGE_nano-plus=y\n')
    cfg=t/'config'
    local_test('configure.py',base,root/'packages.txt',cfg)
    clean=cfg.read_text()
    assert 'CONFIG_PACKAGE_nano-full=y' in clean
    for p in ('nano','nano-plus'):
        assert '# CONFIG_PACKAGE_'+p+' is not set' in clean
        cfg.write_text(clean.replace('# CONFIG_PACKAGE_'+p+' is not set','CONFIG_PACKAGE_'+p+'=y'))
        local_test('check.py','config',cfg,root/'packages.txt',ok=False)
    cfg.write_text(clean)
    local_test('check.py','config',cfg,root/'packages.txt')
print('v4.6 nano collision and libruby ABI regression tests passed.')

# v4.7: post-build regression. Actual embedded manifest, not target-wide filename.
with tempfile.TemporaryDirectory() as td:
    import json
    t=Path(td)
    dest=t/'dest'; old=t/'old'; new=t/'new'; out=t/'out'
    for p in (dest,old,new,out): p.mkdir()
    embedded=new/'reference.manifest'
    embedded.write_text('kernel - 6.6.133-r1\nfoo - 2\n')
    general=dest/'immortalwrt-mediatek-filogic.manifest'
    general.write_text('kernel - 6.6.133-r1\nbar - 1\n')
    for p in (old,new):
        (p/'fit-1.dts').write_text('/dts-v1/;\n/ {};\n')
        for f in ('fan/etc/config/fancontrol','fan/etc/init.d/fancontrol'):
            path=p/f; path.parent.mkdir(parents=True,exist_ok=True); path.write_text('test\n')
    local_test('audit-output.py',dest,embedded,old,new,out)
    report=json.loads((out/'manifest-audit.json').read_text())
    assert report['image_package_count']==2
    assert report['upstream_manifests'][0]['only_in_image']==['foo']
    assert report['upstream_manifests'][0]['only_in_upstream']==['bar']
    general.unlink()
    local_test('audit-output.py',dest,embedded,old,new,out)
    assert json.loads((out/'manifest-audit.json').read_text())['upstream_manifests']==[]
    (new/'fit-1.dts').unlink()
    local_test('audit-output.py',dest,embedded,old,new,out,ok=False)
    # Candidate must be saved independently of missing manifest and audit failure.
    good=dest/'immortalwrt-mediatek-filogic-huasifei_wh3000-pro-squashfs-sysupgrade.bin'
    wrong=dest/'immortalwrt-mediatek-filogic-huasifei_wh3000-pro-nand-squashfs-sysupgrade.bin'
    good.write_bytes(b'candidate fixture'); wrong.write_bytes(b'wrong board')
    subprocess.run(['bash',str(root/'save-candidate.sh'),str(dest),str(out)],check=True)
    assert (out/'candidate'/good.name).read_bytes()==good.read_bytes()
    assert not (out/'candidate'/wrong.name).exists()
    assert (out/'candidate/DO-NOT-FLASH.txt').is_file()
    assert good.name in (out/'candidate/SHA256SUMS').read_text()
    subprocess.run(['bash',str(root/'save-candidate.sh'),str(dest),str(out)],check=True)
print('v4.7 embedded manifest and candidate recovery regression tests passed.')
