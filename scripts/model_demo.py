"""Opt-in synthetic parts demo. Default checks prerequisites without sending data."""
import argparse
from pathlib import Path
import socket
import sys
from visionleak_investigator.common import PROJECT, digest, file_hash, read_json, write_json
from visionleak_investigator.domain import TaskSpec
from visionleak_investigator.deepseek import MODEL, ENDPOINT
from visionleak_investigator.integrity import verify_run
from visionleak_investigator.workflow import run_task
from visionleak_investigator.interaction import resume_run, continue_run


def prepare() -> tuple[dict, dict, dict]:
    task = read_json(PROJECT / 'examples/task.example.json')
    task.update(task_id='parts-model-demo', context_refs=[], entity_key=None,
                request_text='合成工件演示。请在目标不明确时先询问，确认后再判断。')
    task['limits'].update(max_agent_steps=16, max_tool_calls=40, max_llm_requests=12,
                          max_llm_output_tokens=2048, remote_budget_cny=0,
                          model_billing_policy='provider_balance_only')
    task['privacy'].update(remote_model_allowed=True, disclosure='aggregates_only',
                           consent_ref='parts-demo-explicit-consent')
    TaskSpec.parse(task)
    csv = PROJECT / 'examples/parts.csv'
    registry = {'datasets': {task['dataset_ref']: str(PROJECT / 'examples/parts')},
                'documents': {task['metadata_ref']: {'path': str(csv), 'sha256': file_hash(csv)}},
                'confirmations': {}}
    config = dict(schema_version=1, session_id='parts-real-v1',
                  consent_ref=task['privacy']['consent_ref'], authorized_by='local operator',
                  authorization='Explicit CLI opt-in to at most 12 paid aggregate-only requests on bundled fixtures.',
                  planner_policy='coverage-v3', billing_policy='provider_balance_only',
                  provider='deepseek', model=MODEL, endpoint=ENDPOINT, disclosure='aggregates_only',
                  continuation_allowed=True, session_ledger='runs/parts-model/session-ledger.json',
                  session_limits=dict(max_llm_requests=12, max_llm_output_tokens=2048, remote_budget_cny=0),
                  task_bindings=[dict(task_digest=digest(task), registry_digest=digest(registry))])
    return task, registry, config


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--allow-paid-12', action='store_true', help='Use the local project key for this single session')
    args = parser.parse_args()
    task, registry, config = prepare()
    if not args.allow_paid_12:
        print('Offline preflight only. Synthetic input validated. No key read. No requests.')
        return
    folder = PROJECT / 'runs/parts-model'
    if folder.exists():
        raise ValueError('Session already exists. No automatic retry or budget reset.')
    socket.getaddrinfo('api.deepseek.com', 443, type=socket.SOCK_STREAM)
    config_path = folder / 'consent.json'
    if not (PROJECT / '.env.local').is_file():
        raise ValueError('Missing private project .env.local')
    folder.mkdir(parents=True, exist_ok=False)
    write_json(config_path, config, exclusive=True)
    out = folder / 'case'
    result = run_task(task, registry, out, mode='agent', provider_config=config_path, use_sdk=True)
    for turn in range(2):
        if result['state'] != 'WAITING_USER':
            break
        answer = {'actor': 'local operator'}
        for item in result['questions']:
            code = item['question_code']
            if code == 'clarify_goal':
                key = input('评测目标：1 新工件，2 同工件新视角，其他键停止 > ').strip()
                if key not in ('1','2'):
                    return
                answer['goal'] = 'new_entity_generalization' if key == '1' else 'same_entity_new_view'
            elif code == 'clarify_entity_key':
                if input('确认样例中的 entity_id 是工件编号？输入 yes 确认 > ').strip() != 'yes':
                    return
                answer['entity_key'] = 'entity_id'
        if len(answer) == 1:
            break
        resume_run(out, answer)
        result = continue_run(out, mode='agent', provider_config=config_path, use_sdk=True,
                              request_id=f'parts-answer-{turn+1}')
    final = Path(result.get('revision', {}).get('path', out))
    verify_run(final, recompute_identity=True)
    print(result['state'], final/'report.html')
    if result['state'] != 'COMPLETED':
        sys.exit('模型演示未完成，请检查报告中的覆盖范围与错误。')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, EOFError) as exc:
        sys.exit('模型演示未完成：' + str(exc))
