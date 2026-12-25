"""Execute the preregistered old/new policy comparison; never tune or retry a partition."""
from pathlib import Path
import argparse,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from visionleak_investigator.common import PROJECT,read_json,write_json,file_hash,digest,now
from visionleak_investigator.evaluation_data import freeze_catalog,verify_frozen
from visionleak_investigator.core import execute
from visionleak_investigator.workflow import code_digest

p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['freeze','run']);p.add_argument('--root',type=Path,required=True);a=p.parse_args();root=a.root.resolve();suite=root/'suite'
catalog=read_json(suite/'catalog.json');variants=[('control','protocol-control.json','natural-cd-v2-control.private.json'),('optimized','protocol.json','natural-cd-v2.private.json')]
if a.action=='freeze':
 for label,protocol,config in variants:
  value=freeze_catalog(catalog,suite,read_json(suite/protocol),root/f'frozen-{label}.json')
  print(json.dumps({'policy':label,'freeze_digest':value['freeze_digest'],'code_digest':value['code_digest']}))
 write_json(root/'paired-freeze.json',{'created_at':now(),'code_digest':code_digest(),'paired_protocol_sha256':file_hash(root/'paired-protocol.json'),
  'freezes':{label:file_hash(root/f'frozen-{label}.json') for label,_,_ in variants},'source_sha256':file_hash(suite/'catalog.json'),
  'provider_configs':{label:file_hash(PROJECT/'configs'/config) for label,_,config in variants}},exclusive=True)
else:
 pair=read_json(root/'paired-freeze.json');assert pair['code_digest']==code_digest()
 assert pair['paired_protocol_sha256']==file_hash(root/'paired-protocol.json')
 for label,protocol,config in variants:
  assert pair['freezes'][label]==file_hash(root/f'frozen-{label}.json')
  assert pair['provider_configs'][label]==file_hash(PROJECT/'configs'/config)
  verify_frozen(read_json(root/f'frozen-{label}.json'),catalog,suite,read_json(suite/protocol),partition='test')
 summaries=[]
 for partition in ('development','validation','test'):
  for label,protocol,config in variants:
   output=root/'results'/label/partition
   argv=[sys.executable,'-m','visionleak_investigator.cli','eval-run','--catalog',str(suite/'catalog.json'),'--root',str(suite),'--protocol',str(suite/protocol),'--frozen',str(root/f'frozen-{label}.json'),'--partition',partition,'--out',str(output),'--provider-config',str(PROJECT/'configs'/config)]
   result=execute(argv,PROJECT,root/'orchestration'/label/partition,1800)
   if result['error'] or result['exit_code']!=0:raise RuntimeError(f'{label}/{partition} stopped; original outputs preserved, no retry')
   metrics=read_json(output/'metrics.json')
   if metrics['status']!='completed_live_model':raise RuntimeError('Incomplete registered schedule; no retry')
   row={'variant':label,'partition':partition,'status':metrics['status'],'model_calls':metrics['model_calls'],'runs':metrics['runs']}
   summaries.append(row);print(json.dumps(row),flush=True)
 write_json(root/'paired-execution.json',{'status':'completed','code_digest':code_digest(),'partitions':summaries,'model_calls':sum(s['model_calls'] for s in summaries),'worker_runs':192,'D_runs':48},exclusive=True)
