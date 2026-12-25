"""Explicit, resumable installation of the reviewed 0.8.0 release.

Requires a downloaded archive and saved public GitHub release/tag API responses.
Never runs during an audit and never modifies the upstream Core checkout.
"""
from pathlib import Path
import hashlib
import json
import shutil
import stat
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'reports/core-080-integration'
ARCHIVE = ROOT / '.deps/visionleak-0.8.0.zip'
COMMIT = 'a66c773622b86d54b333e534900ef501a600a1c1'
ARCHIVE_SHA = 'eea07e314504f2e63a35f5bc7fe8ab071a26cece750a9e93d11bc0b1f7724127'
ARTIFACT_SHA = '5e8f83e3f09afd11393a3218e3e5ddbd8e66c90702059f85feaf36aea3fcd856'
SOURCE_SHA = 'f36c847f692395d7e61a8400b6bacddb7b0409cf6ac0077ead5103ce16bc766a'


def sha(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main() -> None:
    release = json.loads((EVIDENCE / 'release-api.json').read_text())
    tag = json.loads((EVIDENCE / 'tag-api.json').read_text())
    asset = next(a for a in release['assets'] if a['name'] == ARCHIVE.name)
    if (release['draft'] or release['prerelease'] or release['tag_name'] != 'v0.8.0'
            or tag['object'] != {'sha': COMMIT, 'type': 'commit',
                                'url': f'https://api.github.com/repos/cjyhjy/moonbit-visionleak/git/commits/{COMMIT}'}
            or asset['digest'] != 'sha256:' + ARCHIVE_SHA or sha(ARCHIVE) != ARCHIVE_SHA):
        raise ValueError('Reviewed public release/archive binding mismatch')
    target = ROOT / '.deps/visionleak-core'
    old = ROOT / '.deps/visionleak-core-060'
    for name in ('core.lock.json', 'core.runtime.lock.json', 'core-capabilities.json'):
        backup = EVIDENCE / ('previous-' + name)
        if not backup.exists():
            shutil.copyfile(ROOT / name, backup)
    lock = json.loads((EVIDENCE / 'previous-core.lock.json').read_text())
    if not old.exists():
        if json.loads((ROOT / 'core.lock.json').read_text())['version'] != '0.6.0':
            raise ValueError('Expected reviewed 0.6.0 migration baseline')
        target.rename(old)
    if not target.exists():
        staging = ROOT / '.deps/core-080-staging'
        staging.mkdir(exist_ok=False)
        with zipfile.ZipFile(ARCHIVE) as archive:
            for entry in archive.infolist():
                path = Path(entry.filename)
                if (not entry.filename.startswith('visionleak/') or path.is_absolute()
                        or '..' in path.parts or stat.S_ISLNK(entry.external_attr >> 16)):
                    raise ValueError('Unsafe archive member')
            archive.extractall(staging)
        (staging / 'visionleak').rename(target)
        staging.rmdir()
    if sha(target / 'dist/visionleak.js') != ARTIFACT_SHA:
        raise ValueError('Compiled artifact mismatch')
    # Seed a source-only runtime lock directly from the approved archive, before
    # executing any release code. Normal platform migration still forbids source changes.
    files = {}
    with zipfile.ZipFile(ARCHIVE) as archive:
        for entry in archive.infolist():
            name = entry.filename.removeprefix('visionleak/')
            if entry.is_dir():
                continue
            if name.split('/')[0] in ('tools', 'core', 'demo', 'dist') or name in ('package.json', 'package-lock.json', 'LICENSE'):
                files[name] = hashlib.sha256(archive.read(entry)).hexdigest()
    seed = {'source_digest': SOURCE_SHA, 'node': 'v' + (ROOT / '.node-version').read_text().strip(), 'files': files}
    seed_path = EVIDENCE / 'approved-source-runtime.json'
    if not seed_path.exists():
        seed_path.write_text(json.dumps(seed, indent=2) + '\n')
    lock.update(version='0.8.0', commit=COMMIT, tag='v0.8.0', source_archive=ARCHIVE.name,
                source_archive_sha256=ARCHIVE_SHA, compiled_artifact_sha256=ARTIFACT_SHA,
                source_digest=SOURCE_SHA, adapter_contract='vli-cli-core-0.8-v1',
                report_identity_version='vl-report-sha256-v3', mooncakes_version='0.8.0',
                mooncakes_package_sha256='1c62e462f433f7d1705138e9c8a3ee27c900357f0ff94081b37d7b53738c2b71',
                release_url=release['html_url'], source_archive_download_url=asset['browser_download_url'],
                github_ci_url='https://github.com/cjyhjy/moonbit-visionleak/actions/runs/41789015910',
                verification_receipt='reports/core-080-integration/release-verification.json')
    for key in ('verified_at', 'capabilities_snapshot_sha256'):
        lock.pop(key, None)
    current = json.loads((ROOT / 'core.lock.json').read_text())
    if current['version'] == '0.6.0':
        (ROOT / 'core.lock.json').write_text(json.dumps(lock, indent=2) + '\n')
        (ROOT / 'core.runtime.lock.json').write_text(json.dumps(seed, indent=2) + '\n')
    subprocess.run(['npm', 'ci', '--prefix', str(target), '--cache', str(ROOT / '.cache/npm'),
                    '--ignore-scripts', '--bin-links=false', '--no-audit', '--no-fund'], check=True, timeout=180)
    subprocess.run([sys.executable, str(ROOT / 'scripts/pin_core.py'), '--migrate-runtime',
                    '--receipt', str(EVIDENCE / 'runtime-migration.json')], check=True, timeout=60)
    caps = subprocess.check_output(['node', str(target / 'tools/cli.mjs'), 'capabilities'], timeout=30)
    parsed = json.loads(caps)
    if parsed['version'] != '0.8.0' or parsed['engine']['artifactSha256'] != ARTIFACT_SHA:
        raise ValueError('Capabilities release binding mismatch')
    (ROOT / 'core-capabilities.json').write_text(json.dumps(parsed, indent=2) + '\n')
    lock['report_identity_version'] = parsed['report']['identityVersion']
    lock['capabilities_snapshot_sha256'] = sha(ROOT / 'core-capabilities.json')
    (ROOT / 'core.lock.json').write_text(json.dumps(lock, indent=2) + '\n')
    (EVIDENCE / 'release-verification.json').write_text(json.dumps({
        'status': 'passed', 'commit': COMMIT, 'archive_sha256': ARCHIVE_SHA,
        'artifact_sha256': ARTIFACT_SHA, 'source_digest': SOURCE_SHA,
        'origin': asset['browser_download_url'], 'previous_installation': str(old),
        'scope': 'Public API binding, downloaded archive, installed source/runtime; no upstream writes.'
    }, indent=2) + '\n')


if __name__ == '__main__':
    main()
