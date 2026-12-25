from __future__ import annotations
import json,time,copy,shutil
from pathlib import Path
from typing import Any
from .common import PROJECT,read_json,write_json,append_json,digest,file_hash,no_symlink,now
from .domain import TaskSpec,AgentAction,Registry,input_manifest
from .core import CoreAdapter,PROFILES,KINDS,execute,phase_allocation
from .budget import BudgetLedger,BudgetExceeded
from .reporting import ClaimValidator,LIMITATIONS,render_report
from .metadata import interpret,proposal
from .review_state import review_coverage,preserve_review_inputs
from .rules import MAX_AUDITS,load_policy,decide as decide_rules

class ActionGuard:
    def __init__(self,known_evidence: set[str],profiles: list[str]):self.known_evidence=known_evidence;self.profiles=profiles
    def check(self,value: dict) -> dict:
        a=AgentAction.parse(value).value
        if not set(a['evidence_refs'])<=self.known_evidence:raise ValueError('Unknown evidence reference')
        if a['action_type']=='run_audit':
            profile=a['parameters']['profile']
            if profile in self.profiles:raise ValueError('Repeated audit profile')
            if not self.profiles and profile!='base':raise ValueError('Base audit is mandatory')
        return a

def action(profile: str) -> dict:return {'action_type':'run_audit','reason':'Explicit frozen rules profile','evidence_refs':[],'parameters':{'profile':profile}}

def run_task(task: dict, registry_data: dict, out: Path, *,mode: str='rules',profiles: list[str]|None=None,core_path: Path|None=None,provider_config: Path|None=None,env_file: Path|None=None,use_sdk: bool=False) -> dict:
    if mode in ('coverage-rules','coverage-rules-v3'):
        if profiles is not None:raise ValueError('Coverage rules choose their own supplemental profiles')
        return run_coverage_baseline(task,registry_data,out,core_path=core_path,policy='coverage-v3' if mode=='coverage-rules-v3' else 'coverage-v2')
    provider=None
    if mode=='agent':
        if provider_config is None:raise ValueError('Agent mode requires explicit model authorization and a validated provider adapter')
        TaskSpec.parse(task)
        from .deepseek import DeepSeekProvider
        provider=DeepSeekProvider(provider_config,env_file or PROJECT/'.env.local',task,registry_data)
        if profiles is not None:raise ValueError('Agent chooses supplemental profiles; no explicit override')
        profiles=['base']
    return _execute_task(task,registry_data,out,mode=mode,profiles=profiles,core_path=core_path,provider=provider,use_sdk=use_sdk)

def run_scripted_task(task: dict,registry_data: dict,out: Path,*,request,use_sdk: bool=False) -> dict:
    """Local controller acceptance only; never a real model Agent experiment."""
    return _execute_task(task,registry_data,out,mode='scripted_test_only',profiles=['base'],planner_request=request,use_sdk=use_sdk)

def run_baseline(task: dict,registry_data: dict,out: Path,condition: str) -> dict:
    if condition not in ('A','B'):raise ValueError('Only fixed deterministic A/B baselines')
    return _execute_task(task,registry_data,out,profiles=['base' if condition=='A' else 'all'],baseline=condition)


def run_coverage_baseline(task: dict, registry_data: dict, out: Path, *, core_path: Path|None=None,policy: str='coverage-v2') -> dict:
    """C_plus: production deterministic coverage policy; no scripted/model callback."""
    if policy not in ('coverage-v2','coverage-v3'):raise ValueError('Unknown coverage rules policy')
    return _execute_task(task,registry_data,out,profiles=['base'],core_path=core_path,coverage_rules=policy)

def _execute_task(task: dict, registry_data: dict, out: Path, *,mode: str='rules',profiles: list[str]|None=None,core_path: Path|None=None,baseline: str|None=None,planner_request=None,use_sdk: bool=False,provider=None,coverage_rules: str|None=None,continuation: Path|None=None,on_started=None) -> dict:
    start=time.monotonic();TaskSpec.parse(task);registry=Registry(registry_data);registry.check_confirmations(task)
    live=mode=='agent' and provider is not None
    planned=live or (mode=='scripted_test_only' and planner_request is not None)
    if planned and not live and task['privacy']['remote_model_allowed']:raise ValueError('Scripted acceptance requires local-only task privacy')
    if mode!='rules' and not planned:raise ValueError('Agent mode requires explicit model authorization and a validated provider adapter; no rules fallback')
    automatic_rules=profiles is None and not planned and not baseline and continuation is None
    rules_policy=load_policy() if automatic_rules else None
    profiles=['base'] if automatic_rules else list(profiles or [])
    if (not profiles and continuation is None) or (profiles and not baseline and profiles[0]!='base') or len(set(profiles))!=len(profiles) or any(p not in PROFILES for p in profiles) or len(profiles)>min(MAX_AUDITS,task['limits']['max_core_audit_runs']):raise ValueError('Unique profiles must start with base and fit audit count budget')
    root=registry.dataset(task['dataset_ref']);out=no_symlink(out)
    if out.is_relative_to(root) or root.is_relative_to(out):raise ValueError('Output and dataset paths must be disjoint')
    for ref in [*task['context_refs'],*([task['metadata_ref']] if task['metadata_ref'] else [])]:
        doc=registry.document(ref)
        if doc.is_relative_to(out):raise ValueError('Output contains registered source')
    before=input_manifest(root,task['limits'])
    previous=None
    if continuation is not None:
        from .integrity import verify_run
        previous=verify_run(continuation)
        parent_manifest=read_json(continuation/'manifest.json')
        if parent_manifest['core_lock_digest']!=file_hash(PROJECT/'core.lock.json') or parent_manifest['runtime_lock_digest']!=file_hash(PROJECT/'core.runtime.lock.json'):raise ValueError('Core lock changed; start a new audit')
        if previous['task']!=task or read_json(continuation/'registry.private.json')!=registry_data:raise ValueError('Continuation inputs differ from validated revision')
        if previous['coverage'].get('source_unchanged') is not True:raise ValueError('Source changed; start a new audit')
    out.mkdir(parents=True,exist_ok=False)
    write_json(out/'task.json',task,exclusive=True);write_json(out/'registry.private.json',registry_data,exclusive=True)
    write_json(out/'input-manifest.json',before,exclusive=True)
    ledger=BudgetLedger(task['limits'],out/'ledger.json');issues=[];evidence=[];claims=[];completed=[]
    coverage={'input_manifest_digest':before['digest'],'input_preflight':{k:v for k,v in before.items() if k!='files'},'profiles':{},'metadata':{'state':'not_run'},'human_review':{'state':'not_run'},'verification':{}}
    if previous is not None:
        shutil.copytree(continuation/'tools',out/'tools')
        ledger=BudgetLedger(task['limits'],out/'ledger.json',copy.deepcopy(previous['budget']))
        for name in ('model-ledger.json','planner-requests.jsonl','planner-actions.jsonl'):
            if (continuation/name).exists():shutil.copy2(continuation/name,out/name)
        if not live:
            for name in ('provider.json','provider-requests.jsonl','session-budget-snapshot.json'):
                if (continuation/name).exists():shutil.copy2(continuation/name,out/name)
        evidence=[json.loads(line) for line in (continuation/'evidence.jsonl').read_text().splitlines()]
        evidence=[e for e in evidence if not e['kind'].startswith(('metadata.','user.goal'))]
        refs={e['evidence_id'] for e in evidence}
        claims=[copy.deepcopy(c) for c in previous['claims'] if c['claim_type'] not in ('goal_conflict','declared_entity_overlap') and set(c['evidence_refs'])<=refs]
        coverage=copy.deepcopy(previous['coverage']);coverage['metadata']={'state':'not_run'}
        for key in ('planner_scope','deterministic_coverage_decisions','unexecuted_profiles'):
            coverage.pop(key,None)
        completed=list(coverage['profiles'])
        coverage['pending_questions']=copy.deepcopy(previous['questions'])
        # Retain defects in immutable image checks; obsolete interpretation and
        # old planner stop reasons are superseded by the explicit new round.
        issues=[f'{p}: incomplete Core scope' for p,c in coverage['profiles'].items() if not c['complete']]
        profiles=[]
    env={};adapter=CoreAdapter(core_path)
    policy_record={'name':coverage_rules+'-deterministic' if coverage_rules else ('deepseek-'+provider.planner_policy) if live else 'scripted-planner-test' if planned else 'baseline-'+baseline if baseline else 'explicit-profiles-v1','profiles':list(profiles),'max_audits':MAX_AUDITS}
    if automatic_rules:
        policy_record={'name':rules_policy['policy_version'],'mandatory_profiles':['base'],'supplemental_selection':'after_base_and_registered_interpretation',
                       'config_digest':digest(rules_policy),'initial_task_digest':digest(task),'config_sha256':file_hash(PROJECT/'configs/policy.json'),'max_audits':MAX_AUDITS}
        write_json(out/'rules-policy.json',rules_policy,exclusive=True)
    manifest={'schema_version':1,'created_at':now(),'task_digest':digest(task),'registry_digest':digest(registry_data),'dataset_manifest_digest':before['digest'],'core_lock_digest':file_hash(PROJECT/'core.lock.json'),'runtime_lock_digest':file_hash(PROJECT/'core.runtime.lock.json'),'policy':policy_record,'mode':mode,'model_execution':'not_run','code_digest':code_digest()}
    if previous is not None:
        manifest.update(parent_manifest_digest=digest(parent_manifest),parent_report_digest=digest(previous),
                        evidence_reused_from=str(continuation),revision_kind='continue',
                        image_evidence_origin=parent_manifest.get('image_evidence_origin',{'manifest_digest':digest(parent_manifest),'investigator_code_digest':parent_manifest['code_digest'],'core_lock_digest':parent_manifest['core_lock_digest'],'runtime_lock_digest':parent_manifest['runtime_lock_digest']}))
    if live:
        provider.bind_output(out)
        manifest['provider_sha256']=file_hash(out/'provider.json')
        manifest['model_execution']='authorized_not_yet_called'
    write_json(out/'manifest.json',manifest,exclusive=True)
    ledger.save()
    if on_started is not None:on_started(manifest)
    def event(state,**data):
        record={'state':state,'time':now(),**data};append_json(out/'events.jsonl',record);write_json(out/'checkpoint.json',{**record,'manifest_digest':digest(manifest)})
    event('VALIDATING_INPUT')
    entry=ledger.reserve('preflight')
    try:
        env=adapter.doctor()
        if previous is not None:
            verify_run(continuation,recompute_identity=True,identity_timeout=max(.001,entry['reservation']['wall_seconds']-(time.monotonic()-start)))
        ledger.settle(entry,{'wall_seconds':time.monotonic()-start})
    except Exception as e:
        ledger.settle(entry,None,error=str(e));issues.append('Preflight failed: '+str(e))
    write_json(out/'environment.json',env,exclusive=True)
    stable=True;inspections={}
    if previous is not None:
        for cov in coverage['profiles'].values():
            inspections[cov['audit_id']]=adapter.inspect_report(out/cov['report_ref'],root)
    def verify_report(raw_path,raw,inspected):
        nonlocal stable
        pending=None
        verified={};verify_status='not_run';verification=None
        try:
            ids=set(inspected['verification_ids']);images={i['id']:i for i in raw['images']}
            pixels=sum(images[i]['width']*images[i]['height'] for i in ids)
            bypath={f['path']:f for f in before['files']}
            for i in ids:
                img=images[i];f=bypath[img['path']]
                if img['width']*img['height']>task['limits']['max_decode_pixels_per_image'] or f['bytes']>task['limits']['max_file_bytes']:raise BudgetExceeded('Verification image limit')
                if f['sha256']!=img['byteDigest']:raise ValueError('Core image differs from input manifest')
            pending=ledger.reserve('verify',{'decoded_pixels':pixels},final=True);vcall=pending['call_id'];event('VERIFYING',pending_action=vcall,audit_id=raw['auditId']);tick=time.monotonic()
            vr=execute(['node',str(adapter.cli),'verify','--report',str(raw_path),'--root',str(root)],PROJECT,out/'tools'/vcall,pending['reservation']['wall_seconds'])
            if vr['exit_code'] not in (0,4):raise ValueError('Core verification did not return a valid result')
            verification=read_json(out/'tools'/vcall/'stdout.log')
            if verification['auditId']!=raw['auditId']:raise ValueError('Verification audit ID mismatch')
            verified={(p['left'],p['right']):p['status'] for p in verification['pairs']}
            ledger.settle(pending,{'decoded_pixels':pixels,'wall_seconds':time.monotonic()-tick});pending=None
            verify_status='passed' if vr['exit_code']==0 else 'failed'
            if vr['exit_code']==4:issues.append('Invalid or missing exact evidence')
        except (ValueError,OSError) as e:
            if pending is not None and pending['status']=='pending':ledger.settle(pending,None,error=str(e));pending=None
            issues.append('Verification incomplete: '+str(e))
        if input_manifest(root,task['limits'])['digest']!=before['digest']:stable=False;issues.append('Input changed during verification')
        coverage['verification'][raw['auditId']]={'state':verify_status,'result':verification,'candidates_recomputed':False}
        return verified

    def audit_profile(profile):
        nonlocal stable
        pending=None
        try:
            if ledger.data['spent']['audit_runs']>=MAX_AUDITS:raise BudgetExceeded('Frozen host limit of three Core audit attempts')
            if baseline:AgentAction.parse(action(profile))  # Independent fixed baseline driver, never an Agent action route.
            else:ActionGuard({e['evidence_id'] for e in evidence},completed).check(action(profile))
            if input_manifest(root,task['limits'])['digest']!=before['digest']:raise ValueError('Input changed before audit')
            remaining=int(ledger.remaining('decoded_pixels'))
            # Hold source decoding allowance for exact verification and finalization.
            hold=min(before['estimated_source_pixels'],remaining//2)
            allocation={**phase_allocation(profile,int(ledger.remaining('comparisons')),int(ledger.remaining('index_operations'))), 'decoded_pixels':min(100000000,remaining-hold)}
            if allocation['comparisons']<=0 or allocation['decoded_pixels']<=0:raise BudgetExceeded('No audit comparison/pixel allocation remains')
            if profile=='orb':
                if not task.get('core_options',{}).get('enable_orb'):raise ValueError('ORB requires explicit task opt-in')
                allocation.update({key:int(ledger.remaining(key)) for key in ('orb_comparisons','orb_pair_checks','orb_pixels')})
                if min(allocation[key] for key in ('orb_comparisons','orb_pair_checks','orb_pixels'))<=0:raise BudgetExceeded('No independent ORB budget remains')
            pending=ledger.reserve('audit',allocation);call=pending['call_id'];tool=out/'tools'/call
            event('BASE_AUDIT' if profile=='base' else 'EXECUTING',pending_action=call,profile=profile)
            tick=time.monotonic();argv=adapter.audit_argv(root,tool/'output',profile,task['limits'],allocation)
            cache_enabled=task.get('core_options',{}).get('use_cache',False)
            # Fingerprint cache use is safe under logical charging. Core's warm
            # ORB match cache may exceed an executed-work cap in logical counts;
            # do not enable that cache until its charging contract is separately verified.
            if cache_enabled and profile!='orb':argv.extend(['--cache',str(PROJECT/'.cache/core-090')])
            if profile=='orb':
                at=argv.index('--max-orb-milliseconds')+1
                argv[at]=str(max(1,min(60000,int(pending['reservation']['wall_seconds']*1000)-1000)))
            result=execute(argv,PROJECT,tool,pending['reservation']['wall_seconds'],**({'orb_python':PROJECT/'.venv-orb/bin/python'} if profile=='orb' else {}))
            if result['exit_code'] not in (0,2,3):raise ValueError('Core audit failure: '+str(result))
            raw_path=tool/'output/report.json';raw=read_json(raw_path)
            inspected=adapter.inspect_report(raw_path,root,max(0.001,pending['reservation']['wall_seconds']-(time.monotonic()-tick)))
            inspections[raw['auditId']]=inspected
            stats=raw['stats'];pixel_unknown=bool(raw.get('errors'))
            actual={'comparisons':stats.get('comparisons',0),'index_operations':stats.get('indexOperations',0),'decoded_pixels':allocation['decoded_pixels'] if pixel_unknown else raw['scope']['totalDecodedPixels'],'wall_seconds':time.monotonic()-tick}
            if profile=='orb':
                phase=raw.get('phases',{}).get('orb',{})
                actual.update(orb_comparisons=phase.get('descriptorComparisons',0),orb_pair_checks=phase.get('pairChecks',0),orb_pixels=phase.get('featurePixels',0))
                if not pixel_unknown:
                    actual['decoded_pixels']+=sum(i['width']*i['height'] for i in raw['images'][:phase.get('featureImages',0)])
            if any(actual[k]>allocation[k] for k in allocation):raise ValueError('Core resource usage exceeds allocation')
            ledger.settle(pending,actual,error='Unknown failed-decode cost; full pixel reservation charged' if pixel_unknown else None);pending=None
            completed.append(profile)
            cov={'audit_id':raw['auditId'],'report_ref':str(raw_path.relative_to(out)),'report_sha256':file_hash(raw_path),'complete':raw['complete'],'discovered_at_least':raw['scope']['discoveredAtLeast'],'fingerprinted_images':len(raw['images']),'processed_images':stats['processedImages'],'unprocessed_fingerprints':[i['path'] for i in raw['images'][stats['processedImages']:]],'errors':raw['errors'],'reason':stats.get('reason'),'core_coverage':raw['coverage'],'scope':raw['scope'],'cost':actual,'pixel_cost_measurement':'conservative-reservation' if pixel_unknown else 'core-successful-decode-count'}
            coverage['profiles'][profile]=cov
            cov.update(core_version=adapter.lock['version'],core_artifact=adapter.lock['compiled_artifact_sha256'],
                       phases=raw.get('phases',{}),cache=raw.get('timing',{}).get('cache',{}),
                       cache_requested=cache_enabled,orb_cache_enabled=False,
                       cache_policy='Fingerprint cache only; comparison/pixel charges unchanged. ORB cache withheld pending logical-work contract.')
            if not raw['complete']:issues.append(f'{profile}: incomplete Core scope')
            current=input_manifest(root,task['limits'])
            if current['digest']!=before['digest']:stable=False;raise ValueError('Input changed during audit; evidence unusable')
            verified=verify_report(raw_path,raw,inspected)
            image_map={i['id']:i for i in raw['images']}
            for index,pair in enumerate(raw['pairs']):
                imgs=[image_map[pair[k]] for k in ['left','right']]
                kind=KINDS[pair['evidence']];key=digest(sorted(i['path'] for i in imgs))
                ev={'evidence_id':f'{call}:pair:{index}','kind':kind,'produced_by':call,'core_audit_id':raw['auditId'],'dataset_manifest_digest':before['digest'],'files':[i['path'] for i in imgs],'pair_key':key,'source_positions':[f'{cov["report_ref"]}#/pairs/{index}'],'tool_version':adapter.lock['commit'],'params_digest':digest(raw['options']),'created_at':now(),'verification_state':{'report_identity':'valid','exact_recomputed':verified.get((pair['left'],pair['right']),'not_applicable' if 'candidate' in kind else 'not_run'),'human_review':'not_run'},'images':imgs,'pair':pair}
                evidence.append(ev)
                if stable:
                    claim_kind={'core.byte_identical':'byte_identity','core.pixel_identical':'pixel_identity'}.get(kind,'perceptual_relation')
                    claims.append(ClaimValidator().build(claim_kind,[ev],profile))
            event('PLANNING',profile=profile)
        except (ValueError,OSError) as e:
            if pending is not None and pending['status']=='pending':ledger.settle(pending,None,error=str(e))
            issues.append(str(e));event('PLANNING',error=str(e));return False
        return True

    interpretation=None
    def interpret_once():
        nonlocal interpretation
        if interpretation is None:
            interpretation=interpret(task,registry,before,ledger,request_questions=not planned,routing_policy=rules_policy)
            evidence.extend(interpretation['evidence']);claims.extend(interpretation['claims'])
            issues.extend(interpretation['issues']);coverage['metadata']=interpretation['metadata']
            write_json(out/'context.json',interpretation['context'],exclusive=True)
        return interpretation

    def verify_requested(audit_id):
        if coverage['verification'].get(audit_id,{}).get('state')=='passed':
            raise ValueError('Already verified audit; repeated verification rejected')
        profile,cov=next((p,c) for p,c in coverage['profiles'].items() if c['audit_id']==audit_id)
        raw_path=out/cov['report_ref'];raw=read_json(raw_path)
        if file_hash(raw_path)!=cov['report_sha256']:raise ValueError('Core report changed')
        inspected=inspections[audit_id]
        verified=verify_report(raw_path,raw,inspected)
        for ev in evidence:
            if ev.get('core_audit_id')==audit_id:
                pair=ev['pair'];ev['verification_state']['exact_recomputed']=verified.get((pair['left'],pair['right']),'not_applicable' if 'candidate' in ev['kind'] else 'not_run')
        for i,c in enumerate(claims):
            if c['coverage_ref']==profile:
                records=[e for e in evidence if e['evidence_id'] in c['evidence_refs']]
                claims[i]=ClaimValidator().build(c['claim_type'],records,profile)
        return {'verification_state':coverage['verification'][audit_id]['state'],'candidates_recomputed':False}

    planning=None;rules_decision=None
    for profile in profiles if env else []:
        if not audit_profile(profile):break
    if coverage_rules and env and stable:
        from .planner_scope import scope_status
        decisions=[]
        for step in range(task['limits']['max_agent_steps']):
            # Same conservative headroom as D's pre-request observation; no fake model charge.
            scope=scope_status(task,coverage,ledger,before_request=True,policy=coverage_rules)
            selected=next((p for p in ('all','transform','local') if scope['profiles'][p]['admissible']),None)
            decisions.append({'step':step+1,'scope':scope,'selected_profile':selected})
            if selected is None:break
            profiles.append(selected)
            if not audit_profile(selected):break
        scope=scope_status(task,coverage,ledger,policy=coverage_rules)
        coverage['planner_scope']=scope
        coverage['deterministic_coverage_decisions']=decisions
        if scope['active'] and scope['missing']:
            coverage['unexecuted_profiles']=[{'profile':p,'reason':'conservative_coverage_admission'} for p in scope['missing']]
            issues.append('Coverage policy stopped with unchecked content families; see planner_scope')
    if automatic_rules and env and stable:
        try:info=interpret_once()
        except BudgetExceeded as error:
            issues.append(str(error));info={'metadata':coverage['metadata'],'questions':[]}
        rules_decision=decide_rules(task,before,info,coverage,ledger,rules_policy)
        selected=rules_decision['selected_profile']
        event('PLANNING',rules_decision=rules_decision['decision'],reason_code=rules_decision['reason_code'],selected_profile=selected)
        if rules_decision['decision']=='run':
            profiles.append(selected)
            accepted=audit_profile(selected)
            rules_decision['outcome']='accepted' if accepted and stable else 'failed'
            rules_decision['supplement_complete']=coverage['profiles'].get(selected,{}).get('complete')
        elif selected:
            coverage['unexecuted_profiles']=[{'profile':selected,'reason':rules_decision['reason_code']}]
            issues.append('Rules supplemental check deferred: '+rules_decision['reason_code'])
        write_json(out/'rules-decision.json',rules_decision,exclusive=True)
    if planned and env and stable and completed:
        from .planner_host import run_controller
        planning=run_controller(task=task,registry=registry,out=out,evidence=evidence,claims=claims,
                                     coverage=coverage,completed=completed,ledger=ledger,request=planner_request,
                                     audit=audit_profile,verify=verify_requested,interpret=interpret_once,use_sdk=use_sdk,provider=provider)
        if planning.get('scope_incomplete'):issues.append('Planner stopped with unchecked content families; see planner_scope')
        if planning['reason_code'] not in ('completed','supported_scope_exhausted','waiting_user'):
            issues.append('Planner stopped: '+planning['reason_code'])
    try:
        if input_manifest(root,task['limits'])['digest']!=before['digest']:
            stable=False;issues.append('Input changed before finalization; evidence unusable')
    except (ValueError,OSError) as exc:
        stable=False;issues.append('Input unavailable before finalization: '+str(exc))
    questions=[];question_backlog=[]
    if env and stable:
        try:
            info=interpret_once()
            if planned:
                questions=planning['questions'] if planning else []
                requested={q['question_code'] for q in questions}
                question_backlog=[{**q,'requested':False} for q in info['questions'] if q['question_code'] not in requested]
                if question_backlog:issues.append('Required clarification remains unrequested')
            else:questions=info['questions']
        except BudgetExceeded as e:issues.append(str(e))
    if not stable:claims=[]
    review_refs=planning['review_refs'] if planning else []
    reviews=[{'pair_ref':e['evidence_id'],'pair_key':e['pair_key'],'audit_id':e['core_audit_id'],'status':'pending','requested':e['evidence_id'] in review_refs} for e in evidence if 'candidate' in e['kind']]
    if previous is not None:
        old_reviews={r['pair_ref']:r for r in previous['reviews']}
        for row in reviews:
            if row['pair_ref'] in old_reviews:
                inherited=copy.deepcopy(old_reviews[row['pair_ref']]);inherited['requested']=inherited.get('requested',False) or row['requested'];row.update(inherited)
    coverage['human_review']=review_coverage(reviews)
    scope_done=bool(completed) and set(profiles)<=set(completed) if continuation is not None else bool(completed) if planned else len(completed)==len(profiles)
    state='COMPLETED' if env and not issues and scope_done and stable else 'PARTIAL'
    if not env:state='FAILED'
    if (questions or any(r.get('requested') and r['status'] in ('pending','unsure') for r in reviews)) and stable and state!='FAILED':state='WAITING_USER'
    event('FINALIZING')
    entry=None;tick=time.monotonic()
    try:entry=ledger.reserve('finalize',final=True)
    except BudgetExceeded as e:
        write_json(out/'publication-failure.json',{'state':'FAILED','reason':str(e),'raw_outputs_preserved':True})
        event('FAILED',reason='No finalization allowance remains')
        raise
    for e in evidence:append_json(out/'evidence.jsonl',e)
    if not evidence:(out/'evidence.jsonl').touch(exist_ok=False)
    coverage['source_unchanged']=stable
    registry_evidence={e['evidence_id']:e for e in evidence}
    for claim in claims:ClaimValidator().validate_claim(claim,registry_evidence,{**coverage['profiles'],'metadata':coverage['metadata'],'human_review':coverage['human_review']})
    validation={'passed':stable,'claim_count':len(claims),'evidence_sha256':file_hash(out/'evidence.jsonl'),'source_unchanged':stable,'core_reports':{p:c['report_sha256'] for p,c in coverage['profiles'].items()},'meaning':'structural/identity/entailment validation; not evidence of model training or universal absence'}
    validation.update(human_review_coverage_digest=digest(coverage['human_review']),review_inputs=preserve_review_inputs(evidence,out) if previous is not None else {})
    if rules_decision is not None:
        validation.update(rules_decision_sha256=file_hash(out/'rules-decision.json'),rules_policy_sha256=file_hash(out/'rules-policy.json'))
    write_json(out/'coverage.json',coverage,exclusive=True);write_json(out/'claims.json',claims,exclusive=True)
    write_json(out/'questions.json',questions,exclusive=True);write_json(out/'reviews.json',reviews,exclusive=True)
    write_json(out/'proposal.json',proposal(task,evidence if stable else [],before),exclusive=True)
    if (out/'model-ledger.json').exists():validation['model_ledger_sha256']=file_hash(out/'model-ledger.json')
    if live:
        validation['provider_files']={name:file_hash(out/name) for name in ('provider.json','provider-requests.jsonl','planner-requests.jsonl','planner-actions.jsonl','planner-trace.json','planner-tools.json','session-budget-snapshot.json') if (out/name).exists()}
    write_json(out/'validation.json',validation,exclusive=True)
    report={'state':state,'mode':mode,'model_execution':'not_run','task':task,'claims':claims,'coverage':coverage,'budget':ledger.data,'questions':questions,'reviews':reviews,'issues':issues,'limitations':LIMITATIONS,'unique_candidate_pairs':len({e['pair_key'] for e in evidence if 'candidate' in e['kind']})}
    if previous is not None:
        report['revision']={'kind':'continue','path':str(out),'reused_from':str(continuation),
                            'image_evidence_reused':True,'core_reexecuted':ledger.data['spent']['audit_runs']>previous['budget']['spent']['audit_runs'],
                            'processor_code_digest':manifest['code_digest'],'image_evidence_code_digest':manifest['image_evidence_origin']['investigator_code_digest']}
        if not planned and (out/'model-ledger.json').exists():
            report['planning']={**previous.get('planning',{}),'continuation':'local_rules_only_no_new_model_requests'}
            report['model_execution']='historical_'+previous.get('model_execution','not_run')
    if live:
        report['model_execution']=ledger.data['model_usage']
        report['provider']=read_json(out/'provider.json')
    if rules_decision is not None:report['rules']=rules_decision
    if planned:
        report['planning']=planning;report['question_backlog']=question_backlog
        report['limitations']=([*LIMITATIONS[:-1],'真实模型仅依据脱敏结构化摘要选择动作；不代表独立自然数据或收益评测。'] if live else [*LIMITATIONS,'SCRIPTED_TEST_ONLY：动作由本地测试脚本产生，非真实模型决策。'])
    from .publication import publish_report
    publish_report(out,report,evidence,ledger,entry,tick,render_report)
    event(report['state'],report_digest=digest(report));return report

def code_digest() -> str:
    return digest({str(p.relative_to(PROJECT)):file_hash(p) for base in ['src','scripts','contracts'] for p in sorted((PROJECT/base).rglob('*')) if p.is_file() and '__pycache__' not in str(p)})
