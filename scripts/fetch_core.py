"""Explicit setup download of the locked public Core release; never used by audits."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import urllib.request

# 0.8.0's verified source ZIP exceeds 100 MiB. Keep a bounded setup download;
# authenticity still requires the exact locked SHA-256, not merely this size cap.
MAX_ARCHIVE_BYTES = 256 * 1024 * 1024


def fetch_release(lock: dict, out: Path, *, max_bytes: int = MAX_ARCHIVE_BYTES) -> dict:
    if lock.get('status') == 'local-unpublished-snapshot':
        raise ValueError('Core is a local snapshot: obtain the SHA-256 locked archive named in core.lock.json; no public release download is configured')
    url = lock['source_archive_download_url']
    if not url.startswith('https://github.com/cjyhjy/moonbit-visionleak/releases/download/'):
        raise ValueError('Unexpected release origin; review the source lock before downloading')
    if out.exists() or out.is_symlink():
        raise ValueError('Destination exists; use a fresh output path')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=out.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            sha = hashlib.sha256()
            size = 0
            with urllib.request.urlopen(url, timeout=60) as response:
                if not response.url.startswith('https://'):
                    raise ValueError('Non-TLS release redirect')
                while chunk := response.read(262144):
                    size += len(chunk)
                    if size > max_bytes:
                        raise ValueError('Release archive exceeds setup download limit')
                    sha.update(chunk)
                    stream.write(chunk)
            if sha.hexdigest() != lock['source_archive_sha256']:
                raise ValueError('Downloaded release archive digest mismatch')
            stream.flush()
            os.fsync(stream.fileno())
            os.link(temporary, out)  # Exclusive creation; no concurrent overwrite.
            return {'url': url, 'sha256': sha.hexdigest(), 'bytes': size, 'path': str(out)}
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(fetch_release(json.loads((root/'core.lock.json').read_text()), args.out)))
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc))
