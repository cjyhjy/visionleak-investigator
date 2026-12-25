"""Fresh synthetic v2/v3 acceptance: same task inputs, frozen before real calls.
No old photo test is read or rerun; answer revisions remain deterministic host work.
"""
from pathlib import Path
import argparse,itertools,json,shutil,sys
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from visionleak_investigator.common import PROJECT,read_json,write_json,digest,file_hash,now
from visionleak_investigator.demo import make_dataset
from visionleak_investigator.domain import input_manifest
from visionleak_investigator.interaction_fixture import make_interaction_suite
from visionleak_investigator.deepseek import MODEL,ENDPOINT,provider_prompt
from visionleak_investigator.evaluation_data import freeze_catalog,verify_frozen
from visionleak_investigator.core import execute
from visionleak_investigator.workflow import code_digest

p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['prepare','freeze','run']);p.add_argument('--root',type=Path,required=True);p.add_argument('--seed-offset',type=int,default=0);p.add_argument('--focus-clarification',action='store_true');a=p.parse_args();root=a.root.resolve()

def prepare_scale(suite):
    suite.mkdir(parents=True,exist_ok=False);catalog={'schema_version':1,'sources':[],'tasks':[]}
    cases=[('small030',5,96,1000000,100000),('small096',16,96,1000000,100000),('small300',50,96,1000000,100000),('small600',100,96,1000000,100000),('hires096',16,1536,1000000,100000),('budget006',1,96,20,100000),('pairs030',5,96,1000000,10)]
    for index,(tid,groups,side,comparison_cap,pair_cap) in enumerate(cases):
        base=suite/'tasks'/tid
        for split in ('train','test','validation'):(base/'images'/split).mkdir(parents=True)
        sources={};origins={};exact={}
        for g in range(groups):
            seed=2026200000+a.seed_offset+index*1000+g;generated=root/'generation'/tid/str(g);make_dataset(generated,seed)
            for path in sorted(generated.glob('*/*.png')):
                rel=f'{path.parent.name}/g{g:03d}-{path.name}';dest=base/'images'/rel;shutil.copy2(path,dest)
                if side!=96:
                    with Image.open(dest) as im:im.resize((side,side),Image.Resampling.NEAREST).save(dest)
                stem=path.stem;sid=tid+f'-{g:03d}-'+stem;sources[rel]=sid
                origins[rel]=(g,'other' if stem=='006' else 'main');exact[rel]=(g,'exact' if stem in ('001','002','003') else stem)
                catalog['sources'].append({'source_id':sid,'source_group':f'seed-{seed}','entity_group':None,'session_group':None,'kind':'derived_image' if stem in ('002','003','004','005') else 'synthetic',
                    'path':str(dest.relative_to(suite)),'sha256':file_hash(dest),'parents':[tid+f'-{g:03d}-001'] if stem in ('002','003','004','005') else [],'uri':f'generator://goal-bounded-v1/{seed}/{stem}',
                    'license_identifier':'self-generated','license_evidence_url':f'generator://goal-bounded-v1/{seed}','redistribution':'allowed','acquired_at':now(),'known_core_data':False})
        task=read_json(PROJECT/'examples/task.example.json');task.update(task_id=tid,goal='content_audit',goal_confirmed=True,goal_evidence_refs=['owner-goal'],request_text='Check registered image content relationships.',metadata_ref=None,context_refs=[],entity_key=None,entity_key_confirmed=False,entity_key_evidence_refs=[])
        task['limits'].update(max_pairs_per_audit=pair_cap,max_comparisons_total=comparison_cap)
        registry={'datasets':{task['dataset_ref']:str(base/'images')},'documents':{},'confirmations':{'owner-goal':{'kind':'user.goal_confirmation','goal':'content_audit','actor':'synthetic protocol owner'}}}
        write_json(base/'task.json',task);write_json(base/'registry.json',registry)
        manifest=input_manifest(base/'images',task['limits']);pairs=[tuple(sorted((x,y))) for x,y in itertools.combinations(sources,2) if x.split('/')[0]!=y.split('/')[0]]
        e={p for p in pairs if exact[p[0]]==exact[p[1]]};r={p for p in pairs if origins[p[0]]==origins[p[1]]}-e
        def labels(values):return {'coverage':'exhaustive','positive_pairs':[list(x) for x in sorted(values)],'negative_pairs':[]}
        truth={'schema_version':1,'task_id':tid,'dataset_manifest_digest':manifest['digest'],'goal':'content_audit','basis':{'kind':'synthetic_generation','description':'New procedural groups, controlled lineage; engineering acceptance only.'},'exact':labels(e),'related_excluding_exact':labels(r),'entity_goal_conflict':labels(set())}
        truthpath=suite/'evaluator-truth'/f'{tid}.json';write_json(truthpath,truth)
        catalog['tasks'].append({'task_id':tid,'benchmark_partition':'development','task_path':str((base/'task.json').relative_to(suite)),'registry_path':str((base/'registry.json').relative_to(suite)),'truth_path':str(truthpath.relative_to(suite)),'image_sources':sources})
    protocol={'conditions':['A','B','C','C_plus','D'],'repetitions':1,'policy_digest':file_hash(PROJECT/'configs/policy.json'),'model_configuration':None,'metric_definition':'catalog-pairs-v1'}
    return catalog,protocol


def config_path(study,version):return PROJECT/'configs'/f'{root.name}-{study}-{version}.private.json'

if a.action=='prepare':
    root.mkdir(parents=True,exist_ok=False)
    for study in ('interaction','scale'):
        suite=root/study/'suite'
        if study=='interaction':
            catalog,protocol=make_interaction_suite(suite,seed_start=2026300000+a.seed_offset);protocol['repetitions']=2
            if a.focus_clarification:
                catalog['tasks']=[r for r in catalog['tasks'] if r['task_id'] in ('t001','t002')]
                source_ids={sid for r in catalog['tasks'] for sid in r['image_sources'].values()}
                catalog['sources']=[r for r in catalog['sources'] if r['source_id'] in source_ids]
                info=read_json(suite/'interaction-source.json');info['scenarios']=[r for r in info['scenarios'] if r['task_id'] in ('t001','t002')];write_json(suite/'interaction-source.json',info)
        else:catalog,protocol=prepare_scale(suite)
        bindings=[];consent=root.name+'-'+study+'-shared-inputs'
        for row in catalog['tasks']:
            path=suite/row['task_path'];task=read_json(path);registry=read_json(suite/row['registry_path'])
            task['limits'].update(max_tool_calls=40,max_agent_steps=16,max_llm_requests=16,max_llm_output_tokens=2048,remote_budget_cny=0,model_billing_policy='provider_balance_only')
            task['privacy'].update(remote_model_allowed=True,disclosure='aggregates_only',consent_ref=consent)
            write_json(path,task);bindings.append({'task_digest':digest(task),'registry_digest':digest(registry)})
        write_json(suite/'catalog.json',catalog)
        for version in ('v2','v3'):
            variant=root/study/version;variant.mkdir()
            config={'schema_version':1,'session_id':root.name+'-'+study+'-'+version,'consent_ref':consent,'authorized_by':'project owner in current chat',
                'authorization':'Owner requested entity clarification and conservative admission fixes, new development cases, frozen real acceptance; aggregate observations only; no monetary estimation or automatic API retry.',
                'provider':'deepseek','model':MODEL,'endpoint':ENDPOINT,'disclosure':'aggregates_only','billing_policy':'provider_balance_only','planner_policy':'coverage-'+version,
                'session_limits':{'max_llm_requests':512,'max_llm_output_tokens':2048,'remote_budget_cny':0},'task_bindings':bindings,'session_ledger':str((variant/'session-ledger.json').relative_to(PROJECT))}
            write_json(config_path(study,version),config,exclusive=True)
            model={'status':'configured','provider':'deepseek','model_id':MODEL,'endpoint':ENDPOINT,'prompt_digest':digest(provider_prompt(config)),'authorization_digest':digest(config)}
            write_json(variant/'protocol.json',{**protocol,'model_configuration':model},exclusive=True)
    write_json(root/'design.json',{'prepared_at':now(),'scope':'Synthetic engineering acceptance of goal prerequisites and bounded attempts; no independent natural/human/business claim',
        'studies':{'interaction':{'scenarios':2 if a.focus_clarification else 12,'repetitions':2,'versions':['v2','v3'],'runs':16 if a.focus_clarification else 96,'seed_start':2026300000+a.seed_offset},'scale':{'cases':7,'repetitions':1,'versions':['v2','v3'],'runs':70,'seed_start':2026200000+a.seed_offset}},
        'total_runs':86 if a.focus_clarification else 166,'D_runs':22 if a.focus_clarification else 62,'primary':['t002 missing entity-field question and full-denominator field/risk scores','measured scan completion under same limits','real caps/partial/no automatic rescan','model and deterministic C_plus parity'],
        'source_and_information_parity':'Exact same TaskSpec, images, registry, limits and scripted answer contract per study across versions; only explicit policy/prompt and authorization/session binding vary',
        'test_meaning':'Interaction synthetic partition names exercise once-only frozen pipeline; not natural generalization','preserve_prior_evidence':True,'no_changes_or_reruns_after_freeze':True},exclusive=True)
    print('Prepared fresh same-input v2/v3 synthetic runs; no model calls yet.')
elif a.action=='freeze':
    manifest=[]
    for study in ('interaction','scale'):
        suite=root/study/'suite';catalog=read_json(suite/'catalog.json')
        for version in ('v2','v3'):
            variant=root/study/version;protocol=read_json(variant/'protocol.json')
            frozen=freeze_catalog(catalog,suite,protocol,variant/'frozen.json')
            manifest.append({'study':study,'version':version,'freeze_digest':frozen['freeze_digest'],'code_digest':frozen['code_digest']})
    write_json(root/'paired-freeze.json',manifest,exclusive=True);print(json.dumps(manifest))
else:
    results=[]
    # Finish each study's v2/v3 pair before proceeding; process measurements do not overlap.
    for study in ('interaction','scale'):
        suite=root/study/'suite';catalog=read_json(suite/'catalog.json')
        for version in ('v2','v3'):
            variant=root/study/version;protocol=read_json(variant/'protocol.json');frozen=read_json(variant/'frozen.json')
            for partition in ('development','validation','test'):
                if not any(t['benchmark_partition']==partition for t in catalog['tasks']):continue
                verify_frozen(frozen,catalog,suite,protocol,partition=partition)
                output=variant/'results'/partition;command='eval-interaction' if study=='interaction' else 'eval-run'
                argv=[sys.executable,'-m','visionleak_investigator.cli',command,'--catalog',str(suite/'catalog.json'),'--root',str(suite),'--protocol',str(variant/'protocol.json'),'--frozen',str(variant/'frozen.json'),'--partition',partition,'--out',str(output),'--provider-config',str(config_path(study,version))]
                process=execute(argv,PROJECT,variant/'orchestration'/partition,3600)
                if process['error'] or process['exit_code'] not in (0,2):raise RuntimeError('Acceptance stopped; no retry, original evidence retained')
                m=read_json(output/'metrics.json');result={'study':study,'version':version,'partition':partition,'status':m['status'],'model_calls':m['model_calls']};results.append(result);print(json.dumps(result),flush=True)
                if read_json(variant/'session-ledger.json')['halted']:raise RuntimeError('Provider session halted; no retry')
    write_json(root/'execution.json',{'status':'completed_with_failures' if any(r['status']=='completed_with_failures' for r in results) else 'completed','code_digest':code_digest(),'partitions':results,'model_calls':sum(r['model_calls'] for r in results)},exclusive=True)
