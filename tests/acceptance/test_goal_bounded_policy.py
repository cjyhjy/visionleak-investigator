"""Stub transport with real Core; never presented as real model evidence."""
import csv,json
from pathlib import Path
import pytest
from visionleak_investigator import deepseek
from visionleak_investigator.common import digest,file_hash,read_json,write_json
from visionleak_investigator.workflow import run_task,run_coverage_baseline
from visionleak_investigator.integrity import verify_run
from test_deepseek import usage_setup,response


def setup_v3(tmp_path,monkeypatch,*,entity=False,confirmed=False,questions=2,comparisons=1000000):
    task,registry,cp=usage_setup(tmp_path,monkeypatch)
    task['limits'].update(max_tool_calls=40,max_llm_requests=16,max_agent_steps=16,max_questions=questions,max_comparisons_total=comparisons)
    if entity:
        task.update(goal='new_entity_generalization',metadata_ref='metadata',entity_key='private_person_column' if confirmed else None,
                    entity_key_confirmed=confirmed,entity_key_evidence_refs=['user.entity'] if confirmed else [])
        registry['confirmations']['user.local-task']['goal']=task['goal']
        if confirmed:registry['confirmations']['user.entity']={'kind':'user.entity_key_confirmation','entity_key':task['entity_key'],'actor':'test owner'}
        path=tmp_path/'metadata.csv'
        with path.open('w',newline='') as f:
            writer=csv.writer(f);writer.writerow(['file_id','relative_path','image_split','private_person_column'])
            root=Path(registry['datasets'][task['dataset_ref']])
            for i,p in enumerate(sorted(root.glob('*/*.png'))):writer.writerow([str(i),str(p.relative_to(root)),p.parent.name,'private-person-value'])
        registry['documents']['metadata']={'path':str(path),'sha256':file_hash(path)}
    config=read_json(cp);config['planner_policy']='coverage-v3';config['task_bindings']=[{'task_digest':digest(task),'registry_digest':digest(registry)}];write_json(cp,config)
    return task,registry,cp


def test_entity_field_prerequisite_is_independent_of_scan_scope(tmp_path,monkeypatch):
    task,registry,cp=setup_v3(tmp_path,monkeypatch,entity=True)
    def post(body,key):
        assert 'private_person_column' not in json.dumps(body) and 'private-person-value' not in json.dumps(body)
        scope=json.loads(body['messages'][1]['content'])['observation']['audit_scope']
        assert scope['missing']==[] and not scope['active']
        assert scope['requirements']['required_actions']==['clarify_entity_key'] and scope['requirements']['actionable']
        return response('request_clarification',question_code='clarify_entity_key',question='Which registered field identifies the entity?')
    monkeypatch.setattr(deepseek,'post_json',post)
    out=tmp_path/'run';r=run_task(task,registry,out,mode='agent',provider_config=cp)
    assert r['state']=='WAITING_USER' and r['questions'][0]['question_code']=='clarify_entity_key'
    assert r['questions'][0]['origin']=='authorized_model' and r['budget']['spent']['questions']==1
    verify_run(out,recompute_identity=True)


def test_premature_success_is_rejected_without_host_substituting_question(tmp_path,monkeypatch):
    task,registry,cp=setup_v3(tmp_path,monkeypatch,entity=True)
    monkeypatch.setattr(deepseek,'post_json',lambda *a:response())
    r=run_task(task,registry,tmp_path/'run',mode='agent',provider_config=cp)
    assert r['state']=='PARTIAL' and r['planning']['reason_code']=='guardrail_stop'
    assert 'goal prerequisite' in r['planning']['error'] and not r['questions']
    assert r['question_backlog'][0]['question_code']=='clarify_entity_key'


def test_zero_question_budget_stops_honestly_without_guardrail_or_overspend(tmp_path,monkeypatch):
    task,registry,cp=setup_v3(tmp_path,monkeypatch,entity=True,questions=0)
    def post(body,key):
        requirements=json.loads(body['messages'][1]['content'])['observation']['audit_scope']['requirements']
        assert not requirements['actionable'] and not requirements['complete']
        return response('finalize',reason_code='budget_exhausted')
    monkeypatch.setattr(deepseek,'post_json',post)
    r=run_task(task,registry,tmp_path/'run',mode='agent',provider_config=cp)
    assert r['state']=='PARTIAL' and r['planning']['reason_code']=='budget_exhausted'
    assert r['budget']['spent']['questions']==0


def test_confirmed_entity_interpretation_precedes_success(tmp_path,monkeypatch):
    task,registry,cp=setup_v3(tmp_path,monkeypatch,entity=True,confirmed=True);calls=[]
    def post(body,key):
        obs=json.loads(body['messages'][1]['content'])['observation'];calls.append(obs)
        if len(calls)==1:
            assert obs['audit_scope']['requirements']['required_actions']==['check_groups']
            return response('check_groups',metadata_ref=obs['metadata_ref'],entity_key=obs['entity_key'])
        assert obs['audit_scope']['requirements']['complete']
        return response()
    monkeypatch.setattr(deepseek,'post_json',post)
    r=run_task(task,registry,tmp_path/'run',mode='agent',provider_config=cp)
    assert r['state']=='COMPLETED' and len(calls)==2
    assert any(c['claim_type']=='goal_conflict' for c in r['claims'])


@pytest.mark.parametrize('cap',[20,10000])
def test_bounded_attempt_preserves_caps_verification_and_no_rescan(tmp_path,monkeypatch,cap):
    task,registry,cp=setup_v3(tmp_path,monkeypatch,comparisons=cap);sent=[]
    def post(body,key):
        scope=json.loads(body['messages'][1]['content'])['observation']['audit_scope'];sent.append(scope)
        chosen=next((p for p in ('all','transform','local') if scope['profiles'][p]['admissible']),None)
        if len(sent)==1:
            assert chosen=='all' and not scope['profiles']['all']['worst_case_fits']
        return response('run_audit',profile=chosen) if chosen else response('finalize',reason_code='budget_exhausted' if scope['missing'] else 'completed')
    monkeypatch.setattr(deepseek,'post_json',post)
    out=tmp_path/'agent';agent=run_task(task,registry,out,mode='agent',provider_config=cp)
    before=len(sent);rules=run_coverage_baseline(task,registry,tmp_path/'rules',policy='coverage-v3')
    assert len(sent)==before and rules['budget']['spent']['llm_requests']==0
    assert set(agent['coverage']['profiles'])==set(rules['coverage']['profiles'])=={'base','all'}
    for result in (agent,rules):
        assert result['budget']['spent']['comparisons']<=cap
        assert result['budget']['spent']['index_operations']<=task['limits']['max_index_operations_total']
        assert result['budget']['spent']['decoded_pixels']<=task['limits']['max_total_decoded_pixels']
        assert not any(e['overrun'] for e in result['budget']['entries'])
        assert all(v['state']=='passed' for v in result['coverage']['verification'].values())
    if cap==20:
        assert agent['state']=='PARTIAL' and not agent['coverage']['profiles']['all']['complete']
        assert len(sent)==2 and 'supplement_incomplete_no_automatic_rescan' in sent[-1]['profiles']['transform']['blocked_reasons']
    else:assert agent['state']=='COMPLETED'
    verify_run(out,recompute_identity=True)


def test_unknown_reference_gets_one_accounted_output_correction_before_dispatch(tmp_path,monkeypatch):
    task,registry,cp=setup_v3(tmp_path,monkeypatch);calls=[]
    def post(body,key):
        payload=json.loads(body['messages'][1]['content']);obs=payload['observation'];calls.append(payload)
        if len(calls)==1:return response('run_audit',profile='all')
        value=response()
        if len(calls)==2:
            text=json.loads(value['choices'][0]['message']['content']);text['evidence_refs']=[obs['profiles']['all']['audit_id']]
            value['choices'][0]['message']['content']=json.dumps(text)
        else:assert payload['correction_requested']
        return value
    monkeypatch.setattr(deepseek,'post_json',post)
    out=tmp_path/'run';r=run_task(task,registry,out,mode='agent',provider_config=cp)
    assert r['state']=='COMPLETED' and len(calls)==3
    assert r['budget']['spent']['llm_requests']==3
    assert [x['status'] for x in read_json(out/'planner-trace.json')]==['accepted','rejected','accepted']
    assert all(x['status']=='executed' for x in read_json(out/'planner-tools.json'))
    assert len(read_json(out/'session-budget-snapshot.json')['entries'])==3
    verify_run(out,recompute_identity=True)


def test_repeated_unknown_references_stop_after_two_requests_no_dispatch(tmp_path,monkeypatch):
    task,registry,cp=setup_v3(tmp_path,monkeypatch);calls=[]
    def post(body,key):
        calls.append(1);value=response();text=json.loads(value['choices'][0]['message']['content'])
        text['evidence_refs']=['invented-reference'];value['choices'][0]['message']['content']=json.dumps(text);return value
    monkeypatch.setattr(deepseek,'post_json',post)
    out=tmp_path/'run';r=run_task(task,registry,out,mode='agent',provider_config=cp)
    assert r['state']=='PARTIAL' and r['planning']['reason_code']=='guardrail_stop'
    assert len(calls)==r['budget']['spent']['llm_requests']==2
    assert read_json(out/'planner-tools.json')==[]
    assert [x['status'] for x in read_json(out/'planner-trace.json')]==['rejected','rejected']
    assert list(r['coverage']['profiles'])==['base']


def test_incomplete_base_is_explicit_block_even_when_worst_case_fits(tmp_path,monkeypatch):
    task,registry,cp=setup_v3(tmp_path,monkeypatch)
    task['limits']['max_pairs_per_audit']=1
    config=read_json(cp);config['task_bindings']=[{'task_digest':digest(task),'registry_digest':digest(registry)}];write_json(cp,config)
    def post(body,key):
        scope=json.loads(body['messages'][1]['content'])['observation']['audit_scope']
        assert scope['stop_required'] and scope['available_audits']==[]
        assert scope['recommended_stop_reason']=='insufficient_evidence'
        assert scope['profiles']['all']['admission_mode']=='blocked'
        assert 'base_incomplete' in scope['profiles']['all']['blocked_reasons']
        return response('finalize',reason_code=scope['recommended_stop_reason'])
    monkeypatch.setattr(deepseek,'post_json',post)
    out=tmp_path/'run';r=run_task(task,registry,out,mode='agent',provider_config=cp)
    assert r['state']=='PARTIAL' and r['planning']['reason_code']=='insufficient_evidence'
    assert r['planning']['steps']==1 and list(r['coverage']['profiles'])==['base']
    assert r['budget']['spent']['audit_runs']==1
    verify_run(out,recompute_identity=True)
