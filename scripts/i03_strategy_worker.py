"""Truth-free trajectory worker for the frozen I03 protocol. No score imports."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from visionleak_investigator.common import PROJECT,read_json,write_json,digest
from visionleak_investigator.workflow import run_baseline,run_coverage_baseline,run_task
from visionleak_investigator.interaction import resume_run,continue_run
from visionleak_investigator.integrity import verify_run


def trajectory(task: dict,registry: dict,broker: dict,out: Path,condition: str,config: Path|None) -> dict:
    started=time.monotonic();phases=[];answers=[];privacy=[]
    if condition=='D':
        from visionleak_investigator import deepseek
        original=deepseek.post_json
        def guarded(body,key):
            serialized=json.dumps(body,ensure_ascii=False)
            forbidden=(str(PROJECT),str(out),task['request_text'],'controlled-entity-','data:image','base64,','.png','.csv')
            if any(x in serialized for x in forbidden):raise ValueError('Raw/private data detected before transport')
            payload=json.loads(body['messages'][1]['content']);obs=payload['observation']
            if obs['entity_key'] not in (None,'confirmed-entity-column'):raise ValueError('Raw entity column disclosed')
            privacy.append({'request_sha256':digest(body),'observation_fields':sorted(obs),'raw_values_absent':True})
            write_json(out.parent/'privacy.json',privacy)
            return original(body,key)
        deepseek.post_json=guarded
        result=run_task(task,registry,out,mode='agent',provider_config=config,use_sdk=True)
    elif condition=='C_plus':result=run_coverage_baseline(task,registry,out,policy='coverage-v3')
    else:result=run_baseline(task,registry,out,condition)
    def remember(value,kind):
        path=Path(value['revision']['path']) if value.get('revision') else out
        phases.append({'kind':kind,'path':str(path),'questions':value['questions'],'state':value['state']})
    remember(result,'initial')
    for index in range(2):
        if not result['questions'] or not broker['answerable'] or result['state']=='FAILED':break
        if result.get('planning',{}).get('reason_code')=='guardrail_stop':break
        payload={'actor':'scripted frozen evaluation broker; not a human participant'}
        for question in result['questions']:
            if question['question_code']=='clarify_goal' and not result['task']['goal_confirmed']:payload['goal']=broker['goal']
            elif question['question_code']=='clarify_entity_key' and not result['task']['entity_key_confirmed']:payload['entity_key']=broker['entity_key']
        if len(payload)==1:break
        answers.append(payload)
        result=resume_run(out,payload);remember(result,'answers')
        if condition in ('C_plus','D'):
            result=continue_run(out,mode='agent' if condition=='D' else 'coverage-rules-v3',
                                provider_config=config if condition=='D' else None,use_sdk=condition=='D',
                                request_id=f'frozen-answer-{index+1}')
            remember(result,'continue')
        write_json(out.parent/'trajectory-progress.json',{'phases':phases,'answers':answers})
    final=Path(result['revision']['path']) if result.get('revision') else out
    verify_run(final,recompute_identity=True)
    summary={'state':result['state'],'condition':condition,'initial_run':str(out),'final_run':str(final),
             'phases':phases,'answers':answers,'answer_turns':len(answers),'privacy_requests':len(privacy),
             'model_execution':result['model_execution'],'wall_seconds':time.monotonic()-started,
             'note':'No truth supplied to this worker. D uses actual provider, broker answers are scripted.'}
    write_json(out.parent/'worker-summary.json',summary,exclusive=True)
    return summary


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('task','registry','broker','out'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--condition',choices=['A','B','C_plus','D'],required=True);p.add_argument('--config',type=Path)
    a=p.parse_args();value=trajectory(read_json(a.task),read_json(a.registry),read_json(a.broker),a.out,a.condition,a.config)
    print(json.dumps({'state':value['state'],'condition':a.condition,'answer_turns':value['answer_turns']}))
