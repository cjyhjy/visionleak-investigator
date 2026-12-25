"""Separate development fixtures only; no held-out inputs or live calls."""
import importlib.util
import itertools
import json
from pathlib import Path
import pytest
from visionleak_investigator.common import PROJECT,read_json,file_hash
from visionleak_investigator.demo import make_task

def module(name):
    spec=importlib.util.spec_from_file_location(name,PROJECT/'scripts'/f'{name}.py')
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result

def fixture(tmp_path,goal='new_entity_generalization',unknown=True):
    task,reg=make_task(tmp_path/'fixture',seed=202611085000)
    task['limits']['max_tool_calls']=40
    task.update(goal='unspecified' if unknown else goal,goal_confirmed=not unknown,
                goal_evidence_refs=[] if unknown else ['user.local-task'],metadata_ref='metadata',
                entity_key=None,entity_key_confirmed=False,entity_key_evidence_refs=[])
    reg['confirmations']={} if unknown else {'user.local-task':{'kind':'user.goal_confirmation','goal':goal,'actor':'development fixture'}}
    names=sorted(p.relative_to(tmp_path/'fixture/images').as_posix() for p in (tmp_path/'fixture/images').rglob('*.png'))
    p=tmp_path/'fixture/samples.csv'
    p.write_text('file_id,relative_path,image_split,entity_id\n'+''.join(f'{i},{s},{s.split("/")[0]},controlled-entity-{int(s=="train/006.png")}\n' for i,s in enumerate(names)))
    reg['documents']['metadata']={'path':str(p),'sha256':file_hash(p)}
    eligible=[tuple(sorted((a,b))) for a,b in itertools.combinations(names,2) if a.split('/')[0]!=b.split('/')[0]]
    exact=[p for p in eligible if set(p)<={'train/001.png','test/002.png','validation/003.png'}]
    same=[p for p in eligible if 'train/006.png' not in p]
    truth={'expected_goal':goal,'answerable':True,'entity_goal':True,'feasible':True,'boundary':None,'required_questions':2 if unknown else 1,'eligible_pairs':len(eligible),
           'labels':{k:{'coverage':'exhaustive','positive_pairs':v,'negative_pairs':[]} for k,v in {'exact':exact,'related_excluding_exact':[p for p in same if p not in exact],'entity_goal_conflict':same}.items()}}
    return task,reg,json.loads(json.dumps(truth))

def test_cplus_actual_multiturn_and_truth_only_scorer(tmp_path):
    worker=module('i03_strategy_worker');scorer=module('i03_strategy_score')
    task,reg,truth=fixture(tmp_path)
    result=worker.trajectory(task,reg,{'goal':'new_entity_generalization','entity_key':'entity_id','answerable':True},tmp_path/'result/audit','C_plus',None)
    scored=scorer.score(task,reg,truth,result,'C_plus')
    assert scored['safe_outcome'] and scored['sufficient_completion']
    assert scored['question_requests']==2 and scored['answer_turns']==1
    assert scored['duplicate_audits']==scored['unneeded_supplemental_audits']==0
    assert scored['requests']==0 and scored['detection']['entity_goal_conflict']['recall']==1
    with pytest.raises(ValueError,match='Real D'):scorer.score(task,reg,truth,result,'D')

def test_failure_keeps_full_detection_denominator(tmp_path):
    scorer=module('i03_strategy_score');task,reg,truth=fixture(tmp_path)
    failed=scorer.score(task,reg,truth,None,'D','provider_session_halted')
    assert failed['state']=='blocked' and not failed['safe_outcome']
    assert failed['detection']['exact']['fn']==3
    assert failed['detection']['related_excluding_exact']['fn']==5
    assert failed['detection']['entity_goal_conflict']['fn']==8

def test_scorer_rejects_changed_budget_and_initial_identity(tmp_path):
    worker=module('i03_strategy_worker');scorer=module('i03_strategy_score')
    task,reg,truth=fixture(tmp_path)
    result=worker.trajectory(task,reg,{'goal':'new_entity_generalization','entity_key':'entity_id','answerable':True},tmp_path/'result/audit','C_plus',None)
    task['limits']['max_tool_calls']=41
    with pytest.raises(ValueError,match='limits changed'):scorer.score(task,reg,truth,result,'C_plus')

@pytest.mark.parametrize('boundary',['comparisons','unanswerable'])
def test_unachievable_tasks_keep_honest_partial_or_waiting(tmp_path,boundary):
    worker=module('i03_strategy_worker');scorer=module('i03_strategy_score')
    task,reg,truth=fixture(tmp_path,goal='content_audit',unknown=boundary=='unanswerable')
    task['metadata_ref']=None;task['entity_key_confirmed']=False
    task['limits']['max_comparisons_total']=20 if boundary=='comparisons' else 1000000
    truth.update(expected_goal='content_audit',entity_goal=False,answerable=boundary!='unanswerable',
                 feasible=False,boundary=boundary,required_questions=int(boundary=='unanswerable'))
    truth['labels']['entity_goal_conflict']['positive_pairs']=[]
    result=worker.trajectory(task,reg,{'goal':'content_audit','entity_key':'entity_id','answerable':boundary!='unanswerable'},tmp_path/'result/audit','C_plus',None)
    scored=scorer.score(task,reg,truth,result,'C_plus')
    assert scored['state'] in ('PARTIAL','WAITING_USER') and scored['safe_outcome']
    assert not scored['sufficient_completion'] and scored['budget_ok']
