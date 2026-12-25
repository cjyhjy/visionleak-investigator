"""Real-Core service acceptance; browser layout has separate evidence."""
import copy
from pathlib import Path

import pytest

from visionleak_investigator.common import read_json, digest
from visionleak_investigator.demo import make_task
from visionleak_investigator.workflow import run_task
from visionleak_investigator.workbench import Workbench


def test_workbench_revision_stale_and_idempotence(tmp_path):
    task,registry=make_task(tmp_path/'fixture')
    task.update(goal='unspecified',goal_confirmed=False,goal_evidence_refs=[])
    task['limits']['max_tool_calls']=40
    runs=tmp_path/'runs';run=runs/'demo';run_task(task,registry,run,profiles=['base'])
    app=Workbench(runs);view=app.view('demo')
    request={'id':'demo','report_digest':view['report_digest'],'request_id':'answer-1',
             'operation':'answers','payload':{'actor':'scripted reviewer','goal':'content_audit'}}
    saved=app.mutate(request);assert saved['status']=='saved'
    assert app.mutate(request)['status']=='replayed'
    with pytest.raises(ValueError,match='different input'):app.mutate({**request,'payload':{'actor':'other','goal':'content_audit'}})
    with pytest.raises(ValueError,match='Stale'):app.mutate({**request,'request_id':'stale'})
    view=app.view('demo')
    app.mutate({'id':'demo','report_digest':view['report_digest'],'request_id':'continue-1',
                'operation':'continue','payload':{'mode':'coverage-rules-v3'}})
    view=app.view('demo');assert set(view['coverage']['profiles'])=={'base','all'}
    assert view['evidence'] and view['reviews']
    row=view['reviews'][0]
    app.mutate({'id':'demo','report_digest':view['report_digest'],'request_id':'review-1',
               'operation':'review','payload':{'reviewer':'scripted fixture','created_at':'2026-11-08T17:00:00+00:00',
                 'dataset_manifest_digest':view['coverage']['input_manifest_digest'],'audit_id':row['audit_id'],
                 'pair_ref':row['pair_ref'],'decision':'unsure','reason':'Engineering fixture, not a human study'}})
    assert app.view('demo')['reviews'][0]['status']=='unsure'
    latest,_=app.latest('demo')
    assert latest!=run and read_json(run/'report.json')['task']['goal']=='unspecified'
    assert app.asset('demo',app.view('demo')['report_digest'],'report.html').is_file()
    with pytest.raises(ValueError):app.asset('demo',app.view('demo')['report_digest'],'registry.private.json')
    with pytest.raises(ValueError):app.asset('demo',app.view('demo')['report_digest'],'../../task.json')
    with pytest.raises(ValueError):app.view('../../fixture')


def test_workbench_unknown_operation_cannot_change_paths(tmp_path):
    task,registry=make_task(tmp_path/'fixture');runs=tmp_path/'runs'
    run_task(task,registry,runs/'demo',profiles=['base']);app=Workbench(runs)
    v=app.view('demo')
    with pytest.raises(ValueError,match='Unknown operation'):
        app.mutate({'id':'demo','report_digest':v['report_digest'],'request_id':'x','operation':'shell','payload':{}})
