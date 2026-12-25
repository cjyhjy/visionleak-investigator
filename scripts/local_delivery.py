"""Build/verify explicit local-only source, evidence and handoff ZIPs. No network/API."""
from __future__ import annotations
import argparse
import hashlib
import io
import json
from pathlib import Path,PurePosixPath
import stat
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
FORMAT='vli-local-delivery-v1'
MAX_BYTES=512*1024*1024

def sha(data: bytes) -> str:return hashlib.sha256(data).hexdigest()

def safe(name: str) -> None:
    p=PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or '\\' in name or any(ord(c)<32 for c in name):raise ValueError('Unsafe archive path')

def files_under(root: Path,base: str) -> dict[str,Path]:
    result={}
    for path in sorted((root/base).rglob('*')):
        if path.is_symlink():raise ValueError('Symlink in selected delivery files')
        if path.is_file() and '__pycache__' not in path.parts and path.suffix!='.pyc':result[path.relative_to(root).as_posix()]=path
    return result

def source_files(root: Path) -> dict[str,Path]:
    result={}
    for base in ('src','scripts','contracts','tests','docs','examples','evaluation','.github','reports/demo-rules'):
        result.update(files_under(root,base))
    for p in sorted((root/'configs').glob('*.json')):
        if '.private.' not in p.name and not p.is_symlink():result[p.relative_to(root).as_posix()]=p
    for name in ('AGENTS.md','README.md','STATUS.json','WORKLOG.md','THIRD_PARTY_NOTICES.md',
                 'pyproject.toml','uv.lock','.python-version','.node-version','.gitignore','core.lock.json',
                 'core.runtime.lock.json','core-capabilities.json','requirements-orb.txt','项目任务状态书.md','项目申报书.md'):
        if (root/name).exists():result[name]=root/name
    return result

def write_zip(out: Path,kind: str,files: dict[str,Path],metadata: dict) -> dict:
    if out.exists():raise ValueError('Destination exists; never replace a delivery')
    out.parent.mkdir(parents=True,exist_ok=True)
    entries={};total=0
    for name,path in sorted(files.items()):
        safe(name)
        if path.is_symlink():raise ValueError('Symlink in package')
        if any(p.startswith('.env') or p in ('.git','.venv','.deps','.aws','.codex','.agents') for p in PurePosixPath(name).parts):raise ValueError('Excluded private/runtime path')
        if name.startswith('configs/') and '.private.' in name:raise ValueError('Private consent cannot enter delivery')
        data=path.read_bytes();total+=len(data)
        if total>MAX_BYTES:raise ValueError('Delivery exceeds local package size bound')
        entries[name]=sha(data)
    manifest={'format':FORMAT,'kind':kind,'files':entries,'metadata':metadata}
    with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for name,path in sorted(files.items()):
            info=zipfile.ZipInfo(name,date_time=(2026,11,9,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
            archive.writestr(info,path.read_bytes())
        archive.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    verify_zip(out)
    return {'path':str(out),'kind':kind,'files':len(entries),'bytes':out.stat().st_size,'uncompressed_bytes':total,'sha256':sha(out.read_bytes())}

def verify_zip(path: Path|io.BytesIO) -> dict:
    with zipfile.ZipFile(path) as archive:
        names=archive.namelist()
        if len(names)!=len(set(names)):raise ValueError('Duplicate archive member')
        total=0
        for entry in archive.infolist():
            safe(entry.filename);total+=entry.file_size
            if stat.S_ISLNK(entry.external_attr>>16):raise ValueError('Archive symlink')
        if total>MAX_BYTES:raise ValueError('Archive exceeds verification bound')
        if 'visionleak/LOCAL-SNAPSHOT.json' in names:
            snapshot=json.loads(archive.read('visionleak/LOCAL-SNAPSHOT.json'))
            if snapshot.get('status')!='local-unpublished-snapshot':raise ValueError('Unknown Core snapshot status')
            expected={'visionleak/'+n:h for n,h in snapshot['files'].items()}
            if set(names)!={'visionleak/LOCAL-SNAPSHOT.json',*expected}:raise ValueError('Core snapshot inventory differs')
            for name,h in expected.items():
                if sha(archive.read(name))!=h:raise ValueError('Core snapshot digest mismatch')
            return {'status':'passed','kind':'local-core-snapshot','files':len(expected),'nested':[]}
        manifest=json.loads(archive.read('MANIFEST.json'))
        if manifest['format']!=FORMAT:raise ValueError('Unknown manifest format')
        if set(names)!={'MANIFEST.json',*manifest['files']}:raise ValueError('Archive inventory differs')
        nested=[]
        for name,expected in manifest['files'].items():
            data=archive.read(name)
            if sha(data)!=expected:raise ValueError('Archive member digest mismatch: '+name)
            if name.endswith('.zip'):nested.append(verify_zip(io.BytesIO(data)))
        return {'status':'passed','kind':manifest['kind'],'files':len(manifest['files']),'nested':nested}

def main() -> None:
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['source','evidence','bundle','verify'])
    p.add_argument('--out',type=Path);p.add_argument('--archive',type=Path);p.add_argument('--source',type=Path);p.add_argument('--evidence',type=Path);p.add_argument('--closeout',type=Path)
    p.add_argument('--core',type=Path,help='Optional immutable local Core snapshot to include in bundle')
    a=p.parse_args()
    if a.action=='verify':
        if a.archive is None:p.error('--archive required')
        print(json.dumps(verify_zip(a.archive)));return
    if a.out is None:p.error('--out required')
    metadata={'version':'0.2.0','date':'2026-11-09','publication':'not_published; local handoff only','license':'Project license not selected; third-party terms remain applicable','credentials_included':False}
    if a.action=='source':files=source_files(ROOT)
    elif a.action=='evidence':
        if a.closeout is None:p.error('--closeout required')
        files={}
        for base in ('reports/multiturn-investigation/live-080-v1','reports/investigation-value/independent-v1',
                     'runs/multiturn-080-live-v1','runs/i03-independent-v1','reports/core-080-integration'):
            files.update(files_under(ROOT,base))
        files.update(files_under(ROOT,str(a.closeout.relative_to(ROOT)/'frozen-experiment-source')))
        for name in ('README.md','receipt.json'):
            path=ROOT/'reports/local-workbench'/name
            if path.exists():files[path.relative_to(ROOT).as_posix()]=path
        for path in (ROOT/'reports/local-workbench').glob('*.jpg'):files[path.relative_to(ROOT).as_posix()]=path
        for path in (ROOT/'reports/logs').glob('*.log'):
            if any(word in path.name for word in ('live080','i03-development','i03-independent','i03-closeout')):files[path.relative_to(ROOT).as_posix()]=path
        metadata['scope']='Byte-preserved I02/I03 inputs, scorer truth, all results, actual model traces, receipts and execution-time source. No API keys/private consents/dependency installs; original absolute paths retained as provenance, not rewritten.'
    else:
        if not a.source or not a.evidence or not a.closeout:p.error('--source --evidence --closeout required')
        files={'packages/'+a.source.name:a.source,'packages/'+a.evidence.name:a.evidence}
        if a.core:
            verify_zip(a.core)
            files['packages/'+a.core.name]=a.core
        for base in ('clean','validation'):
            for name,path in files_under(a.closeout,base).items():files['closeout/'+name]=path
        for name in ('DELIVERY.md','receipt.json','before.json','checksums.json','source-changes.json','LICENSE_STATUS.md','VERIFY.md'):
            if (a.closeout/name).exists():files['closeout/'+name]=a.closeout/name
        files['verify_delivery.py']=Path(__file__)
    print(json.dumps(write_zip(a.out,a.action,files,metadata),ensure_ascii=False))

if __name__=='__main__':main()
