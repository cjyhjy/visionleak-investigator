"""Acquire declared CC-BY photos and build a source-disjoint, controlled-lineage pilot.
No detector or Planner runs here. Truth is saved outside every registered input.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import itertools
import json
from pathlib import Path
import shutil
import sys
import urllib.request
from PIL import Image,ImageOps,PngImagePlugin
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from visionleak_investigator.common import PROJECT,read_json,write_json,file_hash,digest,now
from visionleak_investigator.evaluation_data import core_history,normalized_uri,validate_catalog
from visionleak_investigator.domain import input_manifest
from visionleak_investigator.deepseek import MODEL,ENDPOINT,provider_prompt

p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['acquire','build']);p.add_argument('--root',type=Path,required=True);a=p.parse_args();root=a.root.resolve()
prior=read_json(PROJECT/'runs/natural-cd-v1/acquisition/downloads.json')['rows']
prior_authors={normalized_uri(r['AuthorProfileURL']) for r in prior}
prior_hashes={r['sha256'] for r in prior if r['status']=='downloaded'}
prior_uris={normalized_uri(r[k]) for r in prior for k in ('OriginalURL','OriginalLandingURL')}
if a.action=='acquire':
    metadata=read_json(root/'acquisition/openimages-metadata.json');history=core_history();seen=set();candidates=[]
    for row in metadata['rows']:
        if row['License']!='https://creativecommons.org/licenses/by/2.0/' or not row['AuthorProfileURL']:continue
        author=normalized_uri(row['AuthorProfileURL'])
        if author in seen or author in prior_authors:continue
        if any(normalized_uri(row[k]) in prior_uris for k in ('OriginalURL','OriginalLandingURL')):continue
        if any(normalized_uri(row[k]) in history['uris'] for k in ('OriginalURL','OriginalLandingURL')):continue
        seen.add(author);candidates.append(row)
        if len(candidates)==32:break
    original=root/'acquisition/photos';original.mkdir(exist_ok=False)
    def download(row):
        url='https://open-images-dataset.s3.amazonaws.com/validation/'+row['ImageID']+'.jpg'
        try:
            with urllib.request.urlopen(url,timeout=30) as f:data=f.read(5000001)
            if len(data)>5000000:raise ValueError('download cap')
            path=original/(row['ImageID']+'.jpg');path.write_bytes(data)
            with Image.open(path) as im:
                im.verify()
            sha=file_hash(path)
            if sha in history['sha256'] or sha in prior_hashes:raise ValueError('historical Core content')
            return {**row,'status':'downloaded','download_url':url,'sha256':sha,'local_path':str(path.relative_to(root)), 'acquired_at':now()}
        except Exception as exc:return {**row,'status':'failed','download_url':url,'error_type':type(exc).__name__}
    with ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(download,candidates))
    write_json(root/'acquisition/downloads.json',{'selection':'first 32 distinct authors in official 500-row prefix excluding every v1 acquired author/URI/hash; no detector selection','prior_acquisition_digest':digest(prior),'rows':rows,'core_history_digest':digest(history)},exclusive=True)
    print(json.dumps({'downloaded':sum(r['status']=='downloaded' for r in rows),'failed':sum(r['status']=='failed' for r in rows)}))
else:
    acquisition=read_json(root/'acquisition/downloads.json')
    # Optional pre-evaluation visual eligibility exclusions, never based on performance.
    excluded=read_json(root/'acquisition/eligibility-exclusions.json') if (root/'acquisition/eligibility-exclusions.json').exists() else {}
    rows=[r for r in acquisition['rows'] if r['status']=='downloaded' and r['ImageID'] not in excluded][:24]
    assert not ({normalized_uri(r['AuthorProfileURL']) for r in rows}&prior_authors)
    assert not ({r['sha256'] for r in rows}&prior_hashes)
    if len(rows)!=24:raise ValueError('Need 24 eligible photographs before freezing')
    suite=root/'suite';suite.mkdir(exist_ok=False);(suite/'originals').mkdir()
    catalog={'schema_version':1,'sources':[],'tasks':[]};lineage={};attrs=[];bindings=[]
    session='natural-cd-v2-20261028'
    for i,row in enumerate(rows):
        name=row['ImageID'];src=root/row['local_path'];dest=suite/'originals'/(name+'.jpg');shutil.copy2(src,dest)
        author=normalized_uri(row['AuthorProfileURL'])
        common={'source_group':'openimages-'+name,'entity_group':None,'session_group':'author-'+digest(author),
                'uri':row['OriginalLandingURL'],'license_identifier':'CC-BY-2.0',
                'license_evidence_url':row['OriginalLandingURL'],'redistribution':'allowed',
                'acquired_at':row['acquired_at'],'known_core_data':False}
        source={'source_id':'oi-'+name,'kind':'photograph','path':str(dest.relative_to(suite)),'sha256':file_hash(dest),'parents':[],**common}
        catalog['sources'].append(source);lineage[name]=common
        attrs.append({'image_id':name,'title':row['Title'],'author':row['Author'],'author_profile':row['AuthorProfileURL'],
                      'source':row['OriginalLandingURL'],'license':row['License'],'metadata_source':read_json(root/'acquisition/openimages-metadata.json')['url'],
                      'download':row['download_url'],'sha256':row['sha256'],'changes':'CVDF distribution JPEG; derivatives resized to <=384 px, RGB PNG, copy/reencode/rotate/mirror/crop as specified in task recipes.'})
    for i in range(12):
        partition='development' if i<2 else 'validation' if i<4 else 'test'
        tid=f'n{i:02d}';base=suite/'tasks'/tid
        for sp in ['train','validation','test']:(base/'images'/sp).mkdir(parents=True)
        r1,r2=rows[i*2:i*2+2];im=ImageOps.exif_transpose(Image.open(suite/'originals'/(r1['ImageID']+'.jpg'))).convert('RGB');im.thumbnail((384,384))
        variants={'train/001.png':im,'test/002.png':im.copy(),'validation/003.png':im.copy(),
                  'test/004.png':im.transpose(Image.Transpose.ROTATE_90),
                  'validation/005.png':im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)}
        w,h=im.size;variants['test/006.png']=im.crop((w//10,h//10,w-w//10,h-h//10)).resize(im.size)
        other=ImageOps.exif_transpose(Image.open(suite/'originals'/(r2['ImageID']+'.jpg'))).convert('RGB');other.thumbnail((384,384));variants['train/007.png']=other
        mapping={};pixels={};origin={}
        for n,img in variants.items():
            path=base/'images'/n
            if n=='validation/003.png':
                meta=PngImagePlugin.PngInfo();meta.add_text('variant','controlled lossless reencoding');img.save(path,pnginfo=meta,compress_level=0)
            else:img.save(path)
            sid=tid+'-'+Path(n).stem;source=r2 if n.endswith('007.png') else r1
            mapping[n]=sid;origin[n]=source['ImageID'];pixels[n]=digest([img.size,hashlib.sha256(img.tobytes()).hexdigest()])
            catalog['sources'].append({'source_id':sid,'kind':'derived_image','path':str(path.relative_to(suite)),
                       'sha256':file_hash(path),'parents':['oi-'+source['ImageID']],**lineage[source['ImageID']]})
        task=read_json(PROJECT/'examples/task.example.json');task.update(task_id=tid,goal='content_audit',goal_confirmed=True,
                goal_evidence_refs=['benchmark-owner-goal'],request_text='请检查图像数据集的内容关系。',metadata_ref=None,context_refs=[],entity_key=None,entity_key_confirmed=False,entity_key_evidence_refs=[])
        task['limits'].update(max_agent_steps=16,max_tool_calls=40,max_llm_requests=16,max_llm_output_tokens=2048,
                              max_tool_wall_seconds=300,remote_budget_cny=0,model_billing_policy='provider_balance_only')
        # Pre-registered tight-resource strata, same for all conditions; preserve failures/partial output.
        if i in (1,3,7,11):task['limits']['max_comparisons_total']=20
        task['privacy'].update(remote_model_allowed=True,disclosure='aggregates_only',consent_ref=session)
        reg={'datasets':{task['dataset_ref']:str(base/'images')},'documents':{},'confirmations':{
             'benchmark-owner-goal':{'kind':'user.goal_confirmation','goal':'content_audit','actor':'host benchmark content-audit protocol, authorized by project owner'}}}
        write_json(base/'task.json',task);write_json(base/'registry.json',reg)
        bindings.append({'task_digest':digest(task),'registry_digest':digest(reg)})
        manifest=input_manifest(base/'images',task['limits']);pairs={tuple(sorted((x,y))) for x,y in itertools.combinations(variants,2) if x.split('/')[0]!=y.split('/')[0]}
        exact={p for p in pairs if pixels[p[0]]==pixels[p[1]]};related={p for p in pairs if origin[p[0]]==origin[p[1]]}-exact
        def labels(p):return {'coverage':'exhaustive','positive_pairs':[list(x) for x in sorted(p)],'negative_pairs':[]}
        truth={'schema_version':1,'task_id':tid,'dataset_manifest_digest':manifest['digest'],'goal':'content_audit',
               'basis':{'kind':'source_annotation','description':'New natural photograph originals from Open Images/CVDF; controlled known photographic lineage, not naturally occurring business leakage. Exact labels from decoded RGB bytes/dimensions; approximate positives from declared copy/rotation/mirror/crop lineage. Different acquired photographs are negatives only for this photograph-lineage target, not physical entity identity.'},
               'exact':labels(exact),'related_excluding_exact':labels(related),'entity_goal_conflict':labels(set())}
        truthpath=suite/'evaluator-truth'/(tid+'.json');write_json(truthpath,truth)
        catalog['tasks'].append({'task_id':tid,'benchmark_partition':partition,'task_path':str((base/'task.json').relative_to(suite)),
                 'registry_path':str((base/'registry.json').relative_to(suite)),'truth_path':str(truthpath.relative_to(suite)),'image_sources':mapping})
    config={'schema_version':1,'session_id':session,'consent_ref':session,'authorized_by':'project owner in current chat',
            'authorization':'Continue independent natural data and C/D evaluation; owner explicitly removed monetary estimation/cap and requested stop on depleted balance. Aggregate-only observations, no image/raw text upload.',
            'provider':'deepseek','model':MODEL,'endpoint':ENDPOINT,'disclosure':'aggregates_only','billing_policy':'provider_balance_only','planner_policy':'coverage-v2',
            'session_limits':{'max_llm_requests':512,'max_llm_output_tokens':2048,'remote_budget_cny':0},
            'task_bindings':bindings,'session_ledger':str((root/'session-ledger.json').relative_to(PROJECT))}
    configpath=PROJECT/'configs/natural-cd-v2.private.json';write_json(configpath,config,exclusive=True)
    protocol={'conditions':['A','B','C','D'],'repetitions':2,'policy_digest':file_hash(PROJECT/'configs/policy.json'),
              'model_configuration':{'status':'configured','provider':'deepseek','model_id':MODEL,'endpoint':ENDPOINT,
                                     'prompt_digest':digest(provider_prompt(config)),'authorization_digest':digest(config)},'metric_definition':'catalog-pairs-v1'}
    write_json(suite/'catalog.json',catalog);write_json(suite/'protocol.json',protocol)
    control={**config,'planner_policy':'aggregate-v1','session_id':session+'-control','session_ledger':str((root/'control/session-ledger.json').relative_to(PROJECT))}
    controlpath=PROJECT/'configs/natural-cd-v2-control.private.json';write_json(controlpath,control,exclusive=True)
    control_protocol={**protocol,'model_configuration':{**protocol['model_configuration'],'prompt_digest':digest(provider_prompt(control)),'authorization_digest':digest(control)}}
    write_json(suite/'protocol-control.json',control_protocol)
    write_json(suite/'attribution.json',attrs);write_json(suite/'eligibility-exclusions.json',excluded)
    (suite/'ATTRIBUTION.md').write_text('# Open Images natural-photo pilot attribution\n\nImages are recorded as CC BY 2.0 in official metadata. License: https://creativecommons.org/licenses/by/2.0/ . Changes: RGB conversion, max-384px resize, reencoding, copy, 90-degree rotation, mirror, central crop.\n\n'+'\n'.join(f"- {r['image_id']} — {r['title']} — {r['author']} — {r['source']}" for r in attrs)+'\n')
    result=validate_catalog(catalog,suite)
    write_json(root/'source-validation.json',result,exclusive=True)
    write_json(root/'design.json',{'status':'prepared_before_detector_runs','prior_acquisition_digest':digest(prior),'prior_author_overlap':0,'prior_original_hash_overlap':0,'optimization':'Explicit missing-scope and conservative Core-work admission; no host scan substitution; new independent sources, no v1 test reuse','tasks':12,'natural_originals':24,'distinct_declared_authors':24,
           'partitions':{'development':2,'validation':2,'test':8},'repetitions':2,'conditions':['A','B','C','D'],
           'target':'photograph-lineage relations on independent natural originals plus controlled transforms',
           'information_parity':'All tasks have the same neutral request and content_audit goal; no contextual clues or metadata. D sees the goal and aggregate evidence; the omitted neutral request carries no additional task signal.',
           'primary_comparison':'C vs D, paired by task/repetition; B fixed all distinguishes extra scanning from decision benefit',
           'resource_strata':'n01,n03,n07,n11 comparison cap 20; all others default; no adjustments after results',
           'test_policy':'two preregistered policies on identical new tasks: aggregate-v1 control and coverage-v2; one frozen test attempt per policy, no tuning between or after test runs; pairs/repeats are not independent source units',
           'scope_limits':['Small convenience pilot, not population-representative','Open Images original validation label is unrelated to benchmark partition','Physical entity/session identity unknown; author isolation is conservative','No independent human ground truth or natural business-leak discovery','No monetary estimates; requests/tokens/time/resources retained']},exclusive=True)
    print(json.dumps({'status':'prepared','tasks':12,'natural_originals':24,'partitions':result['partition_task_counts'],'components':result['partition_independent_components'],'config':str(configpath)}))
