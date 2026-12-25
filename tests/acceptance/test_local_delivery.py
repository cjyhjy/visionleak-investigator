import importlib.util
import json
from pathlib import Path
import zipfile
import pytest
from visionleak_investigator.common import PROJECT

def module():
    spec=importlib.util.spec_from_file_location('local_delivery',PROJECT/'scripts/local_delivery.py')
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result

def test_archive_verifier_detects_tampering_and_unsafe_paths(tmp_path):
    m=module();payload=tmp_path/'data.txt';payload.write_text('sealed')
    m.write_zip(tmp_path/'good.zip','source',{'data.txt':payload},{})
    assert m.verify_zip(tmp_path/'good.zip')['status']=='passed'
    with zipfile.ZipFile(tmp_path/'good.zip') as original,zipfile.ZipFile(tmp_path/'bad.zip','w') as broken:
        for name in original.namelist():broken.writestr(name,b'changed' if name=='data.txt' else original.read(name))
    with pytest.raises(ValueError,match='digest mismatch'):m.verify_zip(tmp_path/'bad.zip')
    with zipfile.ZipFile(tmp_path/'unsafe.zip','w') as unsafe:unsafe.writestr('../escape','x')
    with pytest.raises(ValueError,match='Unsafe'):m.verify_zip(tmp_path/'unsafe.zip')

def test_source_inventory_excludes_current_credentials_and_private_consents(tmp_path):
    m=module();(tmp_path/'configs').mkdir();(tmp_path/'configs/policy.json').write_text('{}')
    (tmp_path/'configs/consent.private.json').write_text('{"private":true}')
    (tmp_path/'.env.local').write_text('DO_NOT_PACKAGE=secret')
    names=m.source_files(tmp_path)
    assert 'configs/policy.json' in names and not any('.private.' in n or '.env' in n for n in names)


def test_local_core_snapshot_is_verified_recursively(tmp_path):
    m=module();raw=b'local core source';manifest={'status':'local-unpublished-snapshot','files':{'tools/cli.mjs':m.sha(raw)}}
    core=tmp_path/'core.zip'
    with zipfile.ZipFile(core,'w') as z:
        z.writestr('visionleak/LOCAL-SNAPSHOT.json',json.dumps(manifest));z.writestr('visionleak/tools/cli.mjs',raw)
    assert m.verify_zip(core)['kind']=='local-core-snapshot'
    outer=tmp_path/'bundle.zip';m.write_zip(outer,'bundle',{'packages/core.zip':core},{})
    assert m.verify_zip(outer)['nested'][0]['kind']=='local-core-snapshot'
    with zipfile.ZipFile(tmp_path/'bad.zip','w') as z:
        z.writestr('visionleak/LOCAL-SNAPSHOT.json',json.dumps(manifest));z.writestr('visionleak/tools/cli.mjs',b'changed')
    with pytest.raises(ValueError,match='digest mismatch'):m.verify_zip(tmp_path/'bad.zip')
