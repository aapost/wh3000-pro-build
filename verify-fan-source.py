"""Verify the selected package recipe and native source before compiling."""
import json
import re
import sys
from pathlib import Path

metadata, lock, output = map(Path, sys.argv[1:])
source = None
package = None
matches = []
for line in metadata.read_text().splitlines():
    if line.startswith('Source-Makefile:'):
        source = line.split(':', 1)[1].strip()
        package = None
    elif line.startswith('Package:'):
        package = line.split(':', 1)[1].strip()
        if package == 'luci-app-fancontrol':
            matches.append({'recipe': source, 'version': None})
    elif line.startswith('Version:') and package == 'luci-app-fancontrol':
        matches[-1]['version'] = line.split(':', 1)[1].strip()
print('Fancontrol package candidates:', json.dumps(matches))
expected = 'package/luci-app-fancontrol/Makefile'
if len(matches) != 1 or not matches[0]['recipe']:
    sys.exit('Fancontrol: expected exactly one package recipe; inspect candidates above')
if Path(matches[0]['recipe']).resolve() != Path(expected).resolve():
    sys.exit('Fancontrol: wrong recipe selected; inspect candidates above')
if not matches[0]['version']:
    sys.exit('Fancontrol: unexpected package version before compilation')
commits = [line.split()[1] for line in lock.read_text().splitlines() if line.startswith('src ')]
if len(commits) != 1 or not re.fullmatch(r'[0-9a-f]{40}', commits[0]):
    sys.exit('Fancontrol: missing or invalid PadavanOnly source commit')
output.write_text(json.dumps({'source': expected, 'version': matches[0]['version'], 'commit': commits[0]}, indent=2) + '\n')
print('Fancontrol: native PadavanOnly recipe verified before compilation')
