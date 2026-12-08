"""Read-only validation of the expected native WH3000 Pro eMMC profile."""
import re, sys
from pathlib import Path
mk, dts = map(Path, sys.argv[1:])
blocks = re.findall(r'(?ms)^define Device/huasifei_wh3000-pro\s*\n.*?^endef\s*$', mk.read_text())
if len(blocks) != 1:
    sys.exit('Expected native huasifei_wh3000-pro profile; review upstream changes')
block = blocks[0]
text = dts.read_text()
if not re.search(r'"huasifei,wh3000-pro"', text) or 'emmc_45' not in text:
    sys.exit('Native eMMC board identity/pinctrl not found')
if 'sysupgrade-tar' not in block or 'append-metadata' not in block or 'KERNEL_IN_UBI' in block:
    sys.exit('Unexpected sysupgrade image recipe; review storage layout')
print(block)
print('Native eMMC profile validated (no DTS or image recipe edits)')
