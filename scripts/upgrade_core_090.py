"""Install the reviewed local 0.9 snapshot, preserving the 0.8 dependency. No upstream writes."""
from pathlib import Path
import hashlib,json,subprocess,sys,zipfile
ROOT=Path(__file__).resolve().parents[1]
def sha(data):return hashlib.sha256(data).hexdigest()
def main():
    evidence=ROOT/'reports/core-090-adaptation';meta=json.loads((evidence/'snapshot.json').read_text())
    archive=ROOT/'.cache/visionleak-0.9.0-local-snapshot.zip'
    if sha(archive.read_bytes())!=meta['archive_sha256']:raise ValueError('Local snapshot archive mismatch')
    caps=json.loads((evidence/'candidate-capabilities.json').read_text())
    if caps['version']!='0.9.0':raise ValueError('Unexpected candidate version')
    with zipfile.ZipFile(archive) as z:
        if set(z.namelist())!={'visionleak/'+n for n in meta['files']}|{'visionleak/LOCAL-SNAPSHOT.json'}:raise ValueError('Snapshot inventory mismatch')
        for n,h in meta['files'].items():
            if sha(z.read('visionleak/'+n))!=h:raise ValueError('Snapshot member mismatch')
    lock=json.loads((evidence/'previous-core.lock.json').read_text())
    for key in ('release_url','source_archive_download_url','github_ci_url','mooncakes_package_sha256','mooncakes_version','mooncakes_clean_import_backends'):lock.pop(key,None)
    lock.update(status='local-unpublished-snapshot',version='0.9.0',commit=meta['origin_git_head'],commit_is_exact_source=False,tag=None,
        source_archive=archive.name,source_archive_sha256=meta['archive_sha256'],compiled_artifact_sha256=meta['files']['dist/visionleak.js'],
        source_digest=meta['source_digest'],registry_status='not_verified_for_local_snapshot',github_assets_download_verified=False,
        adapter_contract='vli-cli-core-0.9-conservative-v1',verification_receipt='reports/core-090-adaptation/receipt.json',
        capabilities_snapshot_sha256=sha((evidence/'candidate-capabilities.json').read_bytes()),
        installation_method='hash_locked_local_snapshot_then_npm_ci',local_snapshot_manifest='reports/core-090-adaptation/snapshot.json')
    current=json.loads((ROOT/'core.lock.json').read_text());target=ROOT/'.deps/visionleak-core'
    if current['version']!='0.8.0':raise ValueError('Migration requires unchanged 0.8 baseline; do not overwrite')
    old=ROOT/'.deps/visionleak-core-080-before-090'
    if old.exists():raise ValueError('Preserved installation exists; refusing overwrite')
    target.rename(old)
    seed={'source_digest':meta['source_digest'],'node':'v'+(ROOT/'.node-version').read_text().strip(),'files':{n:h for n,h in meta['files'].items() if n.split('/')[0] in ('tools','core','demo','dist') or n in ('package.json','package-lock.json','LICENSE')}}
    (ROOT/'core.lock.json').write_text(json.dumps(lock,indent=2)+'\n');(ROOT/'core.runtime.lock.json').write_text(json.dumps(seed,indent=2)+'\n')
    (ROOT/'core-capabilities.json').write_bytes((evidence/'candidate-capabilities.json').read_bytes())
    subprocess.run([sys.executable,str(ROOT/'scripts/bootstrap_core.py'),'--archive',str(archive),'--migrate-runtime','--receipt',str(evidence/'runtime-migration.json')],check=True,timeout=240)
if __name__=='__main__':main()
