"""Setup-only safety checks; actual locked 119-MiB download is separate evidence."""
import hashlib
import importlib.util
import io
from pathlib import Path
import pytest
from visionleak_investigator.common import PROJECT

def fetcher():
    spec=importlib.util.spec_from_file_location('vli_release_download',PROJECT/'scripts/fetch_core.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

@pytest.mark.parametrize('fault',['digest','size','non_tls'])
def test_failed_download_is_not_published_and_temporary_removed(tmp_path,monkeypatch,fault):
    module=fetcher();payload=b'locked-source'
    class Response(io.BytesIO):url='http://untrusted.invalid' if fault=='non_tls' else 'https://release-assets.githubusercontent.com/source'
    monkeypatch.setattr(module.urllib.request,'urlopen',lambda *a,**kw:Response(payload))
    lock={'source_archive_download_url':'https://github.com/cjyhjy/moonbit-visionleak/releases/download/v0.8.0/source.zip',
          'source_archive_sha256':'0'*64 if fault=='digest' else hashlib.sha256(payload).hexdigest()}
    with pytest.raises(ValueError):module.fetch_release(lock,tmp_path/'source.zip',max_bytes=3 if fault=='size' else 100)
    assert list(tmp_path.iterdir())==[]

def test_success_is_exclusive_and_cannot_overwrite(tmp_path,monkeypatch):
    module=fetcher();payload=b'locked-source'
    class Response(io.BytesIO):url='https://release-assets.githubusercontent.com/source'
    monkeypatch.setattr(module.urllib.request,'urlopen',lambda *a,**kw:Response(payload))
    lock={'source_archive_download_url':'https://github.com/cjyhjy/moonbit-visionleak/releases/download/v0.8.0/source.zip','source_archive_sha256':hashlib.sha256(payload).hexdigest()}
    result=module.fetch_release(lock,tmp_path/'source.zip')
    assert result['bytes']==len(payload) and (tmp_path/'source.zip').read_bytes()==payload
    with pytest.raises(ValueError,match='Destination exists'):module.fetch_release(lock,tmp_path/'source.zip')
    assert (tmp_path/'source.zip').read_bytes()==payload


def test_local_snapshot_never_attempts_public_download(tmp_path,monkeypatch):
    module=fetcher()
    def forbidden(*args,**kwargs):raise AssertionError('Local snapshot must not contact a release URL')
    monkeypatch.setattr(module.urllib.request,'urlopen',forbidden)
    with pytest.raises(ValueError,match='local snapshot'):
        module.fetch_release({'status':'local-unpublished-snapshot'},tmp_path/'core.zip')
    assert not (tmp_path/'core.zip').exists()
