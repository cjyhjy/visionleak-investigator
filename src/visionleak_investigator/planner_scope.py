"""Aggregate-only scope and conservative resource guidance for the pinned Core.

Bounds are deliberately pessimistic full-scan admission checks, not forecasts or
claims that a perceptual detector will find every relation. No truth is read.
"""
from __future__ import annotations

FAMILIES = {'base': {'identity'}, 'transform': {'identity','transform'},
            'local': {'identity','local'}, 'all': {'identity','transform','local'}, 'orb': {'identity','orb'}}


def work_bounds(images: int, profile: str) -> dict:
    """Core 0.6.0: <=8 orientations, 20 local windows, 64 pair distances.

Queries visit at most all earlier nodes; insertion at most every existing node.
MIH at radius 6 uses 68 probes/query, <=4 postings/node and one ancestor visit/node.
Conservative maxima include same-split work. Exact/local/global pair checks share
Core's per-image seen set. This bound says nothing about decode failures or time.
"""
    if type(images) is not int or images<0 or profile not in FAMILIES:raise ValueError('Invalid bound input')
    n=images; pairs=n*(n-1)//2; v=8 if profile in ('transform','all') else 1
    w=20 if profile in ('local','all') else 0
    nodes=[n*v,n*w]
    return {'comparisons':(v*v+w*w+65)*pairs+sum(k*(k-1)//2 for k in nodes),
            'index_operations':sum(k*(68+5*k) for k in nodes),
            'pairs':pairs}


def goal_requirements(task: dict, coverage: dict, ledger) -> dict:
    """Host-owned prerequisites, independent of content scan admission."""
    required=[];blocked=[]
    if not task['goal_confirmed'] or task['goal']=='unspecified':
        required.append('clarify_goal')
    elif task['goal'] in ('new_entity_generalization','same_entity_new_view'):
        if not task['metadata_ref']:blocked.append('registered_entity_metadata_missing')
        elif not task['entity_key_confirmed']:required.append('clarify_entity_key')
        elif coverage['metadata']['state']=='not_run':required.append('check_groups')
    actionable=False
    if required:
        try:
            allocation={'questions':1} if required[0].startswith('clarify_') else None
            ledger.check_reservation('goal_prerequisite',allocation)
            actionable=ledger.remaining('tool_calls')>=task['limits']['finalization_reserve_tool_calls']+2
        except ValueError:pass
    return {'required_actions':required,'blocked_reasons':blocked,'actionable':actionable,
            'complete':not required and not blocked,
            'priority':'Resolve goal/field confirmation and entity interpretation before successful finalization; scan availability does not resolve these prerequisites.'}


def scope_status(task: dict, coverage: dict, ledger, *, before_request: bool=False, policy: str='coverage-v2') -> dict:
    if policy not in ('coverage-v2','coverage-v3'):raise ValueError('Unknown coverage policy')
    bounded=policy=='coverage-v3'
    profiles=coverage['profiles'];base=profiles.get('base',{})
    active=task['goal_confirmed'] and task['goal']=='content_audit'
    covered=set().union(*(FAMILIES[k] for k,v in profiles.items() if v.get('complete'))) if profiles else set()
    missing=sorted({'identity','transform','local'}-covered)
    n=coverage['input_preflight']['image_count']; pixels=base.get('scope',{}).get('totalDecodedPixels',0)
    remaining={k:ledger.remaining(k) for k in ('tool_calls','audit_runs','comparisons','index_operations','decoded_pixels','wall_seconds')}
    # Mirrors workflow.audit_profile; a fresh scan redoes base work and verification.
    from .core import phase_allocation
    allocation=min(10000000,int(remaining['comparisons']),int(remaining['index_operations']//16))
    options={}
    for profile in ('all','transform','local','orb'):
        allocation=phase_allocation(profile,int(remaining['comparisons']),int(remaining['index_operations']))['comparisons']
        bounds=work_bounds(n,profile);reasons=[]
        if not active:reasons.append('goal_not_confirmed_content_audit')
        if profile in profiles or FAMILIES[profile]<=covered:reasons.append('already_attempted_or_covered')
        if not base.get('complete'):reasons.append('base_incomplete')
        if coverage['verification'].get(base.get('audit_id'),{}).get('state')!='passed':reasons.append('base_unverified')
        if ledger.data['spent']['audit_runs']>=min(3,task['limits']['max_core_audit_runs']):reasons.append('audit_limit')
        if profile=='orb':
            if not task.get('core_options',{}).get('enable_orb'):reasons.append('orb_not_enabled')
            if any(ledger.remaining(key)<=0 for key in ('orb_comparisons','orb_pair_checks','orb_pixels')):reasons.append('orb_budget_unavailable')
        if bounded:
            if allocation<=0:reasons.append('no_comparison_or_index_allocation')
            if any(k!='base' and not v.get('complete') for k,v in profiles.items()):reasons.append('supplement_incomplete_no_automatic_rescan')
        else:
            if allocation<bounds['comparisons'] or allocation*16<bounds['index_operations']:reasons.append('conservative_work_bound_not_affordable')
            if bounds['pairs']>task['limits']['max_pairs_per_audit']:reasons.append('pair_limit')
        if n>task['limits']['max_images']:reasons.append('image_limit')
        if not pixels or min(100000000,remaining['decoded_pixels']-min(pixels,remaining['decoded_pixels']//2))<pixels or remaining['decoded_pixels']<2*pixels:reasons.append('decode_and_verify_allowance')
        # audit, verification, next model request, metadata interpretation, finalization reserve
        if remaining['tool_calls']<4+task['limits']['finalization_reserve_tool_calls']+int(before_request):reasons.append('tool_reserve')
        if remaining['wall_seconds']<=task['limits']['finalization_reserve_seconds']:reasons.append('time_reserve')
        options[profile]={'admissible':not reasons,'adds':sorted(FAMILIES[profile]-covered),
                          'work_bound':bounds,'blocked_reasons':reasons}
        if bounded:
            options[profile].update(admission_mode='blocked' if reasons else 'bounded_attempt',
                worst_case_fits=allocation>=bounds['comparisons'] and allocation*16>=bounds['index_operations'] and bounds['pairs']<=task['limits']['max_pairs_per_audit'],
                completion_guaranteed=False,
                enforced_caps={**phase_allocation(profile,int(remaining['comparisons']),int(remaining['index_operations'])),'pairs':task['limits']['max_pairs_per_audit']})
    result={'policy':policy,'active':active,'covered':sorted(covered),'missing':missing,
            'remaining':remaining,'audit_comparison_allocation':allocation,'profiles':options,
            'basis':'Pinned Core worst-case work admission, not measured runtime or detection completeness; conservative deferral may skip affordable work.',
            'priority':'all if admissible; otherwise transform/local if admissible and adds coverage; otherwise stop with missing scope explicit'}
    if bounded:
        available=[p for p in ('all','transform','local','orb') if options[p]['admissible']]
        stop=active and bool(missing) and not available
        reason='insufficient_evidence' if not base.get('complete') or coverage['verification'].get(base.get('audit_id'),{}).get('state')!='passed' else 'budget_exhausted'
        result.update(missing=missing if active else [],requirements=goal_requirements(task,coverage,ledger),
            available_audits=available,stop_required=stop,recommended_stop_reason=reason if stop else None,
            basis='Bounded attempt under unchanged Core comparison/index/pair/pixel caps; worst-case work is diagnostic, completion is not guaranteed. Stop after an incomplete supplement and retain its evidence and missing scope.')
    return result
