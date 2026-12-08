import sys
from pathlib import Path
base, pkgs, dest = map(Path, sys.argv[1:])
# Preserve vendor driver knobs; regenerate all target selectors.
settings = {}
for line in base.read_text().splitlines():
    if line.startswith('CONFIG_') and '=' in line:
        k, v = line.split('=', 1)
    elif line.startswith('# CONFIG_') and line.endswith(' is not set'):
        k, v = line[2:-11], 'n'
    else:
        continue
    if k.startswith(('CONFIG_TARGET_', 'CONFIG_DEFAULT_')) or k == 'CONFIG_HAS_SUBTARGETS':
        continue
    settings[k] = v
settings.update({
    'CONFIG_TARGET_mediatek': 'y',
    'CONFIG_TARGET_mediatek_filogic': 'y',
    'CONFIG_TARGET_MULTI_PROFILE': 'y',
    'CONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_huasifei_wh3000-pro': 'y',
    'CONFIG_TARGET_DEVICE_PACKAGES_mediatek_filogic_DEVICE_huasifei_wh3000-pro': '""',
    'CONFIG_TARGET_PER_DEVICE_ROOTFS': 'y',
    'CONFIG_TARGET_ROOTFS_SQUASHFS': 'y',
    'CONFIG_TARGET_ROOTFS_INITRAMFS': 'y',
    'CONFIG_LUCI_LANG_ru': 'y',
    'CONFIG_PACKAGE_luci-app-ssclash_Nftables_Transparent_Proxy': 'y',
    'CONFIG_PACKAGE_luci-app-ssclash_Iptables_Transparent_Proxy': 'n',
    'CONFIG_PACKAGE_firewall': 'n',
    'CONFIG_PACKAGE_luci-app-ssclash-go': 'n',
    'CONFIG_PACKAGE_kmod-mt7915e': 'n',
    'CONFIG_PACKAGE_kmod-mt76': 'n',
    'CONFIG_PACKAGE_kmod-mt7981-firmware': 'n',
    'CONFIG_PACKAGE_mt7981-wo-firmware': 'n',
})
for p in pkgs.read_text().splitlines():
    p = p.strip()
    if p and not p.startswith('#'):
        settings['CONFIG_PACKAGE_' + p] = 'y'
dest.write_text(''.join(f'# {k} is not set\n' if v == 'n' else f'{k}={v}\n' for k,v in settings.items()))
