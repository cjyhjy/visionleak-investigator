"""Actual local 0.9 Core compatibility; new search/cache interfaces remain gated."""
from pathlib import Path
import pytest
from visionleak_investigator.common import PROJECT,read_json,write_json
from visionleak_investigator.core import CoreAdapter
from visionleak_investigator.demo import make_task
from visionleak_investigator.workflow import run_task
from visionleak_investigator.integrity import verify_run

def test_local_snapshot_identity_and_capabilities():
    doctor=CoreAdapter().doctor();lock=read_json(PROJECT/'core.lock.json')
    assert doctor['core_version']=='0.9.0' and lock['status']=='local-unpublished-snapshot'
    assert lock['commit_is_exact_source'] is False and lock.get('source_archive_download_url') is None
    assert doctor['capabilities']['features']['orbApproximateRetrieval'] is True
    assert doctor['capabilities']['profiles']['orb']['featureCapPolicy'].startswith('retain first 800')

def test_orb_cache_request_does_not_enable_unaccepted_retrieval(tmp_path):
    if not (PROJECT/'.venv-orb/bin/python').exists():pytest.skip('Optional pinned ORB environment not installed')
    task,registry=make_task(tmp_path/'fixture');task['core_options']={'enable_orb':True,'use_cache':True}
    task['limits'].update(max_orb_comparisons_total=1000000,max_orb_pair_checks_total=100,max_orb_pixels_total=1000000)
    run=tmp_path/'run';run_task(task,registry,run,profiles=['base','orb']);verify_run(run,recompute_identity=True)
    calls=[read_json(p) for p in run.glob('tools/*/invocation.json')]
    orb=next(c for c in calls if '--include-orb' in c['argv'])
    assert '--cache' not in orb['argv'] and '--include-orb-retrieval' not in orb['argv']
    assert orb['argv'][orb['argv'].index('--max-orb-images')+1]=='512'
    output=Path(orb['argv'][orb['argv'].index('--out')+1]);raw=read_json(output/'report.json')
    phase=raw['phases']['orb'];timing=raw['timing']['orb']
    assert phase['pairChecks']==timing['executedPairChecks']
    assert phase['descriptorComparisons']==timing['executedDescriptorComparisons']
    raw['orbProfile']['retrieval']={'id':'unaccepted-search'};write_json(tmp_path/'unsupported.json',raw)
    with pytest.raises(ValueError,match='retrieval profile'):
        CoreAdapter().inspect_report(tmp_path/'unsupported.json',Path(registry['datasets'][task['dataset_ref']]))
