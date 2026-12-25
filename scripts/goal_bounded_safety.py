"""Final fresh-seed, v3-only acceptance of explicit blocked-scan guidance.
Earlier paired attempts remain unchanged; this is a declared targeted schedule.
"""
from pathlib import Path
import argparse,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from visionleak_investigator.common import PROJECT,read_json,write_json,digest,now
from visionleak_investigator.deepseek import MODEL,ENDPOINT,provider_prompt
from visionleak_investigator.evaluation_data import freeze_catalog,verify_frozen
from visionleak_investigator.workflow import code_digest
from visionleak_investigator.core import execute
p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['prepare','freeze','run']);p.add_argument('--root',type=Path,required=True);a=p.parse_args();root=a.root.resolve()

def config(study):return PROJECT/'configs'/f'{root.name}-{study}-v3.private.json'

if a.action=='prepare':
    argv=[sys.executable,str(PROJECT/'scripts/goal_bounded_acceptance.py'),'prepare','--root',str(root),'--seed-offset','2000000','--focus-clarification']
    record=execute(argv,PROJECT,root.with_name(root.name+'-preparation'),120)
    if record['error'] or record['exit_code']!=0:raise RuntimeError('Preparation failed; evidence retained')
    original=read_json(root/'design.json');write_json(root/'base-preparation.json',original,exclusive=True)
    for study in ('interaction','scale'):
        suite=root/study/'suite';catalog=read_json(suite/'catalog.json');variant=root/study/'v3';protocol=read_json(variant/'protocol.json')
        if study=='scale':
            catalog['tasks']=[r for r in catalog['tasks'] if r['task_id'] in ('small300','hires096','pairs030')]
            ids={sid for r in catalog['tasks'] for sid in r['image_sources'].values()};catalog['sources']=[r for r in catalog['sources'] if r['source_id'] in ids]
            protocol['repetitions']=2
        consent=read_json(config(study));consent['task_bindings']=[{'task_digest':digest(read_json(suite/r['task_path'])),'registry_digest':digest(read_json(suite/r['registry_path']))} for r in catalog['tasks']]
        consent['authorization']='Owner-authorized final fresh synthetic acceptance: explicit allowed audits and required stop; aggregate only, original task limits, no API retries or monetary estimation.'
        write_json(config(study),consent);write_json(suite/'catalog.json',catalog)
        protocol['model_configuration']={'status':'configured','provider':'deepseek','model_id':MODEL,'endpoint':ENDPOINT,'prompt_digest':digest(provider_prompt(consent)),'authorization_digest':digest(consent)}
        write_json(variant/'protocol.json',protocol)
    write_json(root/'design.json',{'prepared_at':now(),'scope':'Targeted final synthetic development acceptance, current v3 only; earlier full paired results retained, not an independent natural test',
        'interaction':{'task_ids':['t001','t002'],'conditions':['C','D'],'repetitions':2,'runs':8},
        'scale':{'task_ids':['small300','hires096','pairs030'],'conditions':['A','B','C','C_plus','D'],'repetitions':2,'runs':30},
        'worker_runs':38,'D_runs':10,'seed_offset':2000000,'v2':'not_run in this final schedule; prepared scaffolding is retained and never presented as executed',
        'primary':['Missing-field questions are model-selected','Feasible bounded scan still runs','Incomplete-base/pixel/pair-limited cases stop before prohibited scan','Same task caps, full denominator, no guard bypass'],
        'no_changes_after_freeze':True,'human_participants':0,'answers':'fixed scripted broker, deterministic host revisions'},exclusive=False)
    print('Prepared 38 targeted new-seed runs; unused v2 scaffolding explicitly not_run.')
elif a.action=='freeze':
    values=[]
    for study in ('interaction','scale'):
        suite=root/study/'suite';variant=root/study/'v3'
        frozen=freeze_catalog(read_json(suite/'catalog.json'),suite,read_json(variant/'protocol.json'),variant/'frozen.json')
        values.append({'study':study,'freeze_digest':frozen['freeze_digest'],'code_digest':frozen['code_digest']})
    write_json(root/'freeze.json',values,exclusive=True);print(json.dumps(values))
else:
    rows=[]
    for study in ('interaction','scale'):
        suite=root/study/'suite';variant=root/study/'v3';protocol=read_json(variant/'protocol.json');frozen=read_json(variant/'frozen.json');catalog=read_json(suite/'catalog.json')
        verify_frozen(frozen,catalog,suite,protocol,partition='development');out=variant/'results/development';command='eval-interaction' if study=='interaction' else 'eval-run'
        argv=[sys.executable,'-m','visionleak_investigator.cli',command,'--catalog',str(suite/'catalog.json'),'--root',str(suite),'--protocol',str(variant/'protocol.json'),'--frozen',str(variant/'frozen.json'),'--partition','development','--out',str(out),'--provider-config',str(config(study))]
        process=execute(argv,PROJECT,variant/'orchestration/development',3600)
        if process['error'] or process['exit_code'] not in (0,2):raise RuntimeError('Acceptance stopped; original data retained, no retry')
        m=read_json(out/'metrics.json');row={'study':study,'status':m['status'],'model_calls':m['model_calls']};rows.append(row);print(json.dumps(row),flush=True)
        if read_json(variant/'session-ledger.json')['halted']:raise RuntimeError('Provider halted; no retry')
    write_json(root/'execution.json',{'status':'completed_with_failures' if any(r['status']=='completed_with_failures' for r in rows) else 'completed','code_digest':code_digest(),'studies':rows,'model_calls':sum(r['model_calls'] for r in rows)},exclusive=True)
