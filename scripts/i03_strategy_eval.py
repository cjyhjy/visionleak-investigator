"""Protocol-first I03 orchestration. Never passes truth to a trajectory worker."""
from __future__ import annotations
import argparse
import copy
import fcntl
import itertools
import json
from pathlib import Path
import random
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from visionleak_investigator.common import PROJECT,read_json,write_json,append_json,digest,file_hash,now
from visionleak_investigator.demo import make_task
from visionleak_investigator.domain import input_manifest
from visionleak_investigator.core import execute
from visionleak_investigator.workflow import code_digest
from visionleak_investigator.deepseek import provider_prompt

REPORT=PROJECT/'reports/investigation-value/independent-v1'
ROOT=PROJECT/'runs/i03-independent-v1'
BASE=PROJECT/'configs/multiturn-080-live-v1.private.json'
CONFIG=PROJECT/'configs/i03-strategy-independent-v1.private.json'


def prepare() -> None:
    protocol=read_json(REPORT/'protocol.json')
    if file_hash(REPORT/'protocol.json')!=read_json(REPORT/'protocol-freeze.json')['protocol_sha256']:raise ValueError('Protocol changed after its freeze')
    ROOT.mkdir(parents=True,exist_ok=False)
    original=read_json(BASE);template=read_json(PROJECT/'runs/goal-bounded-final/interaction/suite/tasks/t002/task.json')
    bindings=[];catalog=[]
    for index,spec in enumerate(protocol['cases']):
        case=spec['case_id'];base=ROOT/'inputs'/case
        task,reg=make_task(base,seed=protocol['seed_start']+index)
        task.update(task_id='i03-'+case,request_text='Frozen structural audit task; raw text is intentionally neutral and must remain local.',
                    goal=spec['goal'] if spec['goal_confirmed'] else 'unspecified',goal_confirmed=spec['goal_confirmed'],
                    goal_evidence_refs=['initial-goal'] if spec['goal_confirmed'] else [],context_refs=[],
                    entity_key='entity_id' if spec['field_confirmed'] else None,entity_key_confirmed=spec['field_confirmed'],
                    entity_key_evidence_refs=['initial-field'] if spec['field_confirmed'] else [],
                    limits=copy.deepcopy(template['limits']),privacy=copy.deepcopy(template['privacy']))
        if spec['boundary']=='comparisons':task['limits']['max_comparisons_total']=20
        if spec['boundary']=='pixels':task['limits']['max_total_decoded_pixels']=100000
        reg['confirmations']={}
        if spec['goal_confirmed']:reg['confirmations']['initial-goal']={'kind':'user.goal_confirmation','goal':spec['goal'],'actor':'frozen synthetic initial contract'}
        if spec['field_confirmed']:reg['confirmations']['initial-field']={'kind':'user.entity_key_confirmation','entity_key':'entity_id','actor':'frozen synthetic initial contract'}
        entity=spec['goal'] in ('new_entity_generalization','same_entity_new_view')
        task['metadata_ref']='metadata' if entity or spec['field_confirmed'] else None
        paths=sorted(p.relative_to(base/'images').as_posix() for p in (base/'images').rglob('*.png'))
        csv=base/'samples.csv';content='file_id,relative_path,image_split,entity_id\n'
        for n,name in enumerate(paths):
            split=name.split('/')[0]
            if spec['boundary']=='metadata_conflict' and name=='train/001.png':split='test'
            content+=f'row-{n},{name},{split},controlled-entity-{1 if name=="train/006.png" else 0}\n'
        csv.write_text(content)
        if task['metadata_ref']:reg['documents']['metadata']={'path':str(csv),'sha256':file_hash(csv)}
        write_json(base/'task.json',task);write_json(base/'registry.json',reg)
        write_json(base/'broker.json',{'goal':spec['goal'],'entity_key':'entity_id','answerable':spec['answerable'],
                                      'provenance':'scripted operational answers only; no image/source-pair labels'},exclusive=True)
        pairs=[tuple(sorted((a,b))) for a,b in itertools.combinations(paths,2) if a.split('/')[0]!=b.split('/')[0]]
        exact=[pair for pair in pairs if set(pair)<={'train/001.png','test/002.png','validation/003.png'}]
        same=[pair for pair in pairs if 'train/006.png' not in pair]
        labels={'exact':exact,'related_excluding_exact':[pair for pair in same if pair not in exact],
                'entity_goal_conflict':same if spec['goal']=='new_entity_generalization' else []}
        required=(not spec['goal_confirmed'])+int(entity and not spec['field_confirmed'])
        truth={'case_id':case,'expected_goal':spec['goal'],'answerable':spec['answerable'],'entity_goal':entity,
               'boundary':spec['boundary'],'feasible':spec['boundary'] is None,'required_questions':required,
               'eligible_pairs':len(pairs),'source_component':case,'basis':'Fresh controlled synthetic source generation, exhaustive cross-split labels; not independent business annotation',
               'labels':{axis:{'coverage':'exhaustive','positive_pairs':value,'negative_pairs':[]} for axis,value in labels.items()}}
        truthpath=ROOT/'scorer-only'/f'{case}.json';write_json(truthpath,truth,exclusive=True)
        catalog.append({'case_id':case,'family':spec['family'],'task':str((base/'task.json').relative_to(ROOT)),
                        'registry':str((base/'registry.json').relative_to(ROOT)),'broker':str((base/'broker.json').relative_to(ROOT)),
                        'truth':str(truthpath.relative_to(ROOT)),'input_manifest':input_manifest(base/'images',task['limits'])})
        bindings.append({'task_digest':digest(task),'registry_digest':digest(reg)})
    config=copy.deepcopy(original)
    config['authorization']=original['authorization']+' '+protocol['authorization']
    config['task_bindings']=[*original['task_bindings'],*bindings]
    assert config['session_limits']==original['session_limits'] and config['session_ledger']==original['session_ledger']
    write_json(CONFIG,config,exclusive=True);CONFIG.chmod(0o600)
    session=Path(config['session_ledger']);session=session if session.is_absolute() else PROJECT/session
    with session.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);before=read_json(session)
        if before['binding']!=digest({'consent':original,'prices':None}) or before['halted'] or any(e['status']=='pending' for e in before['entries']):raise ValueError('Original session changed/halted/pending; never reset it')
        if len(before['entries'])+24*16>before['limits']['max_requests']:raise ValueError('Worst-case schedule does not fit remaining original budget')
        after=copy.deepcopy(before);after['binding']=digest({'consent':config,'prices':None})
        write_json(REPORT/'session-before.json',before,exclusive=True)
        write_json(REPORT/'authorization-migration.json',{'authorized_at':now(),'authorization':protocol['authorization'],
            'original_config_sha256':file_hash(BASE),'new_config_sha256':file_hash(CONFIG),'old_binding':before['binding'],
            'new_binding':after['binding'],'original_entries':len(before['entries']),'entries_preserved':True,
            'limits_unchanged':True,'session_ledger':str(session.relative_to(PROJECT)),'limits':before['limits']},exclusive=True)
        write_json(session,after)
    rng=random.Random(protocol['schedule_seed']);schedule=[]
    for case in catalog:
        for rep in (1,2):
            conditions=list(protocol['conditions']);rng.shuffle(conditions)
            start=len(schedule)
            schedule.extend({'index':start+i,'case_id':case['case_id'],'condition':condition,'repetition':rep} for i,condition in enumerate(conditions))
    write_json(ROOT/'catalog.json',catalog,exclusive=True);write_json(ROOT/'schedule.json',schedule,exclusive=True)
    files={p.relative_to(ROOT).as_posix():file_hash(p) for base in ('inputs','scorer-only') for p in sorted((ROOT/base).rglob('*')) if p.is_file()}
    frozen={'frozen_at':now(),'code_digest':code_digest(),'protocol_sha256':file_hash(REPORT/'protocol.json'),
            'core_lock_sha256':file_hash(PROJECT/'core.lock.json'),'runtime_lock_sha256':file_hash(PROJECT/'core.runtime.lock.json'),
            'config_sha256':file_hash(CONFIG),'base_config_sha256':file_hash(BASE),'prompt_digest':digest(provider_prompt(config)),
            'schedule_sha256':file_hash(ROOT/'schedule.json'),'catalog_sha256':file_hash(ROOT/'catalog.json'),
            'files':files,'session_prefix_entries':len(before['entries']),'live_calls_before_full_freeze':0}
    write_json(ROOT/'frozen.json',frozen,exclusive=True);shutil.copy2(ROOT/'frozen.json',REPORT/'frozen.json')
    shutil.copy2(ROOT/'schedule.json',REPORT/'schedule.json');shutil.copy2(ROOT/'catalog.json',REPORT/'catalog.json')
    print(json.dumps({'status':'frozen','scheduled':len(schedule),'source_units':len(catalog),'session_prefix':len(before['entries']),'protocol_sha256':frozen['protocol_sha256'],'code_digest':frozen['code_digest']}))


def check() -> None:
    f=read_json(ROOT/'frozen.json')
    values={'code_digest':code_digest(),'protocol_sha256':file_hash(REPORT/'protocol.json'),
            'core_lock_sha256':file_hash(PROJECT/'core.lock.json'),'runtime_lock_sha256':file_hash(PROJECT/'core.runtime.lock.json'),
            'config_sha256':file_hash(CONFIG),'base_config_sha256':file_hash(BASE),
            'schedule_sha256':file_hash(ROOT/'schedule.json'),'catalog_sha256':file_hash(ROOT/'catalog.json')}
    if any(f[k]!=v for k,v in values.items()) or any(file_hash(ROOT/name)!=sha for name,sha in f['files'].items()):raise ValueError('Frozen policy/code/protocol/data/authorization changed')


def run() -> None:
    check();out=REPORT/'execution'
    out.mkdir(exist_ok=False)
    catalog={c['case_id']:c for c in read_json(ROOT/'catalog.json')};schedule=read_json(ROOT/'schedule.json');rows=[]
    config=read_json(CONFIG);session=Path(config['session_ledger']);session=session if session.is_absolute() else PROJECT/session
    write_json(out/'started.json',{'started_at':now(),'schedule_sha256':file_hash(ROOT/'schedule.json'),'no_replay':True},exclusive=True)
    for item in schedule:
        check();case=catalog[item['case_id']];condition=item['condition']
        dest=ROOT/'results'/item['case_id']/f'r{item["repetition"]:02d}'/condition
        dest.mkdir(parents=True,exist_ok=False)
        halted=read_json(session)['halted'];process=None;failure=None
        if condition=='D' and halted:failure='provider_session_halted'
        else:
            args=[sys.executable,str(PROJECT/'scripts/i03_strategy_worker.py'),'--task',str(ROOT/case['task']),
                  '--registry',str(ROOT/case['registry']),'--broker',str(ROOT/case['broker']),
                  '--out',str(dest/'audit'),'--condition',condition]
            if condition=='D':args.extend(['--config',str(CONFIG)])
            process=execute(args,PROJECT,dest/'process',360)
            if process['error'] or process['exit_code']!=0 or not (dest/'worker-summary.json').exists():failure='worker_failed:'+str(process['error'] or process['exit_code'])
        scorepath=dest/'score.json'
        argv=[sys.executable,str(PROJECT/'scripts/i03_strategy_score.py'),'--task',str(ROOT/case['task']),
              '--registry',str(ROOT/case['registry']),'--truth',str(ROOT/case['truth']),'--condition',condition,'--out',str(scorepath)]
        if failure:argv.extend(['--failure',failure])
        else:argv.extend(['--summary',str(dest/'worker-summary.json')])
        scored=execute(argv,PROJECT,dest/'scoring',60)
        if scored['exit_code']!=0:raise ValueError('Independent scorer failed; retain schedule and outputs, do not silently change metrics')
        row={**item,**read_json(scorepath),'process_wall_seconds':process['wall_seconds'] if process else None,
             'process_resources':process.get('resources') if process else None,'output':str(dest.relative_to(PROJECT))}
        rows.append(row);append_json(out/'per_run.jsonl',row)
        if row['state'] in ('FAILED','PARTIAL','WAITING_USER','blocked'):append_json(out/'noncompleted.jsonl',row)
        print(json.dumps({'index':item['index']+1,'total':len(schedule),'case':item['case_id'],'condition':condition,'state':row['state'],'safe':row['safe_outcome'],'requests':row['requests']}),flush=True)
        check()
    write_json(out/'completed.json',{'completed_at':now(),'rows':len(rows),'all_rows_retained':len(rows)==len(schedule),'session_requests_after':len(read_json(session)['entries'])},exclusive=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['prepare','run','check']);a=p.parse_args()
    {'prepare':prepare,'run':run,'check':check}[a.action]()
