#!/usr/bin/env python3
"""Compare optional upstream manifests and decoded DTs; embedded status is authoritative."""
import difflib
import json
import sys
from pathlib import Path

def read_manifest(path):
    result = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        name, sep, version = line.partition(' - ')
        if not sep or not name or not version or name in result:
            raise ValueError(f'Invalid manifest entry in {path.name}: {line!r}')
        result[name] = version
    if not result:
        raise ValueError(f'Empty manifest: {path.name}')
    return result

def audit(dest, embedded, old, new, out):
    current = read_manifest(embedded)
    reports = []
    for path in sorted(dest.glob('*.manifest')):
        try:
            upstream = read_manifest(path)
            reports.append({'file':path.name, 'count':len(upstream),
                'only_in_upstream':sorted(upstream.keys()-current.keys()),
                'only_in_image':sorted(current.keys()-upstream.keys()),
                'version_differences':{p:[upstream[p],current[p]] for p in sorted(upstream.keys()&current.keys()) if upstream[p]!=current[p]}})
        except (ValueError, UnicodeError, OSError) as exc:
            reports.append({'file':path.name, 'error':str(exc)})
    (out/'manifest-audit.json').write_text(json.dumps({'authority':'opkg status extracted from exact sysupgrade image','image_package_count':len(current),'upstream_manifests':reports},indent=2)+'\n')
    # One FIT DTB is expected for this native profile; if unavailable keep
    # the candidate, but fail publication so the cooling audit is not skipped.
    old_dts = sorted(old.glob('fit-*.dts'))
    new_dts = sorted(new.glob('fit-*.dts'))
    report = {'reference_dts':[p.name for p in old_dts],
              'new_dts':[p.name for p in new_dts],
              'fan_config_reference':(old/'fan/etc/config/fancontrol').is_file(),
              'fan_config_new':(new/'fan/etc/config/fancontrol').is_file(),
              'fan_init_reference':(old/'fan/etc/init.d/fancontrol').is_file(),
              'fan_init_new':(new/'fan/etc/init.d/fancontrol').is_file()}
    if len(old_dts)==len(new_dts)==1:
        a,b = old_dts[0].read_text(),new_dts[0].read_text()
        report['device_tree_text_identical'] = a==b
        (out/'device-tree.diff').write_text(''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),fromfile='fildunsky/'+old_dts[0].name,tofile='new/'+new_dts[0].name)))
    (out/'thermal-audit.json').write_text(json.dumps(report,indent=2)+'\n')
    if len(old_dts)!=1 or len(new_dts)!=1 or not all(report[k] for k in ('fan_config_reference','fan_config_new','fan_init_reference','fan_init_new')):
        raise SystemExit('Cooling audit incomplete: preserve candidate and inspect FIT/fan diagnostics')
    print(f'Embedded manifest: {len(current)} packages; upstream manifest count: {len(reports)}; cooling files captured')

if __name__=='__main__':
    audit(*map(Path,sys.argv[1:]))
