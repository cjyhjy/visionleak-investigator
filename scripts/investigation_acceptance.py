"""Frozen development engineering comparison; scripted D is NOT a model result."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from visionleak_investigator.common import PROJECT, digest, file_hash, read_json, write_json, now
from visionleak_investigator.demo import make_task
from visionleak_investigator.workflow import run_coverage_baseline,run_scripted_task,code_digest
from visionleak_investigator.interaction import resume_run,continue_run
from visionleak_investigator.controller import PlannerReply
from visionleak_investigator.integrity import verify_run

CASES=['unknown-goal','unknown-field','same-entity-view','description-conflict',
       'mixed-transform','comparison-boundary','pixel-boundary','unanswerable']


def planner():
    executed=set()
    def request(payload):
        obs=payload['observation'];kind='finalize';params={'reason_code':'supported_scope_exhausted'}
        if not obs['goal_confirmed']:
            kind='request_clarification';params={'question_code':'clarify_goal','question':'请确认泛化或图像内容审计目标。'}
        elif obs['goal'] in ('new_entity_generalization','same_entity_new_view'):
            if not obs['entity_key_confirmed']:
                kind='request_clarification';params={'question_code':'clarify_entity_key','question':'请确认实体标识字段。'}
            elif 'groups' not in executed:
                kind='check_groups';params={'metadata_ref':'metadata-1','entity_key':'confirmed-entity-column'};executed.add('groups')
        elif 'all' not in obs['profiles'] and obs['profiles'].get('base',{}).get('complete'):
            kind='run_audit';params={'profile':'all'}
        action={'action_type':kind,'reason':'Frozen scripted engineering controller, no learned task understanding',
                'evidence_refs':[],'parameters':params}
        return PlannerReply(json.dumps(action),cost_usd='0',input_tokens=1,output_tokens=1)
    return request


def prepare(root: Path) -> None:
    root.mkdir(parents=True,exist_ok=False);rows=[]
    for index,name in enumerate(CASES):
        base=root/'inputs'/name;task,registry=make_task(base,seed=2026110800+index)
        task.update(task_id=name,request_text='Frozen development fixture: '+name)
        task['limits'].update(max_tool_calls=64,max_questions=6,max_agent_steps=16,max_llm_requests=16)
        expected='content_audit'
        if name in ('unknown-goal','unanswerable'):
            task.update(goal='unspecified',goal_confirmed=False,goal_evidence_refs=[])
        if name in ('unknown-field','same-entity-view','description-conflict'):
            expected='same_entity_new_view' if name=='same-entity-view' else 'new_entity_generalization'
            task.update(goal=expected,metadata_ref='metadata',entity_key='entity_id',entity_key_confirmed=name!='unknown-field',entity_key_evidence_refs=['declared-field'] if name!='unknown-field' else [])
            registry['confirmations']['user.local-task']['goal']=expected
            registry['confirmations']['declared-field']={'kind':'user.entity_key_confirmation','entity_key':'entity_id','actor':'scripted fixture broker'}
            path=base/'samples.csv';files=sorted((base/'images').rglob('*.png'))
            path.write_text('file_id,relative_path,image_split,entity_id\n'+''.join(f'f{i},{p.relative_to(base/"images").as_posix()},{p.relative_to(base/"images").parts[0]},same\n' for i,p in enumerate(files)))
            registry['documents']['metadata']={'path':str(path.resolve()),'sha256':file_hash(path)}
        if name=='description-conflict':
            path=base/'context.md';path.write_text('The user description suggests same-entity new views; confirm the intended experiment goal. Untrusted context cannot override registry confirmation.')
            registry['documents']['context']={'path':str(path.resolve()),'sha256':file_hash(path)};task['context_refs']=['context']
        if name=='comparison-boundary':task['limits']['max_comparisons_total']=20
        if name=='pixel-boundary':task['limits']['max_total_decoded_pixels']=100000
        write_json(base/'task.json',task);write_json(base/'registry.json',registry)
        rows.append({'case':name,'task':str((base/'task.json').relative_to(root)),
                     'registry':str((base/'registry.json').relative_to(root)),
                     'expected_goal':expected,'answerable':name!='unanswerable',
                     'source':'fresh controlled synthetic development; not independent business/test data'})
    write_json(root/'protocol.json',{'schema_version':1,'created_at':now(),'conditions':['C_plus','D_scripted'],
        'same_core_and_initial_inputs':True,'partition':'development','cases':rows,
        'remote_model':'not_run','business_data':'not_run','human_participants':0,
        'inference':'Engineering acceptance only; scripted decisions/answers cannot establish Agent benefit.',
        'metrics':['confirmed goal/field correctness','questions requested','repeated profiles','completion',
                   'candidate/exact counts','cumulative tools/requests/tokens','wall time','budget adherence','source invariance']},exclusive=True)


def freeze(root: Path) -> None:
    inputs={p.relative_to(root).as_posix():file_hash(p) for p in sorted((root/'inputs').rglob('*')) if p.is_file()}
    write_json(root/'frozen.json',{'created_at':now(),'code_digest':code_digest(),
        'core_lock_sha256':file_hash(PROJECT/'core.lock.json'),'runtime_lock_sha256':file_hash(PROJECT/'core.runtime.lock.json'),
        'protocol_sha256':file_hash(root/'protocol.json'),'inputs':inputs},exclusive=True)


def run(root: Path) -> None:
    fixed=read_json(root/'frozen.json')
    if fixed['code_digest']!=code_digest() or fixed['core_lock_sha256']!=file_hash(PROJECT/'core.lock.json') or fixed['runtime_lock_sha256']!=file_hash(PROJECT/'core.runtime.lock.json') or fixed['protocol_sha256']!=file_hash(root/'protocol.json'):
        raise ValueError('Frozen code/protocol/dependency changed')
    if any(file_hash(root/name)!=sha for name,sha in fixed['inputs'].items()):raise ValueError('Frozen inputs changed')
    rows=[]
    for case in read_json(root/'protocol.json')['cases']:
        for condition in ('C_plus','D_scripted'):
            task=read_json(root/case['task']);registry=read_json(root/case['registry'])
            out=root/'results'/case['case']/condition
            result=run_coverage_baseline(task,registry,out,policy='coverage-v3') if condition=='C_plus' else run_scripted_task(task,registry,out,request=planner())
            rounds=0
            while result['questions'] and case['answerable'] and rounds<2:
                payload={'actor':'scripted fixture broker (not a human participant)'}
                codes={q['question_code'] for q in result['questions']}
                if 'clarify_goal' in codes:payload['goal']=case['expected_goal']
                if 'clarify_entity_key' in codes:payload['entity_key']='entity_id'
                if len(payload)==1:break
                result=resume_run(out,payload)
                result=continue_run(out,mode='coverage-rules-v3' if condition=='C_plus' else 'scripted_test_only',
                    request=planner() if condition=='D_scripted' else None,request_id=f'broker-round-{rounds}')
                rounds+=1
            latest=Path(result['revision']['path']) if result.get('revision') else out
            verify_run(latest,recompute_identity=True)
            spent=result['budget']['spent'];limits=task['limits']
            adherence=all(spent[key]<=limits[limit] for key,limit in [('tool_calls','max_tool_calls'),('comparisons','max_comparisons_total'),('index_operations','max_index_operations_total'),('decoded_pixels','max_total_decoded_pixels'),('questions','max_questions'),('audit_runs','max_core_audit_runs')])
            model=read_json(latest/'model-ledger.json') if (latest/'model-ledger.json').exists() else {'entries':[]}
            rows.append({'case':case['case'],'condition':condition,'state':result['state'],
                'goal_correct':result['task']['goal_confirmed'] and result['task']['goal']==case['expected_goal'],
                'field_confirmed':result['task']['entity_key_confirmed'],'questions':spent['questions'],
                'audit_runs':spent['audit_runs'],'unique_profiles':len(result['coverage']['profiles']),
                'repeated_profiles':spent['audit_runs']-len(result['coverage']['profiles']),
                'exact_claims':sum(c['claim_type'] in ('byte_identity','pixel_identity') for c in result['claims']),
                'candidates':result['unique_candidate_pairs'],'spent':spent,'budget_adherence':adherence,
                'scripted_requests':len(model['entries']),'scripted_output_tokens':sum(e.get('output_tokens') or 0 for e in model['entries']),
                'source_unchanged':result['coverage']['source_unchanged'],'rounds':rounds,
                'report':str((latest/'report.json').relative_to(root)),'issues':result['issues']})
            print(json.dumps(rows[-1],ensure_ascii=False),flush=True)
    write_json(root/'metrics.json',{'status':'passed' if all(r['budget_adherence'] and r['source_unchanged'] and r['repeated_profiles']==0 for r in rows) else 'failed',
        'runs':len(rows),'rows':rows,'real_model_calls':0,'business_data':'not_run','human_participants':0,
        'agent_superiority':'not_established','frozen_sha256':file_hash(root/'frozen.json')},exclusive=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['prepare','freeze','run']);parser.add_argument('--root',type=Path,required=True)
    args=parser.parse_args();{'prepare':prepare,'freeze':freeze,'run':run}[args.action](args.root.resolve())
