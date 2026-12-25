"""Actual pinned Core runs; controlled worker failures are labelled as such."""
import json,hashlib
from pathlib import Path

import pytest

from visionleak_investigator.common import PROJECT, read_json
from visionleak_investigator.core import CoreAdapter, execute, phase_allocation
from visionleak_investigator.demo import make_task
from visionleak_investigator.integrity import verify_run
from visionleak_investigator.workflow import run_task


def test_independent_phases_share_one_reservation(tmp_path):
    task, registry = make_task(tmp_path/'fixture')
    task['limits']['max_comparisons_total'] = 20
    result = run_task(task, registry, tmp_path/'run', profiles=['base', 'all'])
    assert result['budget']['spent']['comparisons'] <= 20
    first = result['coverage']['profiles']['base']
    assert first['phases']['deterministic']['complete']
    assert first['complete']
    supplement = result['coverage']['profiles']['all']
    assert not supplement['complete'] and result['state'] == 'PARTIAL'
    for entry in result['budget']['entries']:
        assert not entry.get('overrun')
    verify_run(tmp_path/'run', recompute_identity=True)


def test_fingerprint_cache_semantics_and_charging(tmp_path):
    task, registry = make_task(tmp_path/'fixture', seed=int(hashlib.sha256(str(tmp_path).encode()).hexdigest()[:12],16))
    cold = run_task(task, registry, tmp_path/'cold', profiles=['base'])
    task['core_options'] = {'use_cache': True}
    warmup = run_task(task, registry, tmp_path/'warmup', profiles=['base'])
    warm = run_task(task, registry, tmp_path/'warm', profiles=['base'])
    a, b = cold['coverage']['profiles']['base'], warm['coverage']['profiles']['base']
    assert a['audit_id'] == b['audit_id']
    assert b['cache']['hits'] == 6
    for key in ('comparisons', 'index_operations', 'decoded_pixels'):
        assert a['cost'][key] == b['cost'][key]
    # Different transform configuration cannot reuse base fingerprints.
    altered = run_task(task, registry, tmp_path/'altered', profiles=['base', 'all'])
    assert altered['coverage']['profiles']['all']['cache']['misses'] > 0


@pytest.mark.parametrize('fault', ['missing_dependency', 'worker_timeout', 'work_budget', 'none'])
def test_orb_preserves_deterministic_report(tmp_path, fault):
    task, registry = make_task(tmp_path/'fixture')
    dataset = Path(registry['datasets'][task['dataset_ref']])
    adapter = CoreAdapter()
    allocation = {**phase_allocation('orb', 100000, 1600000), 'decoded_pixels': 1000000,
                  'orb_pixels': 1000000, 'orb_comparisons': 100000000, 'orb_pair_checks': 100}
    argv = adapter.audit_argv(dataset, tmp_path/'tool/output', 'orb', task['limits'], allocation)
    interpreter = PROJECT/'.venv-orb/bin/python'
    if fault == 'missing_dependency':
        interpreter = tmp_path/'absent-python'
    elif fault == 'worker_timeout':
        argv[argv.index('--max-orb-milliseconds')+1] = '1'
    elif fault == 'work_budget':
        argv[argv.index('--max-orb-pair-checks')+1] = '0'
    if not interpreter.exists() and fault != 'missing_dependency':
        pytest.skip('Optional pinned ORB environment not installed')
    call = execute(argv, PROJECT, tmp_path/'tool', 75, orb_python=interpreter)
    raw = read_json(tmp_path/'tool/output/report.json')
    adapter.inspect_report(tmp_path/'tool/output/report.json', dataset)
    assert raw['phases']['deterministic']['complete']
    assert any(p['evidence'] == 'byte-identical' for p in raw['pairs'])
    if fault == 'none':
        assert call['exit_code'] == 0 and raw['phases']['orb']['complete']
    else:
        assert call['exit_code'] == 2 and not raw['phases']['orb']['complete']
        assert raw['phases']['orb']['reason'].startswith('ORB_')


def test_orb_requires_explicit_opt_in_and_independent_budget(tmp_path):
    task, registry = make_task(tmp_path/'fixture')
    denied = run_task(task, registry, tmp_path/'denied', profiles=['base', 'orb'])
    assert 'orb' not in denied['coverage']['profiles']
    assert any('opt-in' in issue for issue in denied['issues'])
    task['core_options'] = {'enable_orb': True}
    denied = run_task(task, registry, tmp_path/'zero', profiles=['base', 'orb'])
    assert 'orb' not in denied['coverage']['profiles']
    task['limits'].update(max_orb_comparisons_total=1000000, max_orb_pair_checks_total=100,
                          max_orb_pixels_total=1000000)
    if not (PROJECT/'.venv-orb/bin/python').exists():
        pytest.skip('Optional pinned ORB environment not installed')
    result = run_task(task, registry, tmp_path/'enabled', profiles=['base', 'orb'])
    assert 'orb' in result['coverage']['profiles']
    assert result['budget']['spent']['orb_pixels'] > 0
    assert result['budget']['spent']['decoded_pixels'] >= 3*6*96*96
    verify_run(tmp_path/'enabled', recompute_identity=True)


def test_real_orb_controlled_cancellation_retains_exact_evidence(tmp_path):
    if not (PROJECT/'.venv-orb/bin/python').exists():
        pytest.skip('Cancellation integration requires the optional pinned ORB environment')
    task,registry=make_task(tmp_path/'fixture')
    script="""import {runAudit} from './.deps/visionleak-core/tools/cli.mjs';
    const controller=new AbortController(); controller.abort();
    const {report}=await runAudit({root:process.argv[1],out:process.argv[2],options:{includeOrb:true},signal:controller.signal});
    console.log(JSON.stringify({phase:report.phases.orb,exact:report.pairs.filter(p=>p.evidence==='byte-identical').length}));"""
    result=execute(['node','--input-type=module','-e',script,
                    registry['datasets'][task['dataset_ref']],str(tmp_path/'call/output')],PROJECT,
                   tmp_path/'call',30,orb_python=PROJECT/'.venv-orb/bin/python')
    value=read_json(tmp_path/'call/stdout.log')
    assert result['exit_code']==0 and value['phase']['reason']=='ORB_CANCELLED'
    assert not value['phase']['complete'] and value['exact']>0


def test_artifact_only_read_survives_source_relocation(tmp_path):
    task,registry=make_task(tmp_path/'fixture');run=tmp_path/'run'
    original=run_task(task,registry,run,profiles=['base'])
    Path(registry['datasets'][task['dataset_ref']]).rename(tmp_path/'relocated-images')
    assert verify_run(run,check_input=False)==original
    with pytest.raises(ValueError,match='Dataset is not directory'):verify_run(run)
