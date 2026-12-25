"""Consent-bound DeepSeek transport; only bounded aggregate observations leave host.

Owner-selected usage-only sessions do not calculate money. Historical capped
sessions retain frozen CNY peak rates and full-context reservations. No retries.
"""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import re
import ssl
import time
import urllib.error
import urllib.request

from .common import PROJECT, canonical, digest, no_symlink, read_json, write_json, append_json, now
from .controller import PlannerReply, PlannerCallFailed
from .cny_budget import CnyModelLedger
from .usage_budget import UsageModelLedger
from .model_budget import amount, token_count

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-flash'
# 1 Mi tokens is a conservative interpretation of the published 1M context.
CONTEXT_TOKEN_BOUND = 1048576
PRICE = {'input_cny_per_million': '2', 'output_cny_per_million': '8',
         'basis': 'peak uncached input and peak output; ignores discounts',
         'source': 'https://api-docs.deepseek.com/zh-cn/quick_start/pricing/',
         'checked_date': '2026-10-27'}
SYSTEM = '''You are the bounded Planner for VisionLeak Investigator, an image split audit.
Choose ONE next action as JSON conforming to the supplied schema. Give a brief reason, not hidden reasoning.
The host already ran mandatory base audit and exact verification before consulting you.
You see only aggregate, redacted local observations. No image, raw document, private path, dataset name,
entity value, user free text or benchmark truth is available. Never infer these hidden facts.
An unconfirmed/unspecified experiment goal requires request_clarification (clarify_goal); do not invent it.
For content_audit, base covers identity/basic perceptual relations, transform checks rotations/reflections,
local checks crops, and all combines transform/local. Choose supplementary evidence if justified by coverage
and remaining budget, or finalize with an honest supported-scope reason. At most three Core audits total.
Completed profiles must not be rerun. all subsumes transform/local. Exact verification marked passed is
already done; verify_evidence does NOT validate perceptual candidates. Candidates never become facts by voting.
check_groups needs confirmed goal and entity column and registered metadata. Do not repeat executed actions.
read_context exposes only counts, never the text. Missing metadata may require clarification.
request_review is for ambiguous candidates and pauses for a human. Finalize is a stop request, not a claim
that there is no leakage. Only the deterministic host publishes validated facts. Tools cannot modify images.
Do not ask for credentials, paths, network tools, code execution, or broader permissions. Do not alter budgets.
If correction_requested is true, your previous reply did not satisfy the JSON action schema; return a valid action.
Example JSON shape: {"action_type":"finalize","reason":"Supported checks completed within budget.",
"evidence_refs":[],"parameters":{"reason_code":"supported_scope_exhausted"}}
'''


SYSTEM_V2 = SYSTEM + """
Coverage policy v2 for confirmed content_audit:
The host supplies audit_scope with checked scope and conservative resource admission.
Absence of candidates in base is NOT evidence that transformations/crops are absent:
those families remain unchecked. Exact duplicates never imply other families are covered.
If all is admissible, choose run_audit(all) to cover both missing families in one scan.
Otherwise choose an admissible transform/local profile that adds coverage, preferring transform
when both individually fit. Do not choose profiles whose admissible flag is false.
The allowance includes repeated scanning and exact verification; remaining audit count alone
is not enough. The host rechecks admission after request latency before dispatch.
When no missing family is admissible, stop honestly: budget_exhausted for resource limits,
insufficient_evidence for incomplete/unverified base; explain that unscanned families remain unknown.
Only use completed/supported_scope_exhausted after every family in audit_scope.missing is covered.
After full coverage finalize, preserving candidates as candidates and the human review backlog.
This coverage policy is an explicit heuristic, not evidence of intelligent or optimal planning.
For unspecified goals or other goals follow the earlier clarification/metadata rules.
"""


SYSTEM_V3 = SYSTEM + """
Goal-aware coverage policy v3:
evidence_refs may contain ONLY observation.evidence[*].evidence_id values.
Profile audit_id values identify reports, not evidence, and MUST NOT be used as evidence_refs.
Use evidence_refs=[] for finalize: stopping asserts no new fact and the host publishes
its validated claims separately. If correction_requested is true, return a valid action
with evidence_refs=[]; never repeat an invalid or invented reference.
FIRST inspect audit_scope.requirements. These goal/metadata prerequisites are independent
of content scan availability. For a confirmed entity goal with an unconfirmed entity
column, request_clarification(clarify_entity_key). For an unknown goal, clarify_goal.
For confirmed entity semantics with check_groups required, call check_groups using the
registered metadata_ref and confirmed entity_key aliases. The host validates these prerequisites.
Never conclude a task just because content scans are unavailable for a non-content goal.
When a prerequisite is actionable, take that action before any successful finalization.
If its budget is unavailable or registered metadata is missing, stop as budget_exhausted
or insufficient_evidence, preserving unresolved requirements; do not invent answers.
For confirmed content_audit, use audit_scope.profiles: prefer all, then transform/local
if admissible and adding coverage. An admissible bounded_attempt may hit a Core cap;
worst_case_fits=false does NOT prohibit the attempt. The host retains existing hard caps,
exact verification and finalization allowance. Completion is never guaranteed.
Only profiles in audit_scope.available_audits may be requested. admissible=false or
admission_mode=blocked is a HARD prohibition, including base_incomplete and pixel limits.
worst_case_fits=true NEVER overrides a blocked profile. If stop_required=true and no
goal prerequisite is actionable, finalize using recommended_stop_reason. An incomplete
or unverified base MUST stop content scanning; bounded_attempt does not waive that prerequisite.
After an incomplete supplementary scan stop honestly; never automatically retry it or
run another profile to evade its limits. After complete coverage finalize; unscanned
or incomplete scope stays unknown. Candidates remain candidates pending human review.
"""


def provider_prompt(config: dict) -> str:
    policy=config.get('planner_policy','aggregate-v1')
    if policy not in ('aggregate-v1','coverage-v2','coverage-v3'):raise ValueError('Unknown planner policy')
    return {'aggregate-v1':SYSTEM,'coverage-v2':SYSTEM_V2,'coverage-v3':SYSTEM_V3}[policy]


def load_credentials(path: Path) -> str:
    path = no_symlink(path)
    if not path.is_relative_to(PROJECT) or path.stat().st_mode & 0o077:
        raise ValueError('Credential file must be private and inside this project')
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#'): continue
        if '=' not in line: raise ValueError('Invalid credential file format')
        k, v = line.split('=', 1)
        if k in values: raise ValueError('Duplicate credential field')
        values[k] = v.strip().strip('\"\'')
    if values.get('DEEPSEEK_BASE_URL') != 'https://api.deepseek.com' or values.get('DEEPSEEK_MODEL') != MODEL:
        raise ValueError('Only the authorized official DeepSeek endpoint/model is supported')
    key = values.get('DEEPSEEK_API_KEY', '')
    if not key or not re.fullmatch(r'[A-Za-z0-9_-]{16,256}', key):
        raise ValueError('DeepSeek API key missing or malformed')
    return key


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise PlannerCallFailed('Provider redirect refused')


def post_json(body: dict, key: str) -> dict:
    data = canonical(body)
    if len(data) > 65536: raise ValueError('Provider request exceeds byte cap')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect(),
                                         urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    request = urllib.request.Request(ENDPOINT, data=data, method='POST',
              headers={'Content-Type':'application/json', 'Authorization':'Bearer '+key})
    try:
        with opener.open(request, timeout=45) as response:
            if response.status != 200: raise PlannerCallFailed('Unexpected provider status')
            raw = response.read(1048577)
        if len(raw) > 1048576: raise PlannerCallFailed('Provider response exceeds byte cap')
        return json.loads(raw)
    except urllib.error.HTTPError as exc:
        # Do not persist arbitrary response bodies or request headers.
        raise PlannerCallFailed(f'DeepSeek HTTP {exc.code}; no automatic retry') from None
    except (OSError, ValueError) as exc:
        raise PlannerCallFailed('DeepSeek transport/JSON failure: '+type(exc).__name__) from None


class DeepSeekProvider:
    def __init__(self, config_path: Path, env_path: Path, task: dict, registry: dict, *, continuation_origin: dict|None=None):
        self.config = read_json(config_path)
        c = self.config
        expected = {'schema_version','session_id','consent_ref','authorized_by','authorization',
                    'provider','model','endpoint','disclosure','session_limits','task_bindings','session_ledger'}
        if set(c)-{'billing_policy','planner_policy','continuation_allowed'} != expected or c['schema_version'] != 1 or not c['authorized_by'] or not c['authorization']:
            raise ValueError('Invalid explicit provider consent contract')
        if 'continuation_allowed' in c and type(c['continuation_allowed']) is not bool:raise ValueError('Invalid continuation authorization')
        if (c['provider'],c['model'],c['endpoint'],c['disclosure']) != ('deepseek',MODEL,ENDPOINT,'aggregates_only'):
            raise ValueError('Provider/model/endpoint/disclosure not authorized')
        if task['privacy'] != {'remote_model_allowed':True,'disclosure':'aggregates_only',
                              'consent_ref':c['consent_ref'],'approved_context_refs':[], 'remote_images_allowed':False}:
            raise ValueError('Explicit aggregate-only consent required; key alone is not consent')
        self.task_binding = {'task_digest':digest(task),'registry_digest':digest(registry)}
        self.authorization_origin=self.task_binding
        if self.task_binding not in c['task_bindings'] and not (c.get('continuation_allowed') is True and continuation_origin in c['task_bindings']):
            raise ValueError('Task and registry are outside provider authorization')
        if continuation_origin is not None:self.authorization_origin=continuation_origin
        self.unpriced=c.get('billing_policy')=='provider_balance_only'
        if c.get('billing_policy','cny_cap') not in ('cny_cap','provider_balance_only'):raise ValueError('Unknown billing policy')
        self.ledger_class=UsageModelLedger if self.unpriced else CnyModelLedger
        lim = c['session_limits']
        if set(lim) != {'max_llm_requests','max_llm_output_tokens','remote_budget_cny'}:
            raise ValueError('Invalid session limits')
        if not 1 <= token_count(lim['max_llm_requests']) <= (1000 if self.unpriced else 100) or not 1 <= token_count(lim['max_llm_output_tokens']) <= 2048:
            raise ValueError('Session limits exceed authorization')
        if not self.unpriced and not 0 < amount(lim['remote_budget_cny']) <= 10:
            raise ValueError('Session CNY limit exceeds authorization')
        if (not 1 <= task['limits']['max_llm_requests'] <= 16 or
            (not self.unpriced and not 0 < amount(task['limits'].get('remote_budget_cny',0)) <= amount(lim['remote_budget_cny'])) or
            not 1 <= task['limits']['max_llm_output_tokens'] <= lim['max_llm_output_tokens'] or
            task['limits']['remote_budget_usd'] != 0):
            raise ValueError('Task model limits exceed authorization or mix currencies')
        if self.unpriced and (task['limits'].get('model_billing_policy')!='provider_balance_only' or lim['remote_budget_cny']!=0 or task['limits'].get('remote_budget_cny',0)!=0):raise ValueError('Explicit usage-only task/session policy required')
        self.path = no_symlink(PROJECT/c['session_ledger'])
        if not self.path.is_relative_to(PROJECT/'runs') or self.path.name != 'session-ledger.json':
            raise ValueError('Session ledger must be inside project runs')
        self.key = load_credentials(env_path)
        self.binding = digest({'consent':c, 'prices':None if self.unpriced else PRICE})
        self.task = task
        self.planner_policy=c.get('planner_policy','aggregate-v1')
        self.system=provider_prompt(c)
        self.out = None
        self.cap = None if self.unpriced else str((amount(CONTEXT_TOKEN_BOUND)*amount(PRICE['input_cny_per_million']) +
                        amount(task['limits']['max_llm_output_tokens'])*amount(PRICE['output_cny_per_million']))/amount(1000000))

    def bind_output(self, out: Path) -> None:
        self.out = out
        write_json(out/'provider.json', {'provider':'deepseek','model':MODEL,'endpoint':ENDPOINT,
                   'disclosure':'aggregates_only','consent_digest':digest(self.config),
                   'session_binding':self.binding,'session_id':self.config['session_id'],
                   'session_ledger':str(self.path),'session_limits':self.config['session_limits'],
                   'task_binding':self.task_binding,'authorization_origin':self.authorization_origin,'prices':None if self.unpriced else PRICE,'cost_cap_cny':self.cap,
                   'billing_policy':'provider_balance_only' if self.unpriced else 'cny_cap',
                   'reservation_basis':'request/token count only; no monetary estimate' if self.unpriced else 'full 1Mi-token context plus output cap at peak prices',
                   'thinking':'disabled','planner_policy':self.planner_policy,'prompt_digest':digest(self.system),
                   'action_schema_digest':digest(read_json(PROJECT/'contracts/action.schema.json'))}, exclusive=True)

    def __call__(self, payload: dict) -> PlannerReply:
        if self.out is None: raise ValueError('Provider output must be bound before calling')
        if payload['max_output_tokens'] != self.task['limits']['max_llm_output_tokens']:
            raise ValueError('Output token reservation mismatch')
        # Host observation is a closed projection, checked again here before dispatch.
        allowed = {'state','model_execution','evidence','evidence_total','evidence_truncated','budget_spent',
                   'profiles','claim_counts','goal','goal_confirmed','limits','contexts','metadata_ref',
                   'entity_key','entity_key_confirmed','planner_budget','execution_label','verification',
                   'executed_actions'}
        if self.planner_policy in ('coverage-v2','coverage-v3'):allowed.add('audit_scope')
        if set(payload) != {'observation','correction_requested','max_output_tokens'} or set(payload['observation']) != allowed:
            raise ValueError('Unexpected outbound observation fields')
        body = {'model':MODEL,'messages':[{'role':'system','content':self.system+'\nAction JSON schema:\n'+
                     canonical(read_json(PROJECT/'contracts/action.schema.json')).decode()},
                    {'role':'user','content':canonical(payload).decode()}],
                'thinking':{'type':'disabled'},'max_tokens':payload['max_output_tokens'],
                'response_format':{'type':'json_object'},'stream':False,'temperature':0}
        if len(canonical(body)) > 65536: raise ValueError('Provider request exceeds byte cap')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with no_symlink(self.path.with_suffix('.lock')).open('a') as lock:
            # Serializes reservations + dispatch across all task processes in this session.
            fcntl.flock(lock, fcntl.LOCK_EX)
            book = self.ledger_class(self.path, binding=self.binding, limits=self.config['session_limits'])
            ref = book.reserve(cost_cap_cny=self.cap)
            book.data['entries'][-1]['task_digest']=self.task_binding['task_digest']
            write_json(book.path,book.data)
            tick = time.monotonic()
            append_json(self.out/'provider-requests.jsonl', {'session_request_id':ref, 'state':'reserved',
                        'time':now(),'request':body,'request_digest':digest(body),'cost_cap_cny':self.cap})
            try:
                response = post_json(body, self.key)
                usage = response.get('usage', {})
                it = token_count(usage['prompt_tokens']); ot = token_count(usage['completion_tokens'])
                total = token_count(usage['total_tokens'])
                if total != it+ot or it > CONTEXT_TOKEN_BOUND:
                    raise ValueError('Inconsistent or oversized model usage')
                cost = None if self.unpriced else str((amount(it)*amount(PRICE['input_cny_per_million'])+
                            amount(ot)*amount(PRICE['output_cny_per_million']))/amount(1000000))
                book.settle(ref, cost_cny=cost, input_tokens=it, output_tokens=ot)
                choice = response['choices'][0]; content = choice['message'].get('content')
                # Only selected, bounded response fields are saved; no reasoning content.
                safe_content = content.replace(self.key,'[REDACTED]') if isinstance(content,str) else None
                append_json(self.out/'provider-requests.jsonl', {'session_request_id':ref,'state':'returned',
                            'time':now(),'response_id':str(response.get('id',''))[:256],
                            'response_model':str(response.get('model',''))[:256],
                            'finish_reason':str(choice.get('finish_reason',''))[:64],
                            'usage':{'prompt_tokens':it,'completion_tokens':ot,'total_tokens':total},
                            'response_text':safe_content if safe_content and len(safe_content.encode()) <= 16384 else None,
                            'response_digest':digest(response),'cost_cny_upper_bound':cost,
                            'wall_seconds':time.monotonic()-tick})
                if book.data['halted'] or choice.get('finish_reason') != 'stop' or not safe_content:
                    raise PlannerCallFailed('Provider output incomplete or exceeded reservation')
                return PlannerReply(safe_content, input_tokens=it, output_tokens=ot, cost_cny=cost)
            except Exception as exc:
                entry = book.data['entries'][-1]
                if entry['status'] == 'pending':book.settle(ref, failure_code=type(exc).__name__)
                if self.unpriced:
                    book.data['halted']=True
                    book.data['stop_reason']='provider_request_failed; no automatic retry'
                    write_json(book.path,book.data)
                append_json(self.out/'provider-requests.jsonl', {'session_request_id':ref,'state':'failed',
                            'time':now(),'error_type':type(exc).__name__,'wall_seconds':time.monotonic()-tick})
                raise PlannerCallFailed('DeepSeek request failed; reservation retained; no automatic retry') from None
            finally:
                write_json(self.out/'session-budget-snapshot.json', book.data)
                fcntl.flock(lock, fcntl.LOCK_UN)


def recover_session(run: Path, task_digest: str) -> None:
    """Close only this task's interrupted shared reservation; never resend it."""
    receipt = read_json(run/'provider.json')
    path = no_symlink(Path(receipt['session_ledger']))
    if not path.is_relative_to(PROJECT/'runs') or path.name!='session-ledger.json':
        raise ValueError('Invalid recovery session ledger')
    if not path.exists():return
    with no_symlink(path.with_suffix('.lock')).open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        ledger_class=UsageModelLedger if receipt.get('billing_policy')=='provider_balance_only' else CnyModelLedger
        book=ledger_class(path,binding=receipt['session_binding'],limits=receipt['session_limits'])
        for entry in book.data['entries']:
            if entry['status']=='pending' and entry.get('task_digest')==task_digest:
                book.settle(entry['request_id'],failure_code='interrupted_no_automatic_replay')
        write_json(run/'session-budget-snapshot.json',book.data)
        fcntl.flock(lock,fcntl.LOCK_UN)
