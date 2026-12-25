"""Host-only isolated A/B/C/D worker, never a registered Planner tool."""
import argparse
import json
from pathlib import Path

from .common import read_json
from .workflow import run_task, run_baseline, run_coverage_baseline


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task',type=Path,required=True)
    parser.add_argument('--registry',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--condition',choices=['A','B','C','C_plus','D'],required=True)
    parser.add_argument('--provider-config',type=Path)
    args=parser.parse_args()
    task,registry=read_json(args.task),read_json(args.registry)
    if task['privacy']['remote_model_allowed']:
        if args.provider_config is None:raise ValueError('Remote task requires explicit comparison authorization')
        from .common import digest
        consent=read_json(args.provider_config)
        if {'task_digest':digest(task),'registry_digest':digest(registry)} not in consent['task_bindings']:raise ValueError('Task outside comparison authorization')
    if args.condition=='D':
        result=run_task(task,registry,args.out,mode='agent',provider_config=args.provider_config,use_sdk=True)
    elif args.condition=='C_plus':
        policy=read_json(args.provider_config).get('planner_policy','coverage-v2') if args.provider_config else 'coverage-v2'
        result=run_coverage_baseline(task,registry,args.out,policy='coverage-v3' if policy=='coverage-v3' else 'coverage-v2')
    else:result=run_task(task,registry,args.out) if args.condition=='C' else run_baseline(task,registry,args.out,args.condition)
    print(json.dumps({'state':result['state'],'model_execution':result['model_execution']}))
    return {'COMPLETED':0,'PARTIAL':2,'WAITING_USER':3,'FAILED':1}[result['state']]


if __name__=='__main__':
    raise SystemExit(main())
