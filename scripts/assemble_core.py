"""Reconstruct the unmodified MIT-licensed upstream snapshot before extraction."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def assemble(root: Path, target: Path) -> None:
    expected = json.loads((root / 'core.lock.json').read_text())['source_archive_sha256']
    parts = sorted((root / 'vendor/core090').glob('*.part'))
    if [item.name for item in parts] != [f'{n:03d}.part' for n in range(36)]:
        raise ValueError('Missing or unexpected Core archive parts. Use a full repository checkout.')
    data = b''.join(item.read_bytes() for item in parts)
    if sha256(data).hexdigest() != expected:
        raise ValueError('Core parts failed the locked archive checksum')
    target.parent.mkdir(exist_ok=True, parents=True)
    if target.exists() and not target.is_symlink() and sha256(target.read_bytes()).hexdigest() == expected:
        return
    with target.open('xb') as dest:
        dest.write(data)


if __name__ == '__main__':
    assemble(Path(__file__).resolve().parents[1], Path(sys.argv[1]))
