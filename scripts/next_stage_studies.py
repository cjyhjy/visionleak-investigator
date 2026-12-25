"""Prepare/run new stronger-baseline, synthetic scale and live-initial interaction studies.
Every schedule uses real Core. No test labels are passed to workers or models.
"""
from pathlib import Path
import argparse,itertools,json,shutil,sys
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from visionleak_investigator.common import PROJECT,read_json,write_json,digest,file_hash,now
from visionleak_investigator.demo import make_dataset
from visionleak_investigator.domain import input_manifest
from visionleak_investigator.deepseek import MODEL,ENDPOINT,provider_prompt
from visionleak_investigator.interaction_fixture import make_interaction_suite
from visionleak_investigator.evaluation_data import freeze_catalog,verify_frozen
from visionleak_investigator.core import execute
from visionleak_investigator.workflow import code_digest

p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['prepare-stress','prepare-interaction','freeze','run']);p.add_argument('--root',type=Path,required=True);a=p.parse_args();root=a.root.resolve();suite=root/'suite'

def authorize(catalog,protocol):
 session=root.name+'-20261028';bindings=[]
 for row in catalog['tasks']:
  path=suite/row['task_path'];task=read_json(path);registry=read_json(suite/row['registry_path'])
  task['limits'].update(max_agent_steps=16,max_tool_calls=40,max_llm_requests=16,max_llm_output_tokens=2048,remote_budget_cny=0,model_billing_policy='provider_balance_only')
  task['privacy'].update(remote_model_allowed=True,disclosure='aggregates_only',consent_ref=session)
  write_json(path,task);bindings.append({'task_digest':digest(task),'registry_digest':digest(registry)})
 config={'schema_version':1,'session_id':session,'consent_ref':session,'authorized_by':'project owner in current chat',
  'authorization':'Owner requested stronger deterministic baseline, scale stress testing and real interaction C/D; only aggregate observations; no price estimation or automatic retry.',
  'provider':'deepseek','model':MODEL,'endpoint':ENDPOINT,'disclosure':'aggregates_only','billing_policy':'provider_balance_only','planner_policy':'coverage-v2',
  'session_limits':{'max_llm_requests':512,'max_llm_output_tokens':2048,'remote_budget_cny':0},'task_bindings':bindings,'session_ledger':str((root/'session-ledger.json').relative_to(PROJECT))}
 write_json(PROJECT/f'configs/{root.name}.private.json',config,exclusive=True)
 protocol['model_configuration']={'status':'configured','provider':'deepseek','model_id':MODEL,'endpoint':ENDPOINT,'prompt_digest':digest(provider_prompt(config)),'authorization_digest':digest(config)}
 write_json(suite/'catalog.json',catalog);write_json(suite/'protocol.json',protocol)

if a.action=='prepare-interaction':
 catalog,protocol=make_interaction_suite(suite,seed_start=2026102800)
 protocol['repetitions']=2
 authorize(catalog,protocol)
 write_json(root/'design.json',{'prepared_at':now(),'scope':'Synthetic live-initial-planning C/D with fixed scripted answer broker and deterministic host revisions; not humans or model replanning after answers',
  'scenarios':12,'repetitions':2,'conditions':['C','D'],'runs':48,'seed_start':2026102800,'new_source_seeds':True,
  'primary':['goal/field accuracy','necessary/excessive questions with model/host origins separated','entity-risk full denominators','failures/unresolved remain included'],
  'test_meaning':'Synthetic pipeline partitions only; no independent natural interaction generalization','no_tuning_after_freeze':True},exclusive=True)
 print('prepared 12 new synthetic interaction scenarios, 48 C/D runs')
elif a.action=='prepare-stress':
 suite.mkdir(parents=True,exist_ok=False);catalog={'schema_version':1,'sources':[],'tasks':[]}
 cases=[('scale030',5,96),('scale096',16,96),('scale300',50,96),('scale600',100,96),('hires096',16,1536)]
 for case_index,(tid,groups,side) in enumerate(cases):
  base=suite/'tasks'/tid
  for split in ('train','test','validation'):(base/'images'/split).mkdir(parents=True)
  image_sources={};origins={};exactgroups={}
  for g in range(groups):
   seed=2026102900+case_index*1000+g;tmp=root/'generation'/tid/str(g);make_dataset(tmp,seed)
   for path in sorted(tmp.glob('*/*.png')):
    rel=f'{path.parent.name}/g{g:03d}-{path.name}';dest=base/'images'/rel;shutil.copy2(path,dest)
    if side!=96:
     with Image.open(dest) as im:im.resize((side,side),Image.Resampling.NEAREST).save(dest)
    stem=path.stem;sid=tid+f'-{g:03d}-'+stem;derived=stem in ('002','003','004','005')
    image_sources[rel]=sid;origins[rel]=(g,'main' if stem!='006' else 'other');exactgroups[rel]=(g,'exact') if stem in ('001','002','003') else (g,stem)
    catalog['sources'].append({'source_id':sid,'source_group':f'seed-{seed}','entity_group':None,'session_group':None,'kind':'derived_image' if derived else 'synthetic',
      'path':str(dest.relative_to(suite)),'sha256':file_hash(dest),'parents':[tid+f'-{g:03d}-001'] if derived else [],'uri':f'generator://scale-v1/{seed}/{stem}',
      'license_identifier':'self-generated','license_evidence_url':f'generator://scale-v1/{seed}','redistribution':'allowed','acquired_at':now(),'known_core_data':False})
  task=read_json(PROJECT/'examples/task.example.json');task.update(task_id=tid,goal='content_audit',goal_confirmed=True,goal_evidence_refs=['scale-owner'],request_text='检查图像内容关系。',metadata_ref=None,context_refs=[],entity_key=None,entity_key_confirmed=False,entity_key_evidence_refs=[])
  # Use the supported maximum pair cap; 600 images still exceed its worst-case pair bound.
  task['limits'].update(max_pairs_per_audit=100000,max_tool_wall_seconds=300)
  reg={'datasets':{task['dataset_ref']:str(base/'images')},'documents':{},'confirmations':{'scale-owner':{'kind':'user.goal_confirmation','goal':'content_audit','actor':'host stress protocol'}}}
  write_json(base/'task.json',task);write_json(base/'registry.json',reg)
  manifest=input_manifest(base/'images',task['limits']);pairs=[(x,y) for x,y in itertools.combinations(image_sources,2) if x.split('/')[0]!=y.split('/')[0]]
  exact={tuple(sorted((x,y))) for x,y in pairs if exactgroups[x]==exactgroups[y]};related={tuple(sorted((x,y))) for x,y in pairs if origins[x]==origins[y]}-exact
  def labels(values):return {'coverage':'exhaustive','positive_pairs':[list(x) for x in sorted(values)],'negative_pairs':[]}
  truth={'schema_version':1,'task_id':tid,'dataset_manifest_digest':manifest['digest'],'goal':'content_audit','basis':{'kind':'synthetic_generation','description':f'{groups} independent procedural groups, {side}px; engineering resource experiment, not natural data.'},
    'exact':labels(exact),'related_excluding_exact':labels(related),'entity_goal_conflict':labels(set())}
  truthpath=suite/'evaluator-truth'/f'{tid}.json';write_json(truthpath,truth)
  catalog['tasks'].append({'task_id':tid,'benchmark_partition':'development','task_path':str((base/'task.json').relative_to(suite)),'registry_path':str((base/'registry.json').relative_to(suite)),'truth_path':str(truthpath.relative_to(suite)),'image_sources':image_sources})
 protocol={'conditions':['A','B','C','C_plus','D'],'repetitions':1,'policy_digest':file_hash(PROJECT/'configs/policy.json'),'model_configuration':None,'metric_definition':'catalog-pairs-v1'}
 authorize(catalog,protocol)
 write_json(root/'design.json',{'prepared_at':now(),'scope':'Synthetic engineering capacity; source family reuse within task, no natural generalization claim','cases':[{'task_id':n,'images':g*6,'side':s} for n,g,s in cases],
  'conditions':protocol['conditions'],'repetitions':1,'runs':25,'primary':'Actual runtime/RSS/coverage and conservative admission deferral versus measured fixed all; distinguish comparison and pixel limits',
  'pair_limit':100000,'comparison_limit':1000000,'total_decoded_pixel_limit':300000000,'single_audit_pixel_cap':100000000,'no_tuning_after_freeze':True},exclusive=True)
 print('prepared 5 stress cases: 30/96/300/600 small images and 96 high-resolution images')
elif a.action=='freeze':
 value=freeze_catalog(read_json(suite/'catalog.json'),suite,read_json(suite/'protocol.json'),root/'frozen.json')
 print(json.dumps({'freeze_digest':value['freeze_digest'],'code_digest':value['code_digest']}))
else:
 catalog=read_json(suite/'catalog.json');protocol=read_json(suite/'protocol.json');frozen=read_json(root/'frozen.json')
 interaction=protocol['metric_definition']=='interaction-v1';summaries=[]
 for partition in ('development','validation','test'):
  if not any(t['benchmark_partition']==partition for t in catalog['tasks']):continue
  verify_frozen(frozen,catalog,suite,protocol,partition=partition)
  output=root/'results'/partition;command='eval-interaction' if interaction else 'eval-run'
  argv=[sys.executable,'-m','visionleak_investigator.cli',command,'--catalog',str(suite/'catalog.json'),'--root',str(suite),'--protocol',str(suite/'protocol.json'),'--frozen',str(root/'frozen.json'),'--partition',partition,'--out',str(output),'--provider-config',str(PROJECT/f'configs/{root.name}.private.json')]
  result=execute(argv,PROJECT,root/'orchestration'/partition,3600)
  if result['error'] or result['exit_code'] not in (0,2):raise RuntimeError('Study stopped; original evidence retained; no retry')
  m=read_json(output/'metrics.json');summaries.append({'partition':partition,'status':m['status'],'model_calls':m['model_calls']})
  print(json.dumps(summaries[-1]),flush=True)
  if (root/'session-ledger.json').exists() and read_json(root/'session-ledger.json')['halted']:raise RuntimeError('Provider session halted; no retry')
 write_json(root/'execution.json',{'status':'completed_with_failures' if any(s['status']=='completed_with_failures' for s in summaries) else 'completed','code_digest':code_digest(),'partitions':summaries,'model_calls':sum(s['model_calls'] for s in summaries)},exclusive=True)
