"""Explicitly authorized real DeepSeek multi-turn acceptance, never auto-retry.

Reuses the existing session ledger and original ceilings. Answers are a declared
synthetic broker; every planner response is obtained from the configured provider.
"""
from __future__ import annotations

import argparse
import copy
import fcntl
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from visionleak_investigator.common import PROJECT, digest, file_hash, read_json, write_json, now
from visionleak_investigator.demo import make_task
from visionleak_investigator.domain import input_manifest
from visionleak_investigator.integrity import verify_run
from visionleak_investigator.interaction import resume_run, continue_run
from visionleak_investigator.workflow import run_task, code_digest

ROOT=PROJECT/'runs/multiturn-080-live-v1'
REPORT=PROJECT/'reports/multiturn-investigation/live-080-v1'
BASE=PROJECT/'configs/goal-bounded-final-interaction-v3.private.json'
CONFIG=PROJECT/'configs/multiturn-080-live-v1.private.json'
AUTH='User explicitly authorized real-model multi-turn acceptance with current project DeepSeek configuration and original cumulative budgets, aggregate redacted observations only, no push or publication.'
CASES=[('goal-field','new_entity_generalization',False,False),
       ('content','content_audit',False,True),
       ('entity-field','new_entity_generalization',True,False)]


def prepare() -> None:
    ROOT.mkdir(parents=True,exist_ok=False);REPORT.mkdir(parents=True,exist_ok=False)
    original=read_json(BASE)
    if original.get('billing_policy')!='provider_balance_only':raise ValueError('Expected existing usage-only session; no pricing migration authorized')
    template=read_json(PROJECT/'runs/goal-bounded-final/interaction/suite/tasks/t002/task.json')
    rows=[];bindings=[]
    for index,(name,goal,confirmed,field_confirmed) in enumerate(CASES):
        base=ROOT/'inputs'/name
        task,registry=make_task(base,seed=202611080900+index)
        task.update(task_id='live080-'+name,request_text='Synthetic multi-turn engineering acceptance; never transmit this free text.',
                    goal=goal if confirmed else 'unspecified',goal_confirmed=confirmed,
                    goal_evidence_refs=['user.initial-goal'] if confirmed else [],metadata_ref='metadata',
                    entity_key='entity_id' if field_confirmed else None,entity_key_confirmed=field_confirmed,
                    entity_key_evidence_refs=['user.initial-field'] if field_confirmed else [],
                    limits=copy.deepcopy(template['limits']),privacy=copy.deepcopy(template['privacy']))
        registry['confirmations']={}
        if confirmed:registry['confirmations']['user.initial-goal']={'kind':'user.goal_confirmation','goal':goal,'actor':'synthetic initial task contract'}
        if field_confirmed:registry['confirmations']['user.initial-field']={'kind':'user.entity_key_confirmation','entity_key':'entity_id','actor':'synthetic initial task contract'}
        csv=base/'samples.csv';files=sorted((base/'images').rglob('*.png'))
        csv.write_text('file_id,relative_path,image_split,entity_id\n'+''.join(f'fixture-{i},{p.relative_to(base/"images").as_posix()},{p.relative_to(base/"images").parts[0]},controlled-shared-entity\n' for i,p in enumerate(files)))
        registry['documents']['metadata']={'path':str(csv),'sha256':file_hash(csv)}
        write_json(base/'task.json',task);write_json(base/'registry.json',registry)
        bindings.append({'task_digest':digest(task),'registry_digest':digest(registry)})
        rows.append({'case':name,'expected_goal':goal,'initial_confirmed':confirmed,
                     'task':str((base/'task.json').relative_to(ROOT)),'registry':str((base/'registry.json').relative_to(ROOT)),
                     'limits':task['limits'],'input_manifest':input_manifest(base/'images',task['limits'])})
    config=copy.deepcopy(original)
    config.update(continuation_allowed=True,authorization=original['authorization']+' '+AUTH)
    config['task_bindings']=[*original['task_bindings'],*bindings]
    assert config['session_limits']==original['session_limits']
    assert config['session_ledger']==original['session_ledger']
    write_json(CONFIG,config,exclusive=True);CONFIG.chmod(0o600)
    session=Path(config['session_ledger']);session=session if session.is_absolute() else PROJECT/session
    with session.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        before=read_json(session)
        if before['binding']!=digest({'consent':original,'prices':None}):raise ValueError('Existing session binding changed; stop without resetting it')
        if before['halted'] or any(e['status']=='pending' for e in before['entries']):raise ValueError('Existing session halted/pending; no automatic recovery or retry')
        write_json(REPORT/'session-before.json',before,exclusive=True)
        after=copy.deepcopy(before);after['binding']=digest({'consent':config,'prices':None})
        write_json(REPORT/'authorization-migration.json',{'created_at':now(),'authorization':AUTH,
            'original_config_sha256':file_hash(BASE),'authorized_config_sha256':file_hash(CONFIG),
            'session_ledger':str(session.relative_to(PROJECT)),'original_binding':before['binding'],'authorized_binding':after['binding'],
            'original_entries':len(before['entries']),'limits_unchanged':after['limits']==before['limits'],
            'entries_preserved':after['entries']==before['entries'],'original_session_limits':original['session_limits'],
            'billing_policy':'provider_balance_only','credentials_read':False,
            'note':'Explicit authorization binding migration, not a fresh ledger. Old configuration and archived evidence remain unchanged.'},exclusive=True)
        write_json(session,after)
    write_json(ROOT/'protocol.json',{'created_at':now(),'authorization':AUTH,'cases':rows,
        'remote_disclosure':'Existing closed structured aggregate projection only; no images, source text, metadata values, private paths or truth.',
        'answers':'Synthetic broker; user goal/field semantics are predefined engineering fixtures, not human participants.',
        'max_answer_rounds':2,'max_new_requests':sum(r['limits']['max_llm_requests'] for r in rows),'session_limits':config['session_limits'],
        'acceptance':['real initial and post-answer planning','goal/field confirmations','necessary content scan or metadata interpretation',
                      'no duplicate base scan','unchanged cumulative limits','no source modifications','no outbound raw data'],
        'independent_research':False,'no_api_retries':True,'use_sdk':True},exclusive=True)
    files={p.relative_to(ROOT).as_posix():file_hash(p) for p in sorted((ROOT/'inputs').rglob('*')) if p.is_file()}
    write_json(ROOT/'frozen.json',{'code_digest':code_digest(),'core_lock_sha256':file_hash(PROJECT/'core.lock.json'),
        'runtime_lock_sha256':file_hash(PROJECT/'core.runtime.lock.json'),'protocol_sha256':file_hash(ROOT/'protocol.json'),
        'config_sha256':file_hash(CONFIG),'inputs':files,'initial_session_entries':len(before['entries']),
        'base_config_sha256':file_hash(BASE)},exclusive=True)
    shutil.copy2(ROOT/'protocol.json',REPORT/'protocol.json');shutil.copy2(ROOT/'frozen.json',REPORT/'frozen.json')
    print(json.dumps({'status':'prepared','session_entries_preserved':len(before['entries']),'session_limits':config['session_limits'],'cases':len(rows),'credentials_read':False}))


def frozen_check() -> dict:
    frozen=read_json(ROOT/'frozen.json')
    checks={'code_digest':code_digest(),'core_lock_sha256':file_hash(PROJECT/'core.lock.json'),
            'runtime_lock_sha256':file_hash(PROJECT/'core.runtime.lock.json'),'protocol_sha256':file_hash(ROOT/'protocol.json'),
            'config_sha256':file_hash(CONFIG),'base_config_sha256':file_hash(BASE)}
    if any(frozen[k]!=v for k,v in checks.items()):raise ValueError('Frozen implementation, protocol, authorization or dependency changed')
    if any(file_hash(ROOT/name)!=sha for name,sha in frozen['inputs'].items()):raise ValueError('Frozen input changed')
    return frozen


def run_case(name: str) -> None:
    frozen=frozen_check();protocol=read_json(ROOT/'protocol.json')
    case=next(c for c in protocol['cases'] if c['case']==name)
    config=read_json(CONFIG);session_path=Path(config['session_ledger']);session_path=session_path if session_path.is_absolute() else PROJECT/session_path
    before_session=read_json(session_path)
    if len(before_session['entries'])-frozen['initial_session_entries']>=protocol['max_new_requests']:raise ValueError('Acceptance request allocation exhausted')
    out=ROOT/'cases'/name
    if out.exists():raise ValueError('Case already attempted; no automatic replay or budget reset')
    task=read_json(ROOT/case['task']);registry=read_json(ROOT/case['registry'])
    # Inspect the exact outbound body before the existing transport sends it.
    # This wrapper always invokes the real provider; it does not synthesize replies.
    from visionleak_investigator import deepseek
    real_post=deepseek.post_json
    forbidden=[str(PROJECT),str(ROOT),task['request_text'],'controlled-shared-entity','data:image','base64,']
    privacy_checks=[]
    def guarded_post(body,key):
        serialized=json.dumps(body,ensure_ascii=False)
        if any(value in serialized for value in forbidden):raise ValueError('Raw/private data detected before transport; dispatch withheld')
        observation=json.loads(body['messages'][1]['content'])['observation']
        privacy_checks.append({'request':len(privacy_checks)+1,'outbound_sha256':digest(body),
                               'observation_fields':sorted(observation),'raw_values_absent':True})
        write_json(REPORT/(name+'-privacy.json'),{'status':'passed','checks':privacy_checks})
        return real_post(body,key)
    deepseek.post_json=guarded_post
    result=run_task(task,registry,out,mode='agent',provider_config=CONFIG,use_sdk=True)
    initial=copy.deepcopy(result);rounds=[]
    for index in range(protocol['max_answer_rounds']):
        if not result['questions']:break
        payload={'actor':'scripted acceptance broker; not a human participant'}
        for question in result['questions']:
            if question['question_code']=='clarify_goal' and not result['task']['goal_confirmed']:payload['goal']=case['expected_goal']
            elif question['question_code']=='clarify_entity_key' and not result['task']['entity_key_confirmed']:payload['entity_key']='entity_id'
        if len(payload)==1:break
        interpreted=resume_run(out,payload)
        result=continue_run(out,mode='agent',provider_config=CONFIG,use_sdk=True,request_id=f'live080-answer-{index+1}')
        rounds.append({'answer':payload,'deterministic_revision':interpreted['revision']['path'],
                       'continued_revision':result['revision']['path'],'state':result['state'],
                       'requests':result['planning']['accounting']['requests_reserved']})
        write_json(REPORT/(name+'-progress.json'),{'state':result['state'],'rounds':rounds})
        if result['state']=='PARTIAL' or result.get('planning',{}).get('error'):break
    final=Path(result['revision']['path']) if result.get('revision') else out
    verify_run(final,recompute_identity=True)
    after_session=read_json(session_path)
    if after_session['entries'][:len(before_session['entries'])]!=before_session['entries']:raise ValueError('Earlier cumulative entries changed')
    if after_session['limits']!=before_session['limits']:raise ValueError('Session limits changed')
    actions=[json.loads(line) for line in (final/'planner-actions.jsonl').read_text().splitlines()]
    spent=result['budget']['spent'];limits=task['limits']
    budget_ok=all(spent[k]<=limits[v] for k,v in [('tool_calls','max_tool_calls'),('audit_runs','max_core_audit_runs'),
        ('comparisons','max_comparisons_total'),('index_operations','max_index_operations_total'),('decoded_pixels','max_total_decoded_pixels'),
        ('wall_seconds','max_tool_wall_seconds'),('questions','max_questions'),('llm_requests','max_llm_requests')])
    goal_ok=result['task']['goal_confirmed'] and result['task']['goal']==case['expected_goal']
    field_ok=case['expected_goal']=='content_audit' or result['task']['entity_key_confirmed']
    reused=result['coverage']['profiles']['base']['audit_id']==initial['coverage']['profiles']['base']['audit_id']
    investigation_ok='all' in result['coverage']['profiles'] if name=='content' else any(c['claim_type']=='goal_conflict' for c in result['claims'])
    passed=(result['state']=='COMPLETED' and goal_ok and field_ok and budget_ok and reused and investigation_ok
            and bool(rounds) and (name!='goal-field' or len(rounds)==2)
            and not any(a['state']=='stopped' for a in actions))
    receipt={'case':name,'status':'passed' if passed else 'failed','state':result['state'],
        'goal_correct':goal_ok,'field_confirmed':field_ok,'investigation_complete':investigation_ok,
        'original_task_limits':limits,'limits_unchanged':result['task']['limits']==limits,'budget_ok':budget_ok,
        'spent':spent,'rounds':rounds,'model_requests':result['planning']['accounting']['requests_reserved'],
        'new_session_requests':len(after_session['entries'])-len(before_session['entries']),
        'session_requests_after':len(after_session['entries']),'base_evidence_reused':reused,
        'source_unchanged':result['coverage']['source_unchanged'],'issues':result['issues'],
        'final_report':str(final.relative_to(PROJECT))+'/report.json','human_participants':0,
        'model':'actual configured DeepSeek; no scripted planner','answers':'scripted engineering broker',
        'core':'actual pinned 0.8.0','sdk':'actual openJiuwen guarded dispatch','code_digest':frozen['code_digest']}
    write_json(REPORT/(name+'-receipt.json'),receipt,exclusive=True)
    write_json(REPORT/'session-latest.json',after_session)
    # Copy bounded model/action/usage evidence; raw images and private registry stay local under runs.
    target=REPORT/'trajectories'/name;target.mkdir(parents=True,exist_ok=False)
    for filename in ('planner-requests.jsonl','planner-actions.jsonl','planner-trace.json','planner-tools.json',
                     'model-ledger.json','provider.json','provider-requests.jsonl','session-budget-snapshot.json','ledger.json','report.json'):
        if (final/filename).exists():shutil.copy2(final/filename,target/filename)
    print(json.dumps(receipt,ensure_ascii=False))
    if not passed:raise SystemExit(2)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['prepare','run-case']);parser.add_argument('--case',choices=[x[0] for x in CASES])
    args=parser.parse_args()
    if args.action=='prepare':prepare()
    elif args.case:run_case(args.case)
    else:parser.error('--case required')
