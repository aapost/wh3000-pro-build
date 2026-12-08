"""Quarantine only unused recipes implicated by the reported self-dependencies.
Run from the OpenWrt source root; never edit generated Kconfig conditions.
"""
import argparse
import re
import shutil
from pathlib import Path

KNOWN = {'dnsdist', 'dnsdist-full', 'snort3', 'knot-resolver', 'openappid'}


def quarantine(log, metadata, config, requested, backup):
    messages = log.read_text().splitlines()
    errors = [i for i, line in enumerate(messages) if 'recursive dependency detected' in line]
    if not errors:
        raise SystemExit('No supported Kconfig recursion found')
    names = set()
    for i in errors:
        if i + 1 == len(messages):
            raise SystemExit('Incomplete recursion diagnostic')
        match = re.search(r'\bsymbol PACKAGE_(\S+) depends on PACKAGE_(\S+)\s*$', messages[i + 1])
        if not match or match[1] != match[2] or match[1] not in KNOWN:
            raise SystemExit('Unrecognized Kconfig recursion: ' + '\n'.join(messages[i:i+4]))
        # A multi-symbol cycle must not be mistaken for a direct self-cycle.
        if i + 2 < len(messages) and 'symbol PACKAGE_' in messages[i + 2]:
            raise SystemExit('Multi-symbol Kconfig cycle; refusing automatic removal')
        names.add(match[1])
    packages = {}
    source = None
    for line in metadata.read_text().splitlines():
        if line.startswith('Source-Makefile:'):
            source = line.split(':', 1)[1].strip()
        elif line.startswith('Package:') and source:
            packages.setdefault(source, set()).add(line.split(':', 1)[1].strip())
    required = {p.strip() for p in requested.read_text().splitlines() if p.strip() and not p.lstrip().startswith('#')}
    active = set()
    for text in (config.read_text(),):
        active.update(re.findall(r'^CONFIG_PACKAGE_(.+)=[ym]$', text, re.M))
    root = Path.cwd().resolve()
    backup = backup.resolve()
    if backup == root or root in backup.parents:
        raise SystemExit('Quarantine must be outside source tree')
    plan = {}
    for name in sorted(names):
        candidates = [s for s, pkgs in packages.items() if name in pkgs]
        if len(candidates) != 1:
            raise SystemExit(f'Expected unique recipe for {name}, got {candidates}')
        source = candidates[0]
        makefile = Path(source)
        if makefile.is_absolute():
            makefile = makefile.relative_to(root)
        if (len(makefile.parts) < 3 or makefile.parts[0] != 'package' or
                '..' in makefile.parts or makefile.name != 'Makefile' or not makefile.is_file()):
            raise SystemExit(f'Unsafe or missing recipe: {source}')
        folder = makefile.parent
        if len(folder.parts) == 1 or folder == Path('package/feeds'):
            raise SystemExit(f'Unsafe recipe directory: {folder}')
        # Refuse to move a directory containing additional nested recipes.
        if folder.is_symlink():
            pass
        elif any(p != makefile for p in folder.rglob('Makefile') if p.is_file() and p.parent != folder):
            # Some recipes contain source Makefiles; conservative refusal is safe.
            raise SystemExit(f'Nested Makefiles in {folder}; inspect manually')
        conflict = packages[source] & (required | active)
        if conflict:
            raise SystemExit(f'Recipe {source} includes selected packages: {sorted(conflict)}')
        plan[folder] = packages[source]
    for folder in plan:
        if any(other != folder and other in folder.parents for other in plan):
            raise SystemExit('Overlapping recipe directories')
        if (backup / folder).exists() or (backup / folder).is_symlink():
            raise SystemExit(f'Quarantine destination already exists: {folder}')
    for folder, pkgs in sorted(plan.items()):
        dest = backup / folder
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(folder), str(dest))
        print(f'Quarantined {folder}: {", ".join(sorted(pkgs))}')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for arg in ('log', 'metadata', 'config', 'requested', 'backup'):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    quarantine(a.log, a.metadata, a.config, a.requested, a.backup)
