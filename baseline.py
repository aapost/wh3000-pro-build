#!/usr/bin/env python3
"""Read reference firmware without extracting arbitrary paths or executing its files."""
import argparse, hashlib, json, os, re, shutil, subprocess, tarfile
from pathlib import Path, PurePosixPath

BOARD = 'huasifei_wh3000-pro'
FAMILIES = {'usb': 'immortalwrt-mt798x-24.10 PadavanOnly USB modems',
            'home': 'immortalwrt-mt798x-24.10 PadavanOnly Home'}
PKG = re.compile(r'[A-Za-z0-9][A-Za-z0-9+_.-]*')
FAN_PATHS = ('etc/config/fancontrol', 'etc/init.d/fancontrol', 'usr/bin/fancontrol',
             'usr/sbin/fancontrol', 'usr/lib/lua/luci/controller/fancontrol.lua',
             'usr/lib/lua/luci/model/cbi/fancontrol.lua',
             'usr/lib/lua/luci/view/fancontrol/fancontrol_status.htm',
             'etc/config/luci')

def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()

def candidates(paths, family):
    prefix = FAMILIES[family] + '/'
    return sorted(p for p in paths if p.startswith(prefix) and
                  re.search(r'huasifei[_-]wh3000[-_]pro(?:[-_]emmc)?[-_]squashfs[-_]sysupgrade\.bin$', p, re.I)
                  and 'nand' not in p.lower())

def status_manifest(text):
    entries = {}
    for paragraph in re.split(r'\n\s*\n', text.strip()):
        data = dict(line.split(': ', 1) for line in paragraph.splitlines() if ': ' in line and not line.startswith(' '))
        p, v = data.get('Package', ''), data.get('Version', '')
        if 'installed' not in data.get('Status', '').split():
            continue
        if not PKG.fullmatch(p) or not v or p in entries:
            raise ValueError(f'Bad/duplicate opkg entry: {p!r}')
        entries[p] = v
    if not {'kernel', 'base-files', 'luci-app-fancontrol'} <= entries.keys():
        raise ValueError('Reference opkg status missing required identity/packages')
    if 'kmod-mt_wifi' not in entries:
        raise ValueError('Reference does not contain expected proprietary MTK driver')
    return entries

def sqcat(root, path):
    p = subprocess.run(['unsquashfs', '-cat', str(root), path], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.stdout if p.returncode == 0 else None

def inspect(image, out, scratch, reference=True):
    out.mkdir(parents=True, exist_ok=True); scratch.mkdir(parents=True, exist_ok=True)
    root, kernel = scratch/'root.squashfs', scratch/'kernel.fit'
    with tarfile.open(image, 'r:') as t:
        members = [m for m in t.getmembers() if m.isfile() and m.size > 0]
        roots = [m for m in members if PurePosixPath(m.name).name == 'root']
        kernels = [m for m in members if PurePosixPath(m.name).name == 'kernel']
        if len(roots) != 1 or len(kernels) != 1 or PurePosixPath(roots[0].name).parent != PurePosixPath(kernels[0].name).parent:
            raise ValueError('Expected exactly one sysupgrade kernel/root pair')
        parent = PurePosixPath(roots[0].name).parent.name
        if parent not in ('sysupgrade-'+BOARD, 'sysupgrade-'+BOARD+'-emmc'):
            raise ValueError(f'Unexpected sysupgrade board directory: {parent}')
        for member, dest in ((roots[0],root), (kernels[0],kernel)):
            if member.size > 1024**3: raise ValueError('Unreasonable payload size')
            with t.extractfile(member) as f, dest.open('wb') as o: shutil.copyfileobj(f,o)
        controls = [m for m in members if PurePosixPath(m.name).name == 'CONTROL']
        if len(controls)==1 and controls[0].size<65536:
            (out/'CONTROL.txt').write_bytes(t.extractfile(controls[0]).read())
    with root.open('rb') as f:
        if f.read(4) != b'hsqs': raise ValueError('Expected SquashFS root')
    raw = sqcat(root,'usr/lib/opkg/status')
    if raw is None: raise ValueError('No readable opkg status in image')
    versions = status_manifest(raw.decode())
    (out/'reference.manifest').write_text(''.join(f'{p} - {v}\n' for p,v in sorted(versions.items())))
    for path in ('etc/openwrt_release','etc/openwrt_version'):
        data = sqcat(root,path)
        if data and len(data)<65536: (out/Path(path).name).write_bytes(data)
    fan = out/'fan'; fan.mkdir(exist_ok=True)
    hashes = {}
    for path in FAN_PATHS:
        data = sqcat(root,path)
        if data is None: continue
        hashes[path] = {'sha256':hashlib.sha256(data).hexdigest(),'size':len(data)}
        if len(data)<262144 and b'\x00' not in data:
            try: data.decode('utf-8')
            except UnicodeDecodeError: continue
            dest=fan/path; dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes(data)
    (out/'fan-hashes.json').write_text(json.dumps(hashes,indent=2)+'\n')
    # FIT metadata and DTB are diagnostic only. Never boot or execute reference files.
    fit = subprocess.run(['dumpimage','-l',str(kernel)],capture_output=True,text=True)
    (out/'kernel-fit.txt').write_text(fit.stdout+fit.stderr)
    for m in re.finditer(r'(?m)^\s*Image\s+(\d+)\s+\([^\n]*\)\s*\n(?:(?![ \t]*Image\s+\d+)[^\n]*\n)*?[ \t]*Type:[ \t]+Flat Device Tree[^\n]*',fit.stdout):
        # Use the image number from the FIT listing. Do not copy it into the new firmware.
        idx=m[1]; dtb=scratch/f'fit-{idx}.dtb'
        p=subprocess.run(['dumpimage','-T','flat_dt','-p',idx,'-o',str(dtb),str(kernel)],capture_output=True)
        with (out/'fit-extraction.log').open('a') as report:
            report.write(f'dumpimage index {idx}: {p.returncode}\\n'+p.stderr.decode(errors='replace')+'\\n')
            if p.returncode==0:
                q = subprocess.run(['dtc','-I','dtb','-O','dts','-o',str(out/f'fit-{idx}.dts'),str(dtb)],capture_output=True)
                report.write(f'dtc index {idx}: {q.returncode}\\n'+q.stderr.decode(errors='replace')+'\\n')
                if q.returncode != 0:
                    (out/f'fit-{idx}.dts').unlink(missing_ok=True)
    print(f'Inspected {len(versions)} packages; kernel {versions["kernel"]}; fan {versions["luci-app-fancontrol"]}')

def acquire(a):
    a.out.mkdir(parents=True,exist_ok=True); a.work.mkdir(parents=True,exist_ok=True)
    repo=a.work/'reference-repo'
    subprocess.run(['git','clone','--filter=blob:none','--no-checkout','--single-branch','--branch','main','https://github.com/fildunsky/Fudy-MT3000.git',str(repo)],check=True)
    commit=git(repo,'rev-parse',a.commit or 'HEAD')
    if a.commit and commit != a.commit: raise ValueError('Use full reference commit SHA')
    paths=git(repo,'-c','core.quotePath=false','ls-tree','-r','--name-only',commit).splitlines()
    (a.out/'repository-tree.txt').write_text('\n'.join(paths)+'\n')
    options=candidates(paths,a.family)
    rows=[{'path':p,'last_change':int(git(repo,'log','-1','--format=%ct',commit,'--',p))} for p in options]
    rows.sort(key=lambda r:(-r['last_change'],r['path']))
    (a.out/'candidates.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n')
    if not rows: raise ValueError('No matching WH3000 Pro eMMC PadavanOnly image: inspect candidates and repository')
    if a.path:
        if a.path not in options: raise ValueError('Reference path not in matching family candidates')
        path=a.path
    else:
        if len(rows)>1 and rows[0]['last_change']==rows[1]['last_change']:
            raise ValueError('Multiple latest candidates; choose exact path from candidates.json')
        path=rows[0]['path']
    image=a.work/'reference.bin'
    with image.open('wb') as f:
        subprocess.run(['git','-C',str(repo),'show',f'{commit}:{path}'],stdout=f,check=True)
    with image.open('rb') as f: sha=hashlib.file_digest(f,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else hashlib.sha256(f.read()).hexdigest()
    pin={'commit':commit,'path':path,'family':a.family,'sha256':sha}
    (a.out/'reference-lock.json').write_text(json.dumps(pin,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps(pin,ensure_ascii=False))
    inspect(image,a.out,a.work/'inspect')
    # Report repository fancontrol files by path and blob; do not execute or import.
    fanpaths=[p for p in paths if p.lower().startswith('fancontrol/')]
    (a.out/'repo-fan-paths.txt').write_text('\n'.join(fanpaths)+'\n')
    report=a.out/'repo-fan-text.txt'
    with report.open('w') as f:
        for p in fanpaths:
            size=int(git(repo,'cat-file','-s',f'{commit}:{p}'))
            if size>262144: continue
            data=subprocess.check_output(['git','-C',str(repo),'show',f'{commit}:{p}'])
            if b'\x00' in data: continue
            try: text=data.decode('utf-8')
            except UnicodeDecodeError: continue
            f.write(f'\n===== {p} =====\n{text}\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(); s=p.add_subparsers(dest='mode',required=True)
    a=s.add_parser('acquire'); a.add_argument('--family',choices=FAMILIES,default='usb'); a.add_argument('--commit',default=''); a.add_argument('--path',default=''); a.add_argument('--out',type=Path,required=True); a.add_argument('--work',type=Path,required=True)
    a=s.add_parser('inspect'); a.add_argument('image',type=Path); a.add_argument('out',type=Path); a.add_argument('scratch',type=Path)
    a=p.parse_args()
    if a.mode=='acquire': acquire(a)
    else: inspect(a.image,a.out,a.scratch)
