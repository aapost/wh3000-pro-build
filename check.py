import sys, re, json
from pathlib import Path
from package_policy import excluded_service, excluded_symbol, installed_name_present
mode, file, pkgs, *proof = sys.argv[1:]
required = [p.strip() for p in Path(pkgs).read_text().splitlines() if p.strip() and not p.startswith('#')]
lines = Path(file).read_text().splitlines()
if mode == 'config':
    active = {l.split('=',1)[0] for l in lines if l.endswith('=y')}
    must = ['CONFIG_PACKAGE_'+p for p in required] + ['CONFIG_TARGET_mediatek_filogic','CONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_huasifei_wh3000-pro','CONFIG_PACKAGE_luci-app-ssclash_Nftables_Transparent_Proxy']
    extra = [s for s in active if s.startswith('CONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_') and s != must[-2]]
    bad = [s for s in active if s in {'CONFIG_PACKAGE_kmod-mt7915e','CONFIG_PACKAGE_kmod-mt7981-firmware','CONFIG_PACKAGE_mt7981-wo-firmware','CONFIG_PACKAGE_luci-app-ssclash-go','CONFIG_PACKAGE_firewall'}] + extra
    # Fail on both built-in and module selection after Kconfig dependency resolution.
    bad += [l for l in lines if l.endswith(('=y','=m')) and excluded_symbol(l.split('=',1)[0])]
    missing = [s for s in must if s not in active]
else:
    versions = {}
    for l in lines:
        if ' - ' in l:
            p,v=l.split(' - ',1); versions[p.strip()]=v.strip()
    missing = [p for p in required if not installed_name_present(p, versions)]
    bad = [p for p in ('luci-app-ssclash-go','kmod-mt7915e','kmod-mt7981-firmware','mt7981-wo-firmware','firewall') if p in versions]
    bad += [p for p in versions if excluded_service(p)]
    for p,v in {'luci-app-ssclash':'4.7.1','kmod-amneziawg':'3.1.20261113.02','amneziawg-tools':'3.1.20260812','luci-proto-amneziawg':'3.1.1'}.items():
        actual = versions.get(p, '')
        if p == 'kmod-amneziawg':
            valid = re.fullmatch(r'(?:[0-9]+\.[0-9]+\.[0-9]+[.~])?' + re.escape(v) + r'(?:-r[0-9]+)?', actual)
        else:
            valid = re.search(r'(?<![0-9.])' + re.escape(v) + r'(?![0-9.])', actual)
        if not valid:
            bad.append(f'{p}: {actual} (expected {v})')
    if 'luci-app-fancontrol' in required:
        evidence = json.loads(Path(proof[0]).read_text()) if proof else {}
        actual = versions.get('luci-app-fancontrol', '')
        if not (actual and evidence.get('version') == actual and
                evidence.get('source') == 'package/luci-app-fancontrol/Makefile' and
                re.fullmatch(r'[0-9a-f]{40}', evidence.get('commit', ''))):
            bad.append(f'Fancontrol: {actual} (expected verified native recipe/version)')
if missing or bad:
    sys.exit(f'Missing: {missing}\nUnexpected: {bad}')
print(f'{mode}: all required checks passed')
