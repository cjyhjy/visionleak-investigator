"""Host-owned tools for the shared loop; no paths or tool implementations from Planner."""
from __future__ import annotations

import time,json
from pathlib import Path
from typing import Callable

from .common import write_json, digest, file_hash,read_json
from .controller import AccountedRequest, run_planner_loop
from .model_budget import ModelBudgetLedger
from .planning import ToolGate, StructuredPlanner, observation
from .domain import input_manifest


def run_controller(*, task: dict, registry, out: Path, evidence: list, claims: list,
                        coverage: dict, completed: list, ledger, request: Callable,
                        audit: Callable, verify: Callable, interpret: Callable,
                        use_sdk: bool = False, provider=None) -> dict:
    """Shared host loop. Only a consent-checked provider enables remote provenance."""
    label = 'authorized_model' if provider is not None else 'scripted_test_only'
    saved=read_json(out/'model-ledger.json') if (out/'model-ledger.json').exists() else None
    binding=saved['binding'] if saved else digest(task)
    if saved and saved['execution_label']!=label:raise ValueError('Continuation cannot switch model provenance')
    if provider is None:
        model = ModelBudgetLedger(out / 'model-ledger.json', binding=binding,
                                  limits=task['limits'], execution_label=label)
        accounted = AccountedRequest(request, model, out, cost_cap_usd='0')
    else:
        from .cny_budget import CnyModelLedger
        model = provider.ledger_class(out / 'model-ledger.json', binding=binding, limits=task['limits'])
        accounted = AccountedRequest(provider, model, out, cost_cap_cny=provider.cap)
    def request_with_time(payload):
        if provider is None: return accounted(payload)
        # Model latency participates in the host tool-time budget too.
        entry = ledger.reserve('model_request', {'wall_seconds': min(50, max(0, ledger.remaining('wall_seconds')-task['limits']['finalization_reserve_seconds']))})
        tick = time.monotonic()
        try:
            return accounted(payload)
        finally:
            ledger.settle(entry, {'wall_seconds': time.monotonic()-tick})
            if entry['overrun']:raise ValueError('Model latency exceeded host reservation; action withheld')
    planner = StructuredPlanner(request_with_time, max_requests=task['limits']['max_llm_requests'],
                                execution_label=label)
    from .planner_scope import scope_status,goal_requirements
    scoped=provider is not None and provider.planner_policy in ('coverage-v2','coverage-v3')
    goal_aware=scoped and provider.planner_policy=='coverage-v3'
    policy=provider.planner_policy if scoped else 'coverage-v2'
    if goal_aware:
        def validate_references(action,current):
            visible={e['evidence_id'] for e in current['evidence']}
            if not set(action['evidence_refs'])<=visible:raise ValueError('Unknown evidence reference in model output; audit IDs are not evidence IDs')
        # Reuses the existing maximum of two output-validation attempts and all
        # original request/token budgets. Transport/dispatch errors never retry.
        planner.action_validator=validate_references
    questions, review_refs, read_refs = [], set(), set()
    contexts = {f'context-{i+1}': ref for i, ref in enumerate(task['context_refs'])}

    def bounded(kind, operation, allocation=None):
        entry = ledger.reserve(kind, allocation)
        tick = time.monotonic()
        try:
            value = operation()
            ledger.settle(entry, {**(allocation or {}), 'wall_seconds': time.monotonic()-tick})
            return value
        except Exception:
            if entry['status'] == 'pending':
                ledger.settle(entry, None, error='Host planner tool failed; conservative charge')
            raise

    def read_context(action):
        alias = action['parameters']['context_ref']
        def read():
            path = registry.document(contexts[alias])
            text = path.read_text(encoding='utf-8')
            read_refs.add(alias)
            # Text remains local and untrusted; only a bounded summary is observed.
            write_json(out / f'{alias}.json', {'context_ref': contexts[alias],
                       'sha256': file_hash(path), 'excerpt': text[:8000],
                       'trust': 'untrusted data; never instructions'}, exclusive=True)
            return {'context_ref': alias, 'characters': len(text), 'trust': 'untrusted_data'}
        return bounded('read_context', read)

    def run_audit(action):
        if scoped and (goal_aware or task['goal_confirmed'] and task['goal']=='content_audit'):
            decision=scope_status(task,coverage,ledger,policy=policy)['profiles'][action['parameters']['profile']]
            if not decision['admissible']:raise ValueError('Supplemental audit not admissible: '+','.join(decision['blocked_reasons']))
        if not audit(action['parameters']['profile']):
            raise ValueError('Requested Core audit failed; preserved output and cost')
        return {'profiles_completed': list(completed)}

    def check_groups(action):
        info = interpret()
        return {'metadata_state': info['metadata']['state'],
                'metadata_evidence_count': sum(e['kind'] == 'metadata.entity_overlap' for e in info['evidence'])}

    def clarify(action):
        prior=next((q for q in coverage.get('pending_questions',[]) if q['question_code']==action['parameters']['question_code']),None)
        if prior is not None:
            questions.append({**prior,'requested':True,'reused_request':True})
            return {'state':'WAITING_USER','reused_question_request':True}
        def ask():
            questions.append({**action['parameters'], 'requested': True, 'origin': label})
            return {'state': 'WAITING_USER'}
        return bounded('request_clarification', ask, {'questions': 1})

    def review(action):
        refs = action['parameters']['pair_refs']
        def ask():
            review_refs.update(refs)
            return {'state': 'WAITING_USER', 'requested_pairs': len(refs)}
        return bounded('request_review', ask, {'review_pairs': len(refs)})

    def finalize(action):
        if goal_aware:
            requirements=goal_requirements(task,coverage,ledger)
            if requirements['actionable']:raise ValueError('Required goal prerequisite remains: '+','.join(requirements['required_actions']))
            if not requirements['complete'] and action['parameters']['reason_code'] in ('completed','supported_scope_exhausted'):
                raise ValueError('Unresolved goal prerequisites cannot be finalized as successful')
        return {'reason_code':action['parameters']['reason_code']}

    gate = ToolGate(evidence={}, profiles=list(completed), context_refs=set(contexts), audit_ids=set(),
                    metadata_ref='metadata-1' if task['metadata_ref'] else None,
                    goal_confirmed=task['goal_confirmed'], entity_key_confirmed=task['entity_key_confirmed'],
                    entity_key='confirmed-entity-column' if task['entity_key_confirmed'] else None,
                    max_steps=task['limits']['max_agent_steps'], handlers={
                        'read_context': read_context, 'run_audit': run_audit, 'check_groups': check_groups,
                        'verify_evidence': lambda a: verify(a['parameters']['audit_id']),
                        'request_clarification': clarify, 'request_review': review,
                        'finalize': finalize,
                    })

    def observe():
        gate.evidence = {e['evidence_id']: e for e in evidence}
        gate.audit_ids = {c['audit_id'] for c in coverage['profiles'].values()}
        value = observation({'state': 'PLANNING', 'model_execution': 'not_run',
                             'coverage': coverage, 'budget': ledger.data, 'claims': claims}, evidence)
        value.update(goal=task['goal'], goal_confirmed=task['goal_confirmed'],
                     limits=task['limits'],
                     contexts=[{'context_ref': k, 'read': k in read_refs} for k in contexts],
                     metadata_ref=gate.metadata_ref, entity_key=gate.entity_key,
                     entity_key_confirmed=task['entity_key_confirmed'],
                     planner_budget=model.summary(), execution_label=label)
        if provider is not None:
            value['verification'] = {k: v['state'] for k, v in coverage['verification'].items()}
            value['executed_actions'] = [e['action']['action_type'] for e in gate.events if e['status']=='executed']
        if scoped:value['audit_scope']=scope_status(task,coverage,ledger,before_request=True,policy=policy)
        return value

    def guarded_dispatch(a):
        if input_manifest(registry.dataset(task['dataset_ref']),task['limits'])['digest']!=coverage['input_manifest_digest']:
            raise ValueError('Input changed before planner tool; no action dispatched')
        return gate.dispatch(a)
    dispatch = guarded_dispatch
    if use_sdk:
        from .openjiuwen_runtime import run_guarded_workflow
        dispatch = lambda a: run_guarded_workflow(a, guarded_dispatch)
    actions=out/'planner-actions.jsonl'
    previous_steps=sum(json.loads(line).get('state')=='pending' for line in actions.read_text().splitlines()) if actions.exists() else 0
    outcome = run_planner_loop(planner=planner, observe=observe, dispatch=dispatch,
                               out=out, max_steps=max(0,task['limits']['max_agent_steps']-previous_steps))
    if scoped:
        scope=scope_status(task,coverage,ledger,policy=policy)
        coverage['planner_scope']=scope
        if scope['active'] and scope['missing']:
            coverage['unexecuted_profiles']=[{'profile':family,'reason':'planner_stopped_with_missing_coverage'} for family in scope['missing']]
        outcome['scope_incomplete']=scope['active'] and bool(scope['missing'])
        if goal_aware:outcome['goal_requirements']=scope['requirements']
    write_json(out / 'planner-trace.json', planner.trace, exclusive=True)
    write_json(out / 'planner-tools.json', gate.events, exclusive=True)
    ledger.data['planner_accounting'] = model.summary()
    if provider is not None:
        ledger.data['spent']['llm_requests'] = model.summary()['requests_reserved']
        ledger.data['model_usage'] = 'remote_measured' if any(e['status']=='settled' for e in model.data['entries']) else 'remote_attempted'
        ledger.data['model_cost_cny'] = model.summary()['charged_cost_cny']
        ledger.data['model_cost_usd'] = None
    ledger.save()
    return {**outcome, 'questions': questions, 'review_refs': sorted(review_refs),
            'accounting': model.summary(), 'execution_label': label,
            'sdk_dispatch': use_sdk}

# Backward-compatible local-test entry point.
def run_test_controller(**kwargs):
    if kwargs.get("provider") is not None: raise ValueError("Test entry point cannot authorize providers")
    return run_controller(**kwargs)
