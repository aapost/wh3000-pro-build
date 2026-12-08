"""Package exclusions requested for the reference-based firmware."""
import re

REMOVED = frozenset({'nikki', 'travelmate', 'bandix', 'wrtbwmon',
    'luci-theme-argon', 'luci-theme-proton2025', 'luci-app-argon-config',
    'luci-app-nikki', 'luci-app-travelmate', 'luci-app-bandix', 'luci-app-wrtbwmon'})


def excluded_service(name):
    return (name in REMOVED or bool(re.fullmatch(
        r'luci-i18n-(?:(?:nikki|travelmate|bandix|wrtbwmon|argon(?:-config)?|proton2025)-[A-Za-z0-9_-]+|.+-ru(?:[-_][A-Za-z0-9]+)?)', name)))


def excluded_symbol(symbol):
    return (symbol in {'CONFIG_LUCI_LANG_ru', 'CONFIG_LUCI_LANG_ru_RU'} or
            (symbol.startswith('CONFIG_PACKAGE_') and
             excluded_service(symbol.removeprefix('CONFIG_PACKAGE_'))))
