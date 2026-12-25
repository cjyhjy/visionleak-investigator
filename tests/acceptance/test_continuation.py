"""Multi-round host acceptance with real Core and explicitly scripted planners."""
import json
from pathlib import Path

import pytest

from visionleak_investigator.common import read_json, file_hash
from visionleak_investigator.controller import PlannerReply
from visionleak_investigator.demo import make_task
from visionleak_investigator.interaction import resume_run, continue_run
from visionleak_investigator.integrity import verify_run
from visionleak_investigator.workflow import run_task, run_scripted_task


def reply(kind, **parameters):
    return PlannerReply(json.dumps({'action_type':kind,'reason':'Scripted engineering acceptance',
                                   'evidence_refs':[],'parameters':parameters}),
                        cost_usd='0',input_tokens=1,output_tokens=1)


def test_answers_enable_supplement_without_repeating_base(tmp_path):
    task,registry=make_task(tmp_path/'fixture')
    task.update(goal='unspecified',goal_confirmed=False,goal_evidence_refs=[])
    run=tmp_path/'run'
    initial=run_task(task,registry,run,profiles=['base'])
    answered=resume_run(run,{'actor':'scripted fixture','goal':'content_audit'})
    assert answered['budget']['spent']['audit_runs']==1
    result=continue_run(run)
    assert set(result['coverage']['profiles'])=={'base','all'}
    assert result['budget']['spent']['audit_runs']==2
    assert result['revision']['core_reexecuted']
    assert result['coverage']['profiles']['base']==initial['coverage']['profiles']['base']
    assert continue_run(run)==result
    verify_run(Path(result['revision']['path']),recompute_identity=True)


def test_scripted_multi_round_budget_and_goal_field_clarification(tmp_path):
    task,registry=make_task(tmp_path/'fixture')
    task['limits']['max_tool_calls']=64  # Declared before initial execution; never enlarged on resume.
    csv=tmp_path/'fixture/samples.csv'
    csv.write_text('file_id,relative_path,image_split,entity_id\na,train/001.png,train,same\nb,test/002.png,test,same\n')
    registry['documents']['samples']={'path':str(csv),'sha256':file_hash(csv)}
    task.update(goal='unspecified',goal_confirmed=False,goal_evidence_refs=[],metadata_ref='samples')
    run=tmp_path/'run'
    initial=run_scripted_task(task,registry,run,request=lambda _:reply('request_clarification',question_code='clarify_goal',question='What is the goal?'))
    assert initial['state']=='WAITING_USER'
    resume_run(run,{'actor':'scripted fixture','goal':'new_entity_generalization'})
    second=continue_run(run,mode='scripted_test_only',request_id='round-2',request=lambda p:reply('request_clarification',question_code='clarify_entity_key',question='Which entity field?'))
    assert second['state']=='WAITING_USER'
    assert second['planning']['accounting']['requests_reserved']==2
    resume_run(run,{'actor':'scripted fixture','entity_key':'entity_id'})
    def final_round(payload):
        obs=payload['observation']
        assert obs['goal_confirmed'] and obs['entity_key_confirmed']
        return reply('check_groups',metadata_ref='metadata-1',entity_key='confirmed-entity-column') if obs['planner_budget']['requests_reserved']==2 else reply('finalize',reason_code='supported_scope_exhausted')
    final=continue_run(run,mode='scripted_test_only',request_id='round-3',request=final_round)
    assert any(c['claim_type']=='goal_conflict' for c in final['claims'])
    assert final['budget']['spent']['audit_runs']==1
    assert final['planning']['accounting']['requests_reserved']==4
    verify_run(Path(final['revision']['path']),recompute_identity=True)


def test_input_change_and_zero_budget_do_not_start_round(tmp_path):
    task,registry=make_task(tmp_path/'fixture')
    run=tmp_path/'run';run_task(task,registry,run,profiles=['base'])
    image=Path(registry['datasets'][task['dataset_ref']])/'test/002.png'
    image.write_bytes(b'changed')
    with pytest.raises(ValueError,match='Input changed'):continue_run(run)
    task,registry=make_task(tmp_path/'no-budget-fixture')
    task['limits']['max_tool_calls']=5
    limited=tmp_path/'limited';old=run_task(task,registry,limited,profiles=['base'])
    with pytest.raises(ValueError,match='Finalization budget'):continue_run(limited)
    assert read_json(limited/'ledger.json')==old['budget']


def test_cumulative_model_limit_rejects_further_request(tmp_path):
    task,registry=make_task(tmp_path/'fixture');task['limits']['max_llm_requests']=1
    run=tmp_path/'run'
    run_scripted_task(task,registry,run,request=lambda _:reply('finalize',reason_code='supported_scope_exhausted'))
    count=[]
    result=continue_run(run,mode='scripted_test_only',request=lambda p:count.append(p))
    assert not count and result['state']=='PARTIAL'
    assert result['planning']['accounting']['requests_reserved']==1
    assert result['budget']['spent']['audit_runs']==1


def test_remote_continuation_requires_explicit_scope(tmp_path):
    task,registry=make_task(tmp_path/'fixture');run=tmp_path/'run'
    run_task(task,registry,run,profiles=['base'])
    config=tmp_path/'consent.json';config.write_text('{}')
    with pytest.raises(ValueError,match='does not cover continuation'):
        continue_run(run,mode='agent',provider_config=config)


def test_stubbed_remote_continuation_keeps_original_session_and_total_budget(tmp_path,monkeypatch):
    # Transport stubs only. This test never reads a key or sends a model request.
    from test_deepseek import setup,response
    from visionleak_investigator import deepseek
    from visionleak_investigator.common import digest,write_json
    task,registry,config=setup(tmp_path,monkeypatch)
    task.update(goal='unspecified',goal_confirmed=False,goal_evidence_refs=[])
    task['limits'].update(max_tool_calls=64,max_llm_requests=3)
    consent=read_json(config);consent['continuation_allowed']=True
    consent['task_bindings']=[{'task_digest':digest(task),'registry_digest':digest(registry)}]
    write_json(config,consent)
    calls=[]
    def post(body,key):
        calls.append(body)
        if len(calls)==1:return response('request_clarification',question_code='clarify_goal',question='Which goal?')
        if len(calls)==2:return response('run_audit',profile='all')
        return response()
    monkeypatch.setattr(deepseek,'post_json',post)
    run=tmp_path/'run';initial=run_task(task,registry,run,mode='agent',provider_config=config)
    resume_run(run,{'actor':'stub fixture broker','goal':'content_audit'})
    result=continue_run(run,mode='agent',provider_config=config)
    assert len(calls)==result['budget']['spent']['llm_requests']==3
    assert result['planning']['accounting']['requests_reserved']==3
    assert result['provider']['session_binding']==initial['provider']['session_binding']
    assert result['provider']['authorization_origin']==initial['provider']['task_binding']
    assert result['provider']['task_binding']!=initial['provider']['task_binding']
    assert result['budget']['spent']['audit_runs']==2
    verify_run(Path(result['revision']['path']),recompute_identity=True)


def test_interrupted_round_recovers_original_model_binding_without_replay(tmp_path):
    from visionleak_investigator.recovery import recover_interrupted
    task,registry=make_task(tmp_path/'fixture');task['limits']['max_tool_calls']=64
    task.update(goal='unspecified',goal_confirmed=False,goal_evidence_refs=[])
    run=tmp_path/'run'
    run_scripted_task(task,registry,run,request=lambda _:reply('request_clarification',question_code='clarify_goal',question='Goal?'))
    resume_run(run,{'actor':'scripted fixture','goal':'content_audit'})
    result=continue_run(run,mode='scripted_test_only',request=lambda _:reply('finalize',reason_code='supported_scope_exhausted'))
    target=Path(result['revision']['path'])
    (target/'report.json').unlink();(target/'report.html').unlink()  # Controlled crash injection in tmp fixture only.
    recovered=recover_interrupted(target)
    assert recovered['state']=='PARTIAL' and not recovered['revision']['core_reexecuted']
    assert recovered['planning']['accounting']['requests_reserved']==2
    assert recovered['budget']['spent']['audit_runs']==result['budget']['spent']['audit_runs']
    verify_run(target,recompute_identity=True)
