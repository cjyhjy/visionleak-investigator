import asyncio
import pytest
from visionleak_investigator.common import PROJECT
from visionleak_investigator.audit_plugin import make_tool, summary
from visionleak_investigator.interaction import resume_run
from visionleak_investigator.integrity import verify_run


def test_plugin_comparison(tmp_path):
    pytest.importorskip('openjiuwen')
    tool = make_tool({'sample': (PROJECT/'examples/parts', PROJECT/'examples/parts.csv')}, tmp_path)
    def invoke(key):
        return asyncio.run(tool.invoke({'dataset_id':key}))
    assert invoke('../../etc') == {'error':'unknown_dataset'}
    first = invoke('sample')
    assert first['unchanged'] and first['claims']['byte_identity'] == 1
    assert first['state'] == 'WAITING_USER' and first['audits'] == 1
    root = tmp_path/first['run_id']
    for goal, conflicts in [('new_entity_generalization',2), ('same_entity_new_view',0)]:
        rev = resume_run(root, {'actor':'test fixture','goal':goal,'entity_key':'entity_id'})
        assert rev['state']=='COMPLETED' and rev['revision']['core_reexecuted'] is False
        data = summary(rev)
        assert data['audits']==1 and data['unchanged']
        assert data['claims'].get('goal_conflict',0)==conflicts
        assert data['claims']['byte_identity']==1
    assert invoke('sample') == {'error':'session_limit'}
    assert verify_run(root)['state']=='WAITING_USER'
