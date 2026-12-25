"""Stubbed transport tests, real Core. These are NOT live model evidence."""
import copy
import json
from pathlib import Path
import pytest
from visionleak_investigator import deepseek
from visionleak_investigator.common import digest, read_json, write_json
from visionleak_investigator.cny_budget import CnyModelLedger
from visionleak_investigator.demo import make_task
from visionleak_investigator.workflow import run_task
from visionleak_investigator.integrity import verify_run
from visionleak_investigator.budget import BudgetExceeded


def setup(tmp_path, monkeypatch):
    task, registry=make_task(tmp_path/'fixture')
    task['privacy'].update(remote_model_allowed=True,disclosure='aggregates_only',consent_ref='test-consent')
    task['limits']['remote_budget_cny']=10
    task['request_text']='PRIVATE REQUEST NEVER SEND'
    task['limits']['max_llm_output_tokens']=2048
    config={'schema_version':1,'session_id':'test','consent_ref':'test-consent','authorized_by':'transport test',
            'authorization':'STUB ONLY NOT REAL MODEL','provider':'deepseek','model':deepseek.MODEL,
            'endpoint':deepseek.ENDPOINT,'disclosure':'aggregates_only',
            'session_limits':{'max_llm_requests':100,'max_llm_output_tokens':2048,'remote_budget_cny':10},
            'task_bindings':[{'task_digest':digest(task),'registry_digest':digest(registry)}],
            'session_ledger':str(tmp_path/'session-ledger.json')}
    # Only test configuration sandbox: no real credentials or network.
    monkeypatch.setattr(deepseek,'PROJECT',tmp_path.parent)
    monkeypatch.setattr(deepseek,'load_credentials',lambda p:'synthetic-test-key-not-a-secret')
    # Production policy restricts ledger to PROJECT/runs. Keep real schema path separately.
    config['session_ledger']=str(tmp_path.parent/'runs'/tmp_path.name/'session-ledger.json')
    from visionleak_investigator.common import PROJECT
    real_read=deepseek.read_json
    monkeypatch.setattr(deepseek,'read_json',lambda p:real_read(PROJECT/'contracts/action.schema.json') if p.name=='action.schema.json' else real_read(p))
    cp=tmp_path/'consent.json';write_json(cp,config)
    return task,registry,cp


def response(kind='finalize',**params):
    return {'id':'stub','model':'deepseek-flash','choices':[{'finish_reason':'stop','message':{
            'content':json.dumps({'action_type':kind,'reason':'stubbed transport test',
                                 'evidence_refs':[],'parameters':params or {'reason_code':'supported_scope_exhausted'}})}}],
            'usage':{'prompt_tokens':1000,'completion_tokens':100,'total_tokens':1100}}


def test_live_route_stub_privacy_usage_and_integrity(tmp_path,monkeypatch):
    task,registry,cp=setup(tmp_path,monkeypatch);sent=[]
    def post(body,key):
        sent.append(body)
        serialized=json.dumps(body)
        assert 'PRIVATE' not in serialized and str(tmp_path) not in serialized
        assert 'synthetic-test-key-not-a-secret' not in serialized
        assert body['thinking']=={'type':'disabled'} and body['max_tokens']==2048
        assert body['response_format']=={'type':'json_object'} and 'tools' not in body
        return response()
    monkeypatch.setattr(deepseek,'post_json',post)
    out=tmp_path/'run';result=run_task(task,registry,out,mode='agent',provider_config=cp)
    assert result['state']=='COMPLETED',result['issues']
    assert result['model_execution']=='remote_measured' and len(sent)==1
    assert result['budget']['model_cost_cny']=='0.0028'
    assert result['budget']['model_cost_usd'] is None
    assert result['budget']['spent']['llm_requests']==1
    assert not any('本次未调用模型' in s for s in result['limitations'])
    assert '真实 DeepSeek Agent' in (out/'report.html').read_text()
    assert verify_run(out,recompute_identity=True)['mode']=='agent'
    (out/'provider-requests.jsonl').write_text('tampered')
    with pytest.raises(ValueError,match='trace changed'):verify_run(out)


@pytest.mark.parametrize('change',['privacy','task','registry','cost','endpoint'])
def test_consent_gate_precedes_network_and_output(tmp_path,monkeypatch,change):
    task,registry,cp=setup(tmp_path,monkeypatch)
    monkeypatch.setattr(deepseek,'post_json',lambda *a:pytest.fail('Network not allowed'))
    if change=='privacy':task['privacy']['remote_images_allowed']=True
    if change=='task':task['goal']='unspecified'
    if change=='registry':registry['confirmations']['user.local-task']['actor']='other'
    if change=='cost':
        c=read_json(cp);c['session_limits']['remote_budget_cny']=11;write_json(cp,c)
    if change=='endpoint':
        c=read_json(cp);c['endpoint']='https://evil.example';write_json(cp,c)
    with pytest.raises(ValueError):run_task(task,registry,tmp_path/'run',mode='agent',provider_config=cp)
    assert not (tmp_path/'run').exists()


def test_transport_failure_charges_both_ledgers_no_retry(tmp_path,monkeypatch):
    task,registry,cp=setup(tmp_path,monkeypatch);calls=[]
    def fail(*a):calls.append(1);raise TimeoutError('must not be logged: synthetic-secret')
    monkeypatch.setattr(deepseek,'post_json',fail)
    out=tmp_path/'run';result=run_task(task,registry,out,mode='agent',provider_config=cp)
    assert result['state']=='PARTIAL' and calls==[1]
    assert result['planning']['accounting']['unknown_requests']==1
    assert read_json(out/'session-budget-snapshot.json')['entries'][0]['status']=='unknown'
    assert 'synthetic-secret' not in (out/'planner-actions.jsonl').read_text()
    verify_run(out)


def test_interrupted_shared_budget_and_provenance_recovery(tmp_path,monkeypatch):
    from visionleak_investigator.recovery import recover_interrupted
    task,registry,cp=setup(tmp_path,monkeypatch)
    def crash(*a):raise KeyboardInterrupt()
    monkeypatch.setattr(deepseek,'post_json',crash)
    out=tmp_path/'run'
    with pytest.raises(KeyboardInterrupt):run_task(task,registry,out,mode='agent',provider_config=cp)
    recovered=recover_interrupted(out)
    assert recovered['mode']=='agent' and recovered['state']=='PARTIAL'
    assert recovered['planning']['execution_label']=='authorized_model'
    assert recovered['budget']['model_cost_cny']!='0'
    assert read_json(out/'session-budget-snapshot.json')['entries'][0]['status']=='unknown'
    verify_run(out)


def test_clarification_revision_preserves_real_model_trace(tmp_path,monkeypatch):
    from visionleak_investigator.interaction import resume_run
    task,registry,cp=setup(tmp_path,monkeypatch)
    task.update(goal='unspecified',goal_confirmed=False,goal_evidence_refs=[])
    c=read_json(cp);c['task_bindings']=[{'task_digest':digest(task),'registry_digest':digest(registry)}];write_json(cp,c)
    monkeypatch.setattr(deepseek,'post_json',lambda *a:response('request_clarification',question_code='clarify_goal',question='请确认目标。'))
    out=tmp_path/'run';first=run_task(task,registry,out,mode='agent',provider_config=cp)
    assert first['state']=='WAITING_USER'
    revision=resume_run(out,{'actor':'scripted test answer','goal':'content_audit'})
    assert revision['model_execution']=='remote_measured'
    assert revision['planning']['continuation']=='host_revision_only_no_new_planning'
    verify_run(Path(revision['revision']['path']))


def test_native_cny_boundaries_and_reopen(tmp_path):
    limits={'max_llm_requests':2,'max_llm_output_tokens':2048,'remote_budget_cny':10}
    p=tmp_path/'ledger.json';b=CnyModelLedger(p,binding='x',limits=limits)
    r=b.reserve(cost_cap_cny='6')
    with pytest.raises(BudgetExceeded):CnyModelLedger(p,binding='x',limits=limits).reserve(cost_cap_cny='6')
    b.recover_pending()
    with pytest.raises(BudgetExceeded):CnyModelLedger(p,binding='x',limits=limits).reserve(cost_cap_cny='6')
    with pytest.raises(ValueError):CnyModelLedger(p,binding='x',limits={**limits,'remote_budget_cny':11})
    r=b.reserve(cost_cap_cny='4');b.settle(r,cost_cny='4',input_tokens=1,output_tokens=2)
    assert b.summary()['charged_cost_cny']=='10'
    with pytest.raises(BudgetExceeded):b.reserve(cost_cap_cny='0')


@pytest.mark.parametrize('usage',[{},dict(cost_cny='NaN',input_tokens=1,output_tokens=1),dict(cost_cny='0.1',input_tokens=1,output_tokens=3000)])
def test_missing_invalid_and_excess_usage(tmp_path,usage):
    b=CnyModelLedger(tmp_path/'ledger.json',binding='x',limits={'max_llm_requests':2,'max_llm_output_tokens':2048,'remote_budget_cny':10})
    r=b.reserve(cost_cap_cny='2')
    try:b.settle(r,**usage)
    except ValueError:pass
    assert b.data['entries'][0]['status']!='pending'
    if usage:assert b.summary()['halted']
    else:assert b.summary()['charged_cost_cny']=='2'


@pytest.mark.parametrize('change',['missing_usage','invalid_usage','length','overrun'])
def test_provider_bad_response_never_dispatches_action(tmp_path,monkeypatch,change):
    task,registry,cp=setup(tmp_path,monkeypatch)
    def post(*a):
        value=response('run_audit',profile='all')
        if change=='missing_usage':del value['usage']
        if change=='invalid_usage':value['usage']['prompt_tokens']=-1
        if change=='length':value['choices'][0]['finish_reason']='length'
        if change=='overrun':value['usage'].update(completion_tokens=3000,total_tokens=4000)
        return value
    monkeypatch.setattr(deepseek,'post_json',post)
    out=tmp_path/'run';result=run_task(task,registry,out,mode='agent',provider_config=cp)
    assert result['state']=='PARTIAL' and list(result['coverage']['profiles'])==['base']
    assert result['budget']['model_cost_cny']!='0'
    verify_run(out)


def test_second_run_reuses_session_budget(tmp_path,monkeypatch):
    task,registry,cp=setup(tmp_path,monkeypatch)
    monkeypatch.setattr(deepseek,'post_json',lambda *a:response())
    for name in ['one','two']:
        run_task(task,registry,tmp_path/name,mode='agent',provider_config=cp)
    snapshot=read_json(tmp_path/'two/session-budget-snapshot.json')
    assert len(snapshot['entries'])==2
    assert sum(float(e['charged_cost_cny']) for e in snapshot['entries'])==0.0056


def test_redirect_and_tls_configuration(monkeypatch):
    import urllib.request
    from visionleak_investigator.controller import PlannerCallFailed
    with pytest.raises(PlannerCallFailed,match='redirect'):
        deepseek.NoRedirect().redirect_request(None,None,302,'',{},'https://evil.example')
    contexts=[]
    original=deepseek.ssl.create_default_context
    def context():
        ctx=original();contexts.append(ctx);return ctx
    def opener(*handlers):
        assert any(isinstance(h,urllib.request.ProxyHandler) and h.proxies=={} for h in handlers)
        assert any(isinstance(h,deepseek.NoRedirect) for h in handlers)
        class Fake:
            def open(self,*args,**kwargs):raise OSError('secret must not escape')
        return Fake()
    monkeypatch.setattr(deepseek.ssl,'create_default_context',context)
    monkeypatch.setattr(deepseek.urllib.request,'build_opener',opener)
    with pytest.raises(PlannerCallFailed,match='OSError') as exc:deepseek.post_json({},'test-secret')
    assert 'secret' not in str(exc.value) and contexts[0].check_hostname
    assert contexts[0].verify_mode==deepseek.ssl.CERT_REQUIRED


def test_historical_claim_v1_remains_verifiable():
    from visionleak_investigator.common import PROJECT
    report=verify_run(PROJECT/'reports/demo-rules',check_input=False)
    assert report['mode']=='rules'
    assert all(c['rule_version']=='vli-claims-1' for c in report['claims'])


def usage_setup(tmp_path,monkeypatch):
    task,registry,cp=setup(tmp_path,monkeypatch)
    task['limits'].update(model_billing_policy='provider_balance_only',remote_budget_cny=0)
    c=read_json(cp);c['billing_policy']='provider_balance_only'
    c['session_limits'].update(remote_budget_cny=0,max_llm_requests=512)
    c['task_bindings']=[{'task_digest':digest(task),'registry_digest':digest(registry)}];write_json(cp,c)
    return task,registry,cp


def test_usage_only_never_calculates_money(tmp_path,monkeypatch):
    task,registry,cp=usage_setup(tmp_path,monkeypatch)
    monkeypatch.setattr(deepseek,'amount',lambda *a:pytest.fail('Monetary calculation forbidden'))
    monkeypatch.setattr(deepseek,'post_json',lambda *a:response())
    out=tmp_path/'run';result=run_task(task,registry,out,mode='agent',provider_config=cp)
    assert result['state']=='COMPLETED'
    assert result['budget']['model_cost_cny'] is None
    assert result['planning']['accounting']['input_tokens']==1000
    assert read_json(out/'provider.json')['prices'] is None
    assert verify_run(out)['model_execution']=='remote_measured'


def test_usage_only_provider_failure_halts_session(tmp_path,monkeypatch):
    task,registry,cp=usage_setup(tmp_path,monkeypatch);calls=[]
    def fail(*a):calls.append(1);raise OSError('synthetic provider failure')
    monkeypatch.setattr(deepseek,'post_json',fail)
    first=run_task(task,registry,tmp_path/'one',mode='agent',provider_config=cp)
    assert first['state']=='PARTIAL'
    assert read_json(tmp_path/'one/session-budget-snapshot.json')['halted']
    second=run_task(task,registry,tmp_path/'two',mode='agent',provider_config=cp)
    assert second['state']=='PARTIAL' and len(calls)==1


def test_usage_ledger_recovery_and_binding(tmp_path):
    from visionleak_investigator.usage_budget import UsageModelLedger
    limits={'max_llm_requests':2,'max_llm_output_tokens':20}
    b=UsageModelLedger(tmp_path/'ledger.json',binding='one',limits=limits)
    b.reserve()
    with pytest.raises(BudgetExceeded):b.reserve()
    b.recover_pending();assert b.summary()['unknown_requests']==1
    ref=b.reserve();b.settle(ref,input_tokens=2,output_tokens=21)
    assert b.summary()['halted'] and b.summary()['charged_cost_cny'] is None
    with pytest.raises(ValueError):UsageModelLedger(tmp_path/'ledger.json',binding='two',limits=limits)


def test_d_scorer_accepts_provider_trace_rejects_rules(tmp_path,monkeypatch):
    from visionleak_investigator.evaluation_scoring import score_run
    from visionleak_investigator.domain import input_manifest
    task,registry,cp=usage_setup(tmp_path,monkeypatch)
    monkeypatch.setattr(deepseek,'post_json',lambda *a:response())
    out=tmp_path/'agent';run_task(task,registry,out,mode='agent',provider_config=cp)
    truth={'schema_version':1,'task_id':task['task_id'],'goal':task['goal'],
        'dataset_manifest_digest':input_manifest(Path(registry['datasets'][task['dataset_ref']]),task['limits'])['digest'],
        'basis':{'kind':'synthetic_generation','description':'Test-only empty labels; tests scorer provenance, not detection quality.'},
        **{a:{'coverage':'exhaustive','positive_pairs':[],'negative_pairs':[]} for a in ('exact','related_excluding_exact','entity_goal_conflict')}}
    assert score_run(task,registry,truth,out,condition='D')['usable_output']
    with pytest.raises(ValueError,match='A/B/C'):score_run(task,registry,truth,out,condition='C')
    local=tmp_path/'rules';run_task(task,registry,local)
    with pytest.raises(ValueError,match='real provider'):score_run(task,registry,truth,local,condition='D')


def coverage_setup(tmp_path,monkeypatch):
    task,registry,cp=usage_setup(tmp_path,monkeypatch)
    c=read_json(cp);c['planner_policy']='coverage-v2';write_json(cp,c)
    return task,registry,cp


def test_coverage_v2_observation_real_scan_bounds_and_privacy(tmp_path,monkeypatch):
    task,registry,cp=coverage_setup(tmp_path,monkeypatch);sent=[]
    def post(body,key):
        observation=json.loads(body['messages'][1]['content'])['observation'];sent.append(observation)
        assert 'PRIVATE' not in json.dumps(body) and str(tmp_path) not in json.dumps(body)
        scope=observation['audit_scope']
        if len(sent)==1:
            assert scope['missing']==['local','transform']
            assert scope['profiles']['all']['admissible']
            return response('run_audit',profile='all')
        assert scope['missing']==[]
        assert not any(p['admissible'] for p in scope['profiles'].values())
        return response()
    monkeypatch.setattr(deepseek,'post_json',post)
    out=tmp_path/'run';r=run_task(task,registry,out,mode='agent',provider_config=cp)
    assert r['state']=='COMPLETED' and len(sent)==2
    actual=r['coverage']['profiles']['all']['cost'];bounds=sent[0]['audit_scope']['profiles']['all']['work_bound']
    assert actual['comparisons']<=bounds['comparisons'] and actual['index_operations']<=bounds['index_operations']
    assert r['provider']['prompt_digest']==digest(deepseek.SYSTEM_V2)
    verify_run(out,recompute_identity=True)


def test_coverage_v2_early_finalize_is_partial_without_auto_scan(tmp_path,monkeypatch):
    task,registry,cp=coverage_setup(tmp_path,monkeypatch)
    monkeypatch.setattr(deepseek,'post_json',lambda *a:response())
    r=run_task(task,registry,tmp_path/'run',mode='agent',provider_config=cp)
    assert r['state']=='PARTIAL' and r['planning']['scope_incomplete']
    assert list(r['coverage']['profiles'])==['base']
    assert r['budget']['spent']['audit_runs']==1
    assert {p['profile'] for p in r['coverage']['unexecuted_profiles']}=={'local','transform'}


def test_coverage_v2_low_budget_blocks_dispatch_not_just_prompt(tmp_path,monkeypatch):
    task,registry,cp=coverage_setup(tmp_path,monkeypatch)
    task['limits']['max_comparisons_total']=20
    c=read_json(cp);c['task_bindings']=[{'task_digest':digest(task),'registry_digest':digest(registry)}];write_json(cp,c)
    def post(body,key):
        obs=json.loads(body['messages'][1]['content'])['observation']
        assert not obs['audit_scope']['profiles']['all']['admissible']
        return response('run_audit',profile='all')  # Deliberately disobeys the prompt.
    monkeypatch.setattr(deepseek,'post_json',post)
    r=run_task(task,registry,tmp_path/'run',mode='agent',provider_config=cp)
    assert r['state']=='PARTIAL' and r['planning']['reason_code']=='guardrail_stop'
    assert list(r['coverage']['profiles'])==['base'] and r['budget']['spent']['audit_runs']==1
    assert 'not admissible' in r['planning']['error']


def test_coverage_v2_missing_goal_still_clarifies(tmp_path,monkeypatch):
    task,registry,cp=coverage_setup(tmp_path,monkeypatch)
    task.update(goal='unspecified',goal_confirmed=False,goal_evidence_refs=[])
    c=read_json(cp);c['task_bindings']=[{'task_digest':digest(task),'registry_digest':digest(registry)}];write_json(cp,c)
    def post(body,key):
        obs=json.loads(body['messages'][1]['content'])['observation'];assert not obs['audit_scope']['active']
        return response('request_clarification',question_code='clarify_goal',question='请确认审计目标。')
    monkeypatch.setattr(deepseek,'post_json',post)
    r=run_task(task,registry,tmp_path/'run',mode='agent',provider_config=cp)
    assert r['state']=='WAITING_USER' and not r['planning']['scope_incomplete']


@pytest.mark.parametrize('tight',[False,True])
def test_strong_coverage_rules_matches_live_policy_scope_without_model(tmp_path,monkeypatch,tight):
    from visionleak_investigator.workflow import run_coverage_baseline
    task,registry,cp=coverage_setup(tmp_path,monkeypatch)
    if tight:
        task['limits']['max_comparisons_total']=20
        c=read_json(cp);c['task_bindings']=[{'task_digest':digest(task),'registry_digest':digest(registry)}];write_json(cp,c)
    calls=[]
    def choose(body,key):
        calls.append(1);scope=json.loads(body['messages'][1]['content'])['observation']['audit_scope']
        profile=next((p for p in ('all','transform','local') if scope['profiles'][p]['admissible']),None)
        return response('run_audit',profile=profile) if profile else response()
    monkeypatch.setattr(deepseek,'post_json',choose)
    agent=run_task(task,registry,tmp_path/'agent',mode='agent',provider_config=cp)
    n=len(calls);rules=run_coverage_baseline(task,registry,tmp_path/'rules')
    assert len(calls)==n and rules['model_execution']=='not_run'
    assert rules['budget']['spent']['llm_requests']==0
    assert list(rules['coverage']['profiles'])==list(agent['coverage']['profiles'])
    assert rules['coverage']['planner_scope']['missing']==agent['coverage']['planner_scope']['missing']
    assert rules['state']==agent['state']
    verify_run(tmp_path/'rules',recompute_identity=True)


def test_live_interaction_scoring_keeps_initial_model_and_host_revision_distinct(tmp_path,monkeypatch):
    from visionleak_investigator.domain import input_manifest
    from visionleak_investigator.interaction import resume_run
    from visionleak_investigator.interaction_scoring import score_interaction
    task,registry,cp=usage_setup(tmp_path,monkeypatch)
    task.update(goal='unspecified',goal_confirmed=False,goal_evidence_refs=[])
    c=read_json(cp);c['task_bindings']=[{'task_digest':digest(task),'registry_digest':digest(registry)}];write_json(cp,c)
    monkeypatch.setattr(deepseek,'post_json',lambda *a:response('request_clarification',question_code='clarify_goal',question='请确认目标。'))
    base=tmp_path/'interaction';base.mkdir();anchor=base/'run'
    initial=run_task(task,registry,anchor,mode='agent',provider_config=cp)
    payload={'actor':'fixed scripted answer broker; no human participant','goal':'content_audit'}
    write_json(base/'answer.json',payload);write_json(base/'answer-result.json',{'error':None,'exit_code':0})
    final=resume_run(anchor,payload);dest=Path(final['revision']['path'])
    transcript=[{'run':'run','report_digest':digest(initial),'questions':initial['questions'],'answered_questions':['clarify_goal'],'answer_path':'answer.json','answer_result':'answer-result.json'},
                {'run':str(dest.relative_to(base)),'report_digest':digest(final),'questions':final['questions'],'answered_questions':[],'answer_path':None,'answer_result':None}]
    truth={'schema_version':1,'task_id':task['task_id'],'dataset_manifest_digest':input_manifest(Path(registry['datasets'][task['dataset_ref']]),task['limits'])['digest'],
        'goal':'content_audit','entity_key':None,'basis':{'kind':'synthetic_generation','description':'Stub transport, real Core; unit provenance check, not live evidence.'},
        'necessary_questions':['clarify_goal'],'answerable_questions':{'clarify_goal':{'goal':'content_audit'}},'risk_positive_pairs':[]}
    scored=score_interaction(task,registry,truth,dest,transcript,condition='D')
    assert scored['usable_output'] and scored['goal_correct'] and scored['model_calls']==1
    assert scored['model_selected_questions']==1 and scored['host_selected_questions']==0
    assert final['planning']['continuation']=='host_revision_only_no_new_planning'
    rejected=score_interaction(task,registry,truth,dest,transcript,condition='C')
    assert not rejected['usable_output']
