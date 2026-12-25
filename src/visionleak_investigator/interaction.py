from __future__ import annotations
import json,copy,shutil,time,fcntl
from pathlib import Path
from datetime import datetime
from .common import PROJECT,read_json,write_json,append_json,digest,file_hash,now,no_symlink
from .domain import Registry,TaskSpec
from .budget import BudgetLedger
from .reporting import ClaimValidator,render_report
from .metadata import interpret,proposal
from .integrity import verify_run
from .workflow import code_digest
from .review_state import review_coverage,preserve_review_inputs


def revise(run: Path, payload: dict,kind: str) -> dict:
    run=no_symlink(run);anchor=run;tick=time.monotonic();old=verify_run(run)
    target=anchor/'revisions'/digest([kind,payload])
    if target.exists():return verify_run(target)
    if (anchor/'latest-revision.json').exists():
        latest=no_symlink(Path(read_json(anchor/'latest-revision.json')['path']))
        if not latest.is_relative_to(anchor/'revisions'):raise ValueError('Revision pointer escaped run')
        old=verify_run(latest);run=latest
    if old['coverage'].get('source_unchanged') is not True:raise ValueError('Source changed in parent audit; start a new run')
    parent_manifest=read_json(run/'manifest.json')
    if parent_manifest['core_lock_digest']!=file_hash(PROJECT/'core.lock.json') or parent_manifest['runtime_lock_digest']!=file_hash(PROJECT/'core.runtime.lock.json'):raise ValueError('Core lock changed; cannot reuse evidence')
    task=copy.deepcopy(old['task']);registry=read_json(run/'registry.private.json')
    existing=[json.loads(s) for s in (run/'evidence.jsonl').read_text().splitlines()]
    accepted_audits={c['audit_id'] for c in old['coverage']['profiles'].values()}
    existing=[e for e in existing if not e.get('core_audit_id') or e['core_audit_id'] in accepted_audits]
    human=None
    if kind=='answers':
        if set(payload)-{'actor','goal','entity_key'} or not payload.get('actor') or not (set(payload)&{'goal','entity_key'}):raise ValueError('Answers must contain an actor and goal/entity_key only')
        for field in ['goal','entity_key']:
            if field not in payload:continue
            value=payload[field]
            if not isinstance(value,str) or not value:raise ValueError('Empty answer')
            ref='user.answer:'+digest([field,payload])
            task[field]=value;task[field+'_confirmed']=True;task[field+'_evidence_refs']=[ref]
            registry['confirmations'][ref]={'kind':'user.'+field+'_confirmation',field:value,'actor':payload['actor'],'confirmed_at':now()}
        TaskSpec.parse(task);Registry(registry).check_confirmations(task)
    elif kind=='review':
        keys={'reviewer','created_at','dataset_manifest_digest','audit_id','pair_ref','decision','reason'}
        if set(payload)!=keys or not all(isinstance(payload[k],str) and 0<len(payload[k])<=2000 for k in keys):raise ValueError('Review schema mismatch')
        if payload['decision'] not in ('confirmed','rejected','unsure'):raise ValueError('Invalid review decision')
        stamp=datetime.fromisoformat(payload['created_at'])
        if stamp.tzinfo is None:raise ValueError('Review timestamp needs timezone')
        matches=[e for e in existing if e['evidence_id']==payload['pair_ref'] and 'candidate' in e['kind']]
        if len(matches)!=1:raise ValueError('Unknown candidate review reference')
        source=matches[0]
        if payload['dataset_manifest_digest']!=parent_manifest['dataset_manifest_digest'] or payload['audit_id']!=source['core_audit_id']:raise ValueError('Review belongs to a different input or audit')
        human={'evidence_id':'review:'+digest(payload),'kind':'human.same_source_confirmation' if payload['decision']=='confirmed' else 'human.candidate_review','produced_by':'user.review_import','core_audit_id':source['core_audit_id'],'dataset_manifest_digest':parent_manifest['dataset_manifest_digest'],'files':source['files'],'pair_key':source['pair_key'],'source_positions':['review.input.json'],'tool_version':'vli-0.2.0','params_digest':digest(payload),'created_at':now(),'verification_state':{'human_review':payload['decision']},'facts':payload}
    else:raise ValueError('Unknown revision kind')
    ledger=BudgetLedger(task['limits'],target/'ledger.json',copy.deepcopy(old['budget']))
    # A pending explicitly requested review was already charged by the host.
    review_charge=0 if kind=='review' and any(r['pair_ref']==payload['pair_ref'] and r.get('requested') and r['status']=='pending' for r in old['reviews']) else 1
    allocation={'review_pairs':review_charge} if kind=='review' else {}
    ledger.check_reservation('resume_identity_check',allocation,final=False)
    origin=parent_manifest.get('image_evidence_origin',{'manifest_digest':digest(parent_manifest),'investigator_code_digest':parent_manifest['code_digest'],'core_lock_digest':parent_manifest['core_lock_digest'],'runtime_lock_digest':parent_manifest['runtime_lock_digest']})
    record={**parent_manifest,'code_digest':code_digest(),'image_evidence_origin':origin,'parent_report_digest':digest(old),'created_at':now(),'task_digest':digest(task),'registry_digest':digest(registry),'evidence_reused_from':str(run),'parent_manifest_digest':digest(parent_manifest),'revision_kind':kind,'supersedes_risk_interpretation':str(run),'core_reexecuted':False}
    before=read_json(run/'input-manifest.json')
    target.mkdir(parents=True,exist_ok=False)
    for name,value in [(kind+'.input.json',payload),('task.json',task),('registry.private.json',registry),('manifest.json',record),('input-manifest.json',before)]:write_json(target/name,value,exclusive=True)
    ledger.save()
    write_json(anchor/'pending-revision.json',{'path':str(target),'anchor_manifest_digest':digest(read_json(anchor/'manifest.json')),'manifest_digest':digest(record)})
    entry=ledger.reserve('resume_identity_check',{'review_pairs':review_charge} if kind=='review' else {},final=False)
    write_json(target/'checkpoint.json',{'state':'VERIFYING','manifest_digest':digest(record),'pending_action':entry['call_id']})
    verify_run(run,recompute_identity=True,identity_timeout=entry['reservation']['wall_seconds']-(time.monotonic()-tick))
    # Reuse only immutable witnesses. Copying their bytes performs no image recomputation.
    shutil.copytree(run/'tools',target/'tools')
    for name in ('model-ledger.json','planner-trace.json','planner-tools.json','planner-requests.jsonl','planner-actions.jsonl','recovery-receipt.json','provider.json','provider-requests.jsonl','session-budget-snapshot.json'):
        if (run/name).exists():shutil.copy2(run/name,target/name)
    if 'rules' in old:
        for name in ('rules-decision.json','rules-policy.json'):shutil.copy2(run/name,target/name)
    if (run/'recovery-receipt.json').exists() and (run/'pre-recovery').exists():shutil.copytree(run/'pre-recovery',target/'pre-recovery')
    ledger.settle(entry,{'wall_seconds':time.monotonic()-tick,**allocation})
    info=interpret(task,Registry(registry),before,ledger)
    tick=time.monotonic();entry=ledger.reserve('finalize',final=True)
    write_json(target/'checkpoint.json',{'state':'FINALIZING','manifest_digest':digest(record),'pending_action':entry['call_id']})
    coverage=copy.deepcopy(old['coverage']);issues=[x for x in old['issues'] if not x.startswith(('Goal/','Entity metadata','No registered entity','Metadata has','Clarification budget'))]
    current_reviews={r['pair_ref']:r for r in old['reviews']}
    superseded=set()
    for item in existing:
        if not item['kind'].startswith('human.'):continue
        facts=item['facts'];current=current_reviews.get(facts['pair_ref'],{})
        stale=any(current.get(k)!=facts[v] for k,v in [('status','decision'),('reviewer','reviewer'),('created_at','created_at')])
        if stale or (human and facts['pair_ref']==payload['pair_ref']):superseded.add(item['evidence_id'])
    evidence=[e for e in existing if not e['kind'].startswith(('metadata.','user.goal'))]
    evidence=[e for e in evidence if e['evidence_id'] not in superseded]
    claims=[c for c in old['claims'] if c['claim_type'] not in ('goal_conflict','declared_entity_overlap') and not (set(c['evidence_refs'])&superseded)]
    evidence.extend(info['evidence']);claims.extend(info['claims']);issues.extend(info['issues']);coverage['metadata']=info['metadata']
    if not info['questions']:issues=[x for x in issues if x!='Required clarification remains unrequested']
    accepted_refs={e['evidence_id'] for e in evidence}
    reviews=[copy.deepcopy(r) for r in old['reviews'] if r['pair_ref'] in accepted_refs]
    if human:
        evidence.append(human)
        for item in evidence:
            if item['evidence_id']==payload['pair_ref']:item['verification_state']['human_review']=payload['decision']
        for row in reviews:
            if row['pair_ref']==payload['pair_ref']:row.update(status=payload['decision'],reviewer=payload['reviewer'],created_at=payload['created_at'])
        if human['kind']=='human.same_source_confirmation':claims.append(ClaimValidator().build('same_source_review',[human],'human_review'))
    coverage['human_review']=review_coverage(reviews)
    for row in reviews:
        if row['status']!='pending':
            for item in evidence:
                if item['evidence_id']==row['pair_ref']:item['verification_state']['human_review']=row['status']
    review_inputs=preserve_review_inputs(evidence,target)
    waiting_reviews=any(r.get('requested') and r['status'] in ('pending','unsure') for r in reviews)
    state='WAITING_USER' if info['questions'] or waiting_reviews else 'PARTIAL' if issues else 'COMPLETED'
    reused_core_evidence_count=sum(e['kind'].startswith('core.') for e in evidence)
    for name,value in [('coverage.json',coverage),('claims.json',claims),('context.json',info['context']),('questions.json',info['questions']),('reviews.json',reviews),('proposal.json',proposal(task,evidence,before))]:write_json(target/name,value,exclusive=True)
    for ev in evidence:append_json(target/'evidence.jsonl',ev)
    if not evidence:(target/'evidence.jsonl').touch(exist_ok=False)
    evmap={e['evidence_id']:e for e in evidence}
    for c in claims:ClaimValidator().validate_claim(c,evmap,{**coverage['profiles'],'metadata':coverage['metadata'],'human_review':coverage['human_review']})
    validation={**read_json(run/'validation.json'),'evidence_sha256':file_hash(target/'evidence.jsonl'),'claim_count':len(claims)}
    validation.update(human_review_coverage_digest=digest(coverage['human_review']),review_inputs=review_inputs)
    write_json(target/'validation.json',validation,exclusive=True)
    result={**old,'state':state,'task':task,'claims':claims,'coverage':coverage,'budget':ledger.data,'questions':info['questions'],'reviews':reviews,'issues':issues,'revision':{'kind':kind,'path':str(target),'reused_from':str(run),'core_reexecuted':False,'processor_code_digest':record['code_digest'],'image_evidence_code_digest':origin['investigator_code_digest'],'image_evidence_reused':bool(reused_core_evidence_count),'reused_core_evidence_count':reused_core_evidence_count}}
    result['revision']['superseded_review_evidence_refs']=sorted(superseded)
    if old.get('planning'):
        result['planning']={**old['planning'],'continuation':'host_revision_only_no_new_planning'}
        result['question_backlog']=[]
    from .publication import publish_report
    publish_report(target,result,evidence,ledger,entry,tick,render_report)
    state=result['state']
    checkpoint={'state':state,'report_digest':digest(result),'manifest_digest':digest(record)}
    if result.get('recovery'):checkpoint['recovery_receipt_digest']=digest(result['recovery'])
    write_json(target/'checkpoint.json',checkpoint)
    append_json(target/'events.jsonl',{'state':state,'revision_kind':kind,'time':now(),'image_evidence_reused':bool(reused_core_evidence_count),'processor_code_digest':record['code_digest']})
    write_json(anchor/'latest-revision.json',{'path':str(target),'digest':digest(result)})
    (anchor/'pending-revision.json').unlink()
    return result

def _pending_target(anchor: Path) -> Path | None:
    pointer=anchor/'pending-revision.json'
    if not pointer.exists():return None
    pending=read_json(pointer);target=no_symlink(Path(pending['path']))
    if target.parent!=anchor/'revisions':raise ValueError('Pending revision escaped anchor')
    if pending['anchor_manifest_digest']!=digest(read_json(anchor/'manifest.json')) or pending['manifest_digest']!=digest(read_json(target/'manifest.json')):
        raise ValueError('Pending revision identity changed')
    return target

def _recover_pending_revision(anchor: Path) -> None:
    target=_pending_target(anchor)
    if target is None:return
    from .recovery import recover_interrupted
    recovered=recover_interrupted(target)
    write_json(anchor/'latest-revision.json',{'path':str(target),'digest':digest(recovered)})
    (anchor/'pending-revision.json').unlink()

def _locked_revision(run: Path,payload: dict,kind: str) -> dict:
    run=no_symlink(run)
    lock=no_symlink(run/'.revision.lock')
    with lock.open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        try:
            _recover_pending_revision(run)
            return revise(run,payload,kind)
        except Exception as exc:
            target=_pending_target(run)
            if target is not None:
                task=read_json(target/'task.json')
                ledger=BudgetLedger(task['limits'],target/'ledger.json',read_json(target/'ledger.json'))
                ledger.recover_pending()
                write_json(target/'revision-failure.json',{'state':'FAILED','error_type':type(exc).__name__,'reason':str(exc),'cost_preserved':True,'next_step':'Conservative recovery before another revision; no automatic Core replay.'})
            raise
        finally:fcntl.flock(f,fcntl.LOCK_UN)

def resume_run(run: Path,answers: dict) -> dict:return _locked_revision(run,answers,'answers')
def import_review(run: Path,review: dict) -> dict:return _locked_revision(run,review,'review')


def continue_run(run: Path, *, mode: str='coverage-rules-v3', request=None,
                 provider_config: Path|None=None, env_file: Path|None=None,
                 use_sdk: bool=False, request_id: str='explicit-continuation') -> dict:
    """Explicit next round; cumulative limits and immutable parent are mandatory.

    Local scripted callbacks are accepted only through the Python test boundary.
    A provider must separately authorize the updated task AND continuation scope.
    """
    from .workflow import _execute_task
    if mode not in ('coverage-rules-v3','scripted_test_only','agent'):
        raise ValueError('Unknown continuation mode')
    if (mode=='scripted_test_only') != (request is not None):
        raise ValueError('Scripted continuation needs an explicitly labelled test callback')
    anchor=no_symlink(run)
    key=digest(['continue-v1',mode,request_id])
    target=anchor/'revisions'/key
    with no_symlink(anchor/'.revision.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:
            _recover_pending_revision(anchor)
            if target.exists():return verify_run(target)
            parent=anchor
            if (anchor/'latest-revision.json').exists():
                parent=no_symlink(Path(read_json(anchor/'latest-revision.json')['path']))
                if parent.parent!=anchor/'revisions':raise ValueError('Revision pointer escaped anchor')
            old=verify_run(parent)
            manifest=read_json(parent/'manifest.json')
            if manifest['core_lock_digest']!=file_hash(PROJECT/'core.lock.json') or manifest['runtime_lock_digest']!=file_hash(PROJECT/'core.runtime.lock.json'):
                raise ValueError('Core lock changed; start a new audit')
            registry=read_json(parent/'registry.private.json');task=old['task']
            ledger=BudgetLedger(task['limits'],target/'ledger.json',copy.deepcopy(old['budget']))
            ledger.check_reservation('continuation_preflight')
            provider=None
            if mode=='agent':
                if provider_config is None:raise ValueError('Continuation requires explicit provider authorization')
                config=read_json(provider_config)
                if config.get('continuation_allowed') is not True:raise ValueError('Provider authorization does not cover continuation rounds')
                from .deepseek import DeepSeekProvider
                prior=read_json(parent/'provider.json') if (parent/'provider.json').exists() else None
                origin=prior.get('authorization_origin',prior['task_binding']) if prior else None
                provider=DeepSeekProvider(provider_config,env_file or PROJECT/'.env.local',task,registry,continuation_origin=origin)
                if (parent/'provider.json').exists():
                    if prior['session_binding']!=provider.binding:raise ValueError('Continuation cannot reset provider session budget')
            def started(record):
                write_json(anchor/'pending-revision.json',{'path':str(target),
                    'anchor_manifest_digest':digest(read_json(anchor/'manifest.json')),'manifest_digest':digest(record)})
            result=_execute_task(task,registry,target,mode='rules' if mode=='coverage-rules-v3' else mode,
                                 profiles=[],coverage_rules='coverage-v3' if mode=='coverage-rules-v3' else None,
                                 planner_request=request,provider=provider,use_sdk=use_sdk,
                                 continuation=parent,on_started=started)
            write_json(anchor/'latest-revision.json',{'path':str(target),'digest':digest(result)})
            (anchor/'pending-revision.json').unlink()
            return result
        except Exception as exc:
            pending=_pending_target(anchor)
            if pending is not None:
                ledger=BudgetLedger(read_json(pending/'task.json')['limits'],pending/'ledger.json',read_json(pending/'ledger.json'))
                ledger.recover_pending()
                write_json(pending/'revision-failure.json',{'state':'FAILED','reason':str(exc),'cost_preserved':True,'next_step':'Explicit recover or next revision conservatively recovers this interruption; no replay.'})
            raise
        finally:
            fcntl.flock(lock,fcntl.LOCK_UN)
