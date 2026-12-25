"""Prepare and verify two synthetic LIVE Agent cases; never a scripted planner.

Preparation does not call the model. Run each printed CLI command explicitly.
Verification cannot turn failed/unfinished trajectories into passed evidence.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from visionleak_investigator.common import PROJECT, read_json, write_json, digest, file_hash
from visionleak_investigator.demo import make_task
from visionleak_investigator.deepseek import MODEL, ENDPOINT
from visionleak_investigator.domain import input_manifest
from visionleak_investigator.integrity import verify_run
from visionleak_investigator.workflow import code_digest

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('action',choices=['prepare','verify']);p.add_argument('--out',type=Path,required=True)
a=p.parse_args();out=a.out.resolve()
if a.action=='prepare':
    out.mkdir(parents=True,exist_ok=False)
    session='deepseek-live-acceptance-20261027-v1'
    rows=[];bindings=[]
    for index,case in enumerate(['clarification','additional_or_stop']):
        task,registry=make_task(out/case/'fixture',seed=2026102700+index)
        task.update(task_id='live-'+case,request_text='受控合成工程验收：本地图片内容审计；此自由文本不发给模型。')
        if case=='clarification':task.update(goal='unspecified',goal_confirmed=False,goal_evidence_refs=[])
        task['limits'].update(max_llm_requests=16,max_agent_steps=16,max_llm_output_tokens=2048,
                              remote_budget_cny=10,max_tool_calls=40,max_tool_wall_seconds=600)
        task['privacy'].update(remote_model_allowed=True,disclosure='aggregates_only',consent_ref=session)
        write_json(out/case/'fixture/task.json',task)
        bindings.append({'task_digest':digest(task),'registry_digest':digest(registry)})
        rows.append({'case':case,'task':str(out/case/'fixture/task.json'),'registry':str(out/case/'fixture/registry.json'),
                     'out':str(out/case/'run'),'dataset_digest_before':input_manifest(out/case/'fixture/images',task['limits'])['digest']})
    config={'schema_version':1,'session_id':session,'consent_ref':session,'authorized_by':'project owner in current chat',
            'authorization':'User selected DeepSeek official deepseek-flash, CNY 10 total; saved key and requested both real Agent acceptance trajectories. 100 session requests, 16 per trajectory; aggregate-only synthetic cases.',
            'provider':'deepseek','model':MODEL,'endpoint':ENDPOINT,'disclosure':'aggregates_only',
            'session_limits':{'max_llm_requests':100,'max_llm_output_tokens':2048,'remote_budget_cny':10},
            'task_bindings':bindings,'session_ledger':str((out/'session-ledger.json').relative_to(PROJECT))}
    cp=PROJECT/'configs/deepseek-acceptance.private.json'
    write_json(cp,config,exclusive=True)
    write_json(out/'prepared.json',{'cases':rows,'config':str(cp),'code_digest':code_digest(),
                'fixture_kind':'synthetic controlled engineering, not independent natural data',
                'acceptance_frozen_before_calls':{
                    'clarification':'actual request_clarification(clarify_goal), WAITING_USER, real base Core evidence',
                    'additional_or_stop':'actual supplemental Core run or supported-scope finalize; no guardrail failure; real validated base evidence',
                    'both':'positive measured usage, verified model/trace/evidence identity; original images unchanged'}},exclusive=True)
    print(json.dumps({'prepared':str(out/'prepared.json'),'cases':rows,'provider_config':str(cp)},ensure_ascii=False))
else:
    prepared=read_json(out/'prepared.json');rows=[]
    for spec in prepared['cases']:
        run=Path(spec['out']);report=verify_run(run,recompute_identity=True)
        requests=[json.loads(l) for l in (run/'provider-requests.jsonl').read_text().splitlines()]
        returns=[r for r in requests if r['state']=='returned']
        actions=[json.loads(l) for l in (run/'planner-actions.jsonl').read_text().splitlines()]
        executed=[r['action_type'] for r in actions if r['state']=='executed']
        assert report['mode']=='agent' and report['model_execution']=='remote_measured'
        assert returns and all(r['usage']['total_tokens']>0 for r in returns)
        assert report['coverage']['source_unchanged'] and report['coverage']['input_manifest_digest']==spec['dataset_digest_before']
        assert report['coverage']['profiles']['base']['complete']
        assert report['planning']['sdk_dispatch']
        assert report['planning']['reason_code']!='guardrail_stop'
        if spec['case']=='clarification':
            assert report['state']=='WAITING_USER' and 'request_clarification' in executed
            assert any(q['question_code']=='clarify_goal' and q['origin']=='authorized_model' for q in report['questions'])
        else:
            assert report['state'] in ('COMPLETED','WAITING_USER')
            assert 'run_audit' in executed or ('finalize' in executed and report['planning']['reason_code'] in ('completed','supported_scope_exhausted'))
        rows.append({'case':spec['case'],'state':report['state'],'actions':executed,'profiles':list(report['coverage']['profiles']),
                     'model_requests':len(returns),'input_tokens':sum(r['usage']['prompt_tokens'] for r in returns),
                     'output_tokens':sum(r['usage']['completion_tokens'] for r in returns),
                     'charged_cny_upper_bound':report['budget']['model_cost_cny'],
                     'source_unchanged':True,'core_identity_reverified':True,'sdk_dispatch':True,
                     'run':str(run.relative_to(out)),'run_code_digest':read_json(run/'manifest.json')['code_digest']})
    session=read_json(out/'session-ledger.json')
    assert not session['halted'] and all(e['status']=='settled' for e in session['entries'])
    from decimal import Decimal
    cost=sum(Decimal(e['charged_cost_cny']) for e in session['entries'])
    assert cost<=10 and len(session['entries'])<=100
    receipt={'status':'passed','provider':'deepseek','model':MODEL,'model_calls':len(session['entries']),
             'cost_cny_upper_bound':str(cost),'cost_basis':'reported token usage at frozen peak uncached rates; not invoice',
             'cases':rows,'input_kind':'controlled synthetic engineering data','human_participants':0,
             'independent_natural_evaluation':'not_run','C_D_research_gain':'not_established',
             'session_ledger_sha256':file_hash(out/'session-ledger.json'),'verification_code_digest':code_digest()}
    write_json(out/'receipt.json',receipt,exclusive=True)
    print(json.dumps(receipt,ensure_ascii=False))
