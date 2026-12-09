"""Package exclusions requested for the reference-based firmware."""
import re

REMOVED = frozenset({'nikki', 'travelmate', 'bandix', 'wrtbwmon',
    'luci-theme-argon', 'luci-theme-proton2025', 'luci-app-argon-config',
    'luci-app-nikki', 'luci-app-travelmate', 'luci-app-bandix', 'luci-app-wrtbwmon',
    # Standard QMI/MBIM only: no extra modem protocols, vendor tools or eSIM management.
    'atinout', 'lpac', 'luci-app-epm', 'luci-app-lpac-manager',
    'modemmanager', 'luci-proto-modemmanager', 'luci-app-modemmanager',
    'xmm-modem', 'luci-proto-xmm', 'luci-proto-quectel',
    'quectel-cm', 'quectel-CM-5G', 'kmod-usb-net-qmi-wwan-quectel',
    'kmod-usb-net-qmi-wwan-fibocom', 'luci-proto-ncm', 'comgt-ncm', 'comgt-directip',
    'luci-proto-3g', 'luci-proto-wwan', 'luci-proto-wwand',
    'luci-app-3ginfo-lite', '3ginfo-lite', 'luci-app-modemband', 'modemband',
    'luci-app-atinout',
    # The USB reference uses nano-full; all nano variants own /usr/bin/nano.
    'nano', 'nano-plus',
    'qmi-utils', 'mbim-utils', 'pcscd', 'libpcsclite',
    'kmod-usb-net-huawei-cdc-ncm', 'kmod-usb-net-sierrawireless',
    'kmod-usb-serial-sierrawireless'})
# comgt is required by luci-app-sms-tool-js; do not ban the shared utility.
# Do not exclude common USB/serial/WWAN drivers, standard QMI/MBIM,
# shared libqmi/libmbim libraries, or PPPoE for wired WAN.
_MODEM_NAMES = re.compile(r'(?:quectel|fibocom|modemmanager|(?:^|[-_])(?:lpac|esim|xmm|atinout)(?:$|[-_]))', re.I)
_TRANSLATIONS = re.compile(r'luci-i18n-(?:(?:nikki|travelmate|bandix|wrtbwmon|argon(?:-config)?|proton2025|epm|3ginfo-lite|modemband|atinout|ncm|3g|wwand?)-[A-Za-z0-9_-]+|.+-ru(?:[-_][A-Za-z0-9]+)?)')


def excluded_service(name):
    return (name in REMOVED or bool(_MODEM_NAMES.search(name)) or
            bool(_TRANSLATIONS.fullmatch(name)))


def excluded_symbol(symbol):
    return (symbol in {'CONFIG_LUCI_LANG_ru', 'CONFIG_LUCI_LANG_ru_RU'} or
            (symbol.startswith('CONFIG_PACKAGE_') and
             excluded_service(symbol.removeprefix('CONFIG_PACKAGE_'))))

# Exact verified ABI-suffixed binary names; do not guess arbitrary aliases.
def installed_name_present(name, installed):
    return name in installed or (name == 'jansson' and 'jansson4' in installed) or (name == 'libruby' and 'libruby3.3' in installed)
