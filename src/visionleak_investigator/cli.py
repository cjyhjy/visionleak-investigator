from __future__ import annotations
import argparse,json,sys
from pathlib import Path
from .common import PROJECT,read_json,write_json
from .core import CoreAdapter
from .workflow import run_task
from .demo import make_task

def main() -> int:
    p=argparse.ArgumentParser(prog='vli',description='Local deterministic evidence audit; models disabled by default')
    sub=p.add_subparsers(dest='command',required=True)
    d=sub.add_parser('doctor');d.add_argument('--core-path',type=Path);d.add_argument('--out',type=Path)
    d=sub.add_parser('demo');d.add_argument('--out',type=Path,required=True)
    r=sub.add_parser('run');r.add_argument('--task',type=Path,required=True);r.add_argument('--registry',type=Path,required=True);r.add_argument('--out',type=Path,required=True);r.add_argument('--mode',choices=['rules','coverage-rules','coverage-rules-v3','agent'],default='rules');r.add_argument('--profiles');r.add_argument('--provider-config',type=Path);r.add_argument('--env-file',type=Path);r.add_argument('--sdk',action='store_true')
    r=sub.add_parser('report');r.add_argument('--run',type=Path,required=True);r.add_argument('--format',choices=['html','json'],default='html');r.add_argument('--artifact-only',action='store_true')
    r=sub.add_parser('resume');r.add_argument('--run',type=Path,required=True);r.add_argument('--answers',type=Path);r.add_argument('--continue-investigation',action='store_true');r.add_argument('--mode',choices=['coverage-rules-v3','agent'],default='coverage-rules-v3');r.add_argument('--provider-config',type=Path);r.add_argument('--env-file',type=Path);r.add_argument('--sdk',action='store_true');r.add_argument('--request-id',default='explicit-continuation')
    r=sub.add_parser('review-import');r.add_argument('--run',type=Path,required=True);r.add_argument('--review',type=Path,required=True)
    r=sub.add_parser('recover');r.add_argument('--run',type=Path,required=True)
    r=sub.add_parser('workbench');r.add_argument('--runs',type=Path,required=True);r.add_argument('--port',type=int,default=8765)
    r=sub.add_parser('plan-check');r.add_argument('--run',type=Path,required=True);r.add_argument('--manifest',type=Path,required=True);r.add_argument('--out',type=Path)
    r=sub.add_parser('proposal-export');r.add_argument('--run',type=Path,required=True);r.add_argument('--out',type=Path,required=True);r.add_argument('--format',choices=['json','csv'],default='json')
    r=sub.add_parser('evaluate');r.add_argument('--out',type=Path,required=True);r.add_argument('--tasks',type=int,default=12);r.add_argument('--suite',choices=['synthetic-engineering'],default='synthetic-engineering')
    for name in ('eval-validate','eval-freeze','eval-check','eval-run','eval-interaction'):
        r=sub.add_parser(name);r.add_argument('--catalog',type=Path,required=True);r.add_argument('--root',type=Path,required=True)
        r.add_argument('--out',type=Path,required=name in ('eval-freeze','eval-run','eval-interaction'))
        if name!='eval-validate':r.add_argument('--protocol',type=Path,required=True)
        if name in ('eval-check','eval-run','eval-interaction'):
            r.add_argument('--frozen',type=Path,required=True);r.add_argument('--partition',choices=['development','validation','test'],required=True)
        if name in ('eval-run','eval-interaction'):r.add_argument('--replay-of',type=Path)
        if name in ('eval-run','eval-interaction'):r.add_argument('--provider-config',type=Path)
    args=p.parse_args()
    try:
        if args.command=='workbench':
            from .workbench import make_server
            if not 0<=args.port<=65535:raise ValueError('Invalid loopback port')
            server=make_server(args.runs,args.port)
            print(json.dumps({'url':f'http://127.0.0.1:{server.server_port}/','registered_audits':len(server.app.runs),'model_calls':'disabled'}),flush=True)
            try:server.serve_forever()
            except KeyboardInterrupt:pass
            finally:server.server_close()
            return 0
        if args.command=='proposal-export':
            from .proposal_export import export_proposal
            print(json.dumps(export_proposal(args.run,args.out,format=args.format),ensure_ascii=False));return 0
        if args.command=='plan-check':
            from .plan_check import check_plan
            value=check_plan(args.run,args.manifest,out=args.out)
            print(json.dumps(value,ensure_ascii=False));return 2 if value['known_conflicts_remaining'] else 0
        if args.command in ('eval-validate','eval-freeze','eval-check','eval-run','eval-interaction'):
            from .evaluation_data import validate_catalog,freeze_catalog,verify_frozen
            catalog=read_json(args.catalog);root=args.root.resolve()
            if args.command=='eval-validate':value=validate_catalog(catalog,root)
            elif args.command=='eval-freeze':value=freeze_catalog(catalog,root,read_json(args.protocol),args.out)
            elif args.command in ('eval-run','eval-interaction'):
                from .evaluation_runner import run_catalog
                from .interaction_evaluation import run_interaction
                runner=run_interaction if args.command=='eval-interaction' else run_catalog
                value=runner(catalog,root,read_json(args.protocol),args.frozen,args.out,partition=args.partition,replay_of=args.replay_of,provider_config=args.provider_config)
                print(json.dumps(value,ensure_ascii=False));return 1 if value['status']=='rejected' else 2 if value['status']=='completed_with_failures' else 0
            else:value=verify_frozen(read_json(args.frozen),catalog,root,read_json(args.protocol),partition=args.partition)
            if args.out and args.command!='eval-freeze':write_json(args.out,value,exclusive=True)
            print(json.dumps(value,ensure_ascii=False));return 0
        if args.command=='doctor':
            value=CoreAdapter(args.core_path).doctor()
            if args.out:write_json(args.out,value,exclusive=True)
            print(json.dumps(value,ensure_ascii=False));return 0
        if args.command=='demo':make_task(args.out);print(args.out.resolve());return 0
        if args.command=='report':
            from .integrity import verify_run
            verify_run(args.run,check_input=not args.artifact_only);print((args.run/f'report.{args.format}').resolve());return 0
        if args.command=='evaluate':
            from .evaluation import run_engineering_suite
            print(json.dumps(run_engineering_suite(args.out.resolve(),args.tasks),ensure_ascii=False));return 0
        if args.command=='recover':
            from .recovery import recover_interrupted
            value=recover_interrupted(args.run);print(json.dumps({'state':value['state'],'report':str((args.run/'report.html').resolve())}));return 2 if value['state']=='PARTIAL' else 0
        if args.command in ('resume','review-import'):
            from .interaction import resume_run,import_review
            if args.command=='resume':
                if args.answers:result=resume_run(args.run,read_json(args.answers))
                elif not args.continue_investigation:raise ValueError('Provide --answers or explicitly --continue-investigation')
            else:result=import_review(args.run,read_json(args.review))
            if args.command=='resume' and args.continue_investigation:
                from .interaction import continue_run
                from .common import digest
                identity=digest([read_json(args.answers) if args.answers else None,args.request_id])
                result=continue_run(args.run,mode=args.mode,provider_config=args.provider_config,env_file=args.env_file,use_sdk=args.sdk,request_id=identity)
            destination=Path(result['revision']['path'])
        else:
            result=run_task(read_json(args.task),read_json(args.registry),args.out,mode=args.mode,profiles=args.profiles.split(',') if args.profiles else None,provider_config=args.provider_config,env_file=args.env_file,use_sdk=args.sdk);destination=args.out
        print(json.dumps({'state':result['state'],'report':str((destination/'report.html').resolve()),'model_execution':result['model_execution']},ensure_ascii=False))
        return {'COMPLETED':0,'PARTIAL':2,'WAITING_USER':3,'FAILED':1}[result['state']]
    except (ValueError,OSError) as e:print(json.dumps({'status':'failed','error':str(e)},ensure_ascii=False),file=sys.stderr);return 1
if __name__=='__main__':sys.exit(main())
