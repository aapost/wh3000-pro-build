"""Check embedded image metadata and eMMC sysupgrade tar; not a hardware test."""
import json, sys, tarfile
from pathlib import Path, PurePosixPath
img, meta = map(Path, sys.argv[1:]); data = json.loads(meta.read_text())
ids = data.get('supported_devices', [])
if 'huasifei,wh3000-pro' not in ids or any('nand' in x.lower() for x in ids):
    sys.exit('WH3000 Pro eMMC identity absent or NAND identity present')
if data.get('version', {}).get('target') != 'mediatek/filogic':
    sys.exit('Wrong image target')
with tarfile.open(img, 'r:') as t:
    paths = [PurePosixPath(m.name) for m in t.getmembers() if m.isfile() and m.size > 0]
    kernels = {p.parent for p in paths if p.name == 'kernel'}
    roots = {p.parent for p in paths if p.name == 'root'}
    if len(kernels) != 1 or kernels != roots:
        sys.exit('Expected one matching kernel/root sysupgrade payload')
print('Image metadata and eMMC sysupgrade tar payload passed')
