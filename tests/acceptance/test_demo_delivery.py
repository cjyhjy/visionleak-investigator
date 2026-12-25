"""Transport contract only: no remote calls or credentials. Real local image engine."""
from pathlib import Path
import json
import runpy
import subprocess
import sys
from uuid import uuid4

import pytest

from visionleak_investigator.common import PROJECT, write_json
from visionleak_investigator import deepseek
from visionleak_investigator.workflow import run_task
from visionleak_investigator.interaction import resume_run, continue_run


def test_csv_skill(tmp_path):
    skill = PROJECT/'ecosystem/dataset-leakage-investigation'
    def call(path, goal):
        return subprocess.run([sys.executable, str(skill/'scripts/check.py'), str(path), '--goal',goal],
                              text=True,capture_output=True,timeout=10)
    for goal, expected in [('unknown',None),('new',2),('view',0)]:
        result = call(skill/'examples/parts.csv',goal)
        assert result.returncode == 0
        assert json.loads(result.stdout)['goal_conflicts'] == expected
        assert 'A17' not in result.stdout
    f = tmp_path/'sample.csv'
    f.write_text('entity_id,image_split\n,train\nX,test\n')
    assert not json.loads(call(f,'new').stdout)['complete']
    f.write_text('entity_id,image_split\nX,invalid\n')
    assert call(f,'new').returncode != 0


def test_offline_model_demo_contract(tmp_path,monkeypatch):
    pytest.importorskip('openjiuwen')
    task,registry,config=runpy.run_path(str(PROJECT/'scripts/model_demo.py'))['prepare']()
    assert config['session_limits']['max_llm_requests']==task['limits']['max_llm_requests']==12
    config['authorization']='synthetic transport fixture only'
    config['session_ledger']='runs/stub-'+uuid4().hex+'/session-ledger.json'
    cp=tmp_path/'consent.json'
    write_json(cp,config)
    monkeypatch.setattr(deepseek,'load_credentials',lambda _: 'test-placeholder')
    sent=[]
    def stub(body,key):
        encoded=json.dumps(body,ensure_ascii=False)
        assert all(s not in encoded for s in [str(PROJECT),task['request_text'],'A17-1.png','B42-3.png','base64,'])
        sent.append(True)
        kind,args=[
            ('request_clarification',dict(question_code='clarify_goal',question='请确认实验目标')),
            ('request_clarification',dict(question_code='clarify_entity_key',question='请确认实体字段')),
            ('check_groups',dict(entity_key='confirmed-entity-column',metadata_ref='metadata-1')),
            ('finalize',dict(reason_code='supported_scope_exhausted'))][len(sent)-1]
        payload=dict(action_type=kind,reason='STUB ONLY',parameters=args,evidence_refs=[])
        return dict(id='stub',model='deepseek-flash',usage=dict(prompt_tokens=200,completion_tokens=20,total_tokens=220),
                    choices=[dict(finish_reason='stop',message=dict(content=json.dumps(payload)))])
    monkeypatch.setattr(deepseek,'post_json',stub)
    out=tmp_path/'test-only'
    result=run_task(task,registry,out,mode='agent',provider_config=cp,use_sdk=True)
    for index,answer in enumerate([{'goal':'new_entity_generalization'},{'entity_key':'entity_id'}]):
        assert result['state']=='WAITING_USER',result['issues']
        resume_run(out,{'actor':'scripted unit test',**answer})
        result=continue_run(out,mode='agent',provider_config=cp,use_sdk=True,request_id=f'fixture-{index}')
    assert result['state']=='COMPLETED',result['issues']
    assert len(sent)==4 and result['budget']['spent']['audit_runs']==1
