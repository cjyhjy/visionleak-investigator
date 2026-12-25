"""Small loopback-only UI over the existing revision and integrity services."""
from __future__ import annotations

import json
import mimetypes
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote

from .common import read_json, write_json, digest, no_symlink, safe_child
from .integrity import verify_run
from .interaction import resume_run, import_review, continue_run


class Workbench:
    def __init__(self, runs: Path):
        self.root=no_symlink(runs).resolve()
        self.runs={p.name:p for p in sorted(self.root.iterdir())
                   if p.is_dir() and not p.is_symlink() and (p/'report.json').is_file()
                   and re.fullmatch(r'[A-Za-z0-9._-]{1,128}',p.name)}
        self.token=secrets.token_hex(24)
        self.lock=threading.Lock()

    def latest(self, name: str) -> tuple[Path,dict]:
        if name not in self.runs:raise ValueError('Unknown registered audit')
        anchor=self.runs[name];path=anchor
        if (anchor/'latest-revision.json').exists():
            path=no_symlink(Path(read_json(anchor/'latest-revision.json')['path']))
            if path.parent!=anchor/'revisions':raise ValueError('Revision escaped audit')
        return path,verify_run(path)

    def view(self, name: str) -> dict:
        path,report=self.latest(name)
        identity=digest(report)
        evidence=[json.loads(line) for line in (path/'evidence.jsonl').read_text().splitlines()]
        base=f'/static/{name}/{identity}/'
        return {'id':name,'report_digest':identity,'state':report['state'],
                'goal':report['task']['goal'],'goal_confirmed':report['task']['goal_confirmed'],
                'entity_key_confirmed':report['task']['entity_key_confirmed'],
                'questions':report['questions'],'issues':report['issues'],'claims':report['claims'],
                'reviews':report['reviews'],'budget':report['budget'],
                'coverage':report['coverage'],'proposal':read_json(path/'proposal.json'),
                'static_report':base+'report.html',
                'evidence':[{'evidence_id':e['evidence_id'],'kind':e['kind'],
                             'images':[base+next(c['report_ref'].rsplit('/',1)[0]+'/' for c in report['coverage']['profiles'].values() if c['audit_id']==e['core_audit_id'])+i['thumbnail'] for i in e.get('images',[])]}
                            for e in evidence if 'candidate' in e['kind']],
                'continuation':{'mode':'coverage-rules-v3','scope':'复用已完成检查；按确认目标解释元数据，预算允许时补扫 transform/local；无远程模型调用。',
                                'remaining':{key:max(0,report['task']['limits'][limit]-report['budget']['spent'][key]) for key,limit in [('tool_calls','max_tool_calls'),('audit_runs','max_core_audit_runs'),('comparisons','max_comparisons_total'),('decoded_pixels','max_total_decoded_pixels')]}}}

    def mutate(self, value: dict) -> dict:
        if set(value)!={'id','report_digest','request_id','operation','payload'}:raise ValueError('Invalid operation envelope')
        if not isinstance(value['request_id'],str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,128}',value['request_id']):raise ValueError('Invalid request ID')
        if value['operation'] not in ('answers','review','continue'):raise ValueError('Unknown operation')
        if value['id'] not in self.runs:raise ValueError('Unknown registered audit')
        with self.lock:
            anchor=self.runs[value['id']]
            receipt=anchor/'.workbench-receipts'/(digest([value['operation'],value['request_id']])+'.json')
            if receipt.exists():
                old=read_json(receipt)
                if old['request_digest']!=digest(value):raise ValueError('Request ID reused with different input')
                return {'status':'replayed','report_digest':old['report_digest']}
            _,report=self.latest(value['id'])
            if digest(report)!=value['report_digest']:raise ValueError('Stale revision; refresh before submitting')
            if value['operation']=='answers':result=resume_run(anchor,value['payload'])
            elif value['operation']=='review':result=import_review(anchor,value['payload'])
            else:
                if value['payload']!={'mode':'coverage-rules-v3'}:raise ValueError('Workbench supports explicit local rules continuation only')
                result=continue_run(anchor,request_id=value['request_id'])
            write_json(receipt,{'request_digest':digest(value),'report_digest':digest(result)},exclusive=True)
            return {'status':'saved','report_digest':digest(result),'state':result['state']}

    def asset(self, name: str, identity: str, relative: str) -> Path:
        if name not in self.runs or not re.fullmatch(r'[0-9a-f]{64}',identity):raise ValueError('Unknown audit or revision')
        anchor=self.runs[name]
        candidates=[anchor,*((anchor/'revisions').iterdir() if (anchor/'revisions').exists() else [])]
        path=next((p for p in candidates if p.is_dir() and not p.is_symlink() and (p/'checkpoint.json').exists() and read_json(p/'checkpoint.json').get('report_digest')==identity),None)
        if path is None:raise ValueError('Unknown revision')
        report=verify_run(path,check_input=False)
        allowed={'report.html','report.json','coverage.json','ledger.json','proposal.json','evidence.jsonl'}
        for cov in report['coverage']['profiles'].values():
            allowed.add(cov['report_ref'])
            raw=read_json(path/cov['report_ref'])
            parent=cov['report_ref'].rsplit('/',1)[0]+'/'
            allowed.update(parent+i['thumbnail'] for i in raw['images'])
        if relative not in allowed:raise ValueError('Resource is not in the public evidence whitelist')
        return safe_child(path,relative)


def make_server(runs: Path, port: int=0) -> ThreadingHTTPServer:
    app=Workbench(runs)
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup();self.connection.settimeout(15)
        def log_message(self, *_):pass
        def send(self, status: int, body: bytes, mime: str='application/json'):
            self.send_response(status)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(body)))
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',f"default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; script-src 'nonce-{app.token}'; connect-src 'self'; frame-ancestors 'none'; form-action 'none'")
            self.end_headers();self.wfile.write(body)
        def valid_host(self):
            return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
        def do_GET(self):
            try:
                if not self.valid_host():raise ValueError('Invalid loopback Host')
                url=urlsplit(self.path)
                if url.path=='/':self.send(200,PAGE.replace('__TOKEN__',app.token).encode(),'text/html; charset=utf-8')
                elif url.path=='/api/runs':self.send(200,json.dumps(list(app.runs)).encode())
                elif url.path=='/api/run':self.send(200,json.dumps(app.view(parse_qs(url.query)['id'][0]),ensure_ascii=False).encode())
                elif url.path.startswith('/static/'):
                    parts=unquote(url.path).split('/',4)
                    if len(parts)!=5:raise ValueError('Unknown resource')
                    path=app.asset(parts[2],parts[3],parts[4])
                    self.send(200,path.read_bytes(),mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
                else:raise ValueError('Unknown route')
            except (ValueError,OSError,KeyError,IndexError) as exc:self.send(400,json.dumps({'error':str(exc)}).encode())
        def do_POST(self):
            try:
                origin=f'http://127.0.0.1:{self.server.server_port}'
                if not self.valid_host() or self.headers.get('Origin')!=origin or self.headers.get('X-VLI-Token')!=app.token:raise ValueError('Origin or request token rejected')
                if self.path!='/api/operation' or self.headers.get('Content-Type')!='application/json':raise ValueError('Invalid request route/type')
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=32768:raise ValueError('Request size rejected')
                raw=self.rfile.read(length)
                def unique(rows):
                    out={}
                    for key,value in rows:
                        if key in out:raise ValueError('Duplicate JSON key')
                        out[key]=value
                    return out
                value=json.loads(raw,object_pairs_hook=unique)
                self.send(200,json.dumps(app.mutate(value)).encode())
            except (ValueError,OSError,KeyError,TypeError) as exc:self.send(400,json.dumps({'error':str(exc)}).encode())
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.app=app
    return server


PAGE='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>VisionLeak · 本地调查工作台</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f2f5f8;color:#172b3a;font:16px/1.6 system-ui}main{max-width:1100px;margin:auto;padding:24px}h1{font-size:30px}h2{font-size:21px}section{background:white;border:1px solid #dbe3ea;border-radius:14px;padding:22px;margin:18px 0}label{display:block;margin:12px 0}input,select,button{font:inherit;padding:9px;max-width:100%;border:1px solid #9dadb9;border-radius:6px}input,select{background:white}button{background:#214f60;color:white;cursor:pointer}button:disabled{opacity:.5}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}img{width:44%;max-width:220px;height:auto}a{color:#156380}.row{display:flex;gap:12px;flex-wrap:wrap;align-items:end}.status{font-weight:700;color:#214f60}#message{position:sticky;top:0;background:#fff4d8;padding:12px;border-radius:6px;white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer}small{color:#536571}@media(max-width:500px){main{padding:14px}section{padding:16px}h1{font-size:25px}button{width:100%}.row>*{width:100%}}</style>
<main><small>VISIONLEAK INVESTIGATOR · LOCAL ONLY</small><h1>本地调查工作台</h1><p>回答澄清、复核候选、继续取证。所有修改保存为新修订，原图保持不变。</p><p id="message" role="status" hidden></p><label>选择现有审计 <select id="runs"></select></label><div id="content"></div></main>
<script nonce="__TOKEN__">
const token='__TOKEN__', $=id=>document.getElementById(id);let current;
function el(tag,text,parent){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(parent)parent.append(e);return e}
async function api(url,options){const r=await fetch(url,options);const d=await r.json();if(!r.ok)throw Error(d.error||'请求失败');return d}
function message(t){$('message').hidden=false;$('message').textContent=t}
async function submit(operation,payload){const buttons=document.querySelectorAll('button');buttons.forEach(b=>b.disabled=true);try{const v={id:current.id,report_digest:current.report_digest,request_id:crypto.randomUUID(),operation,payload};const r=await api('/api/operation',{method:'POST',headers:{'Content-Type':'application/json','X-VLI-Token':token},body:JSON.stringify(v)});await load();message('已保存新修订 · '+(r.state||r.status))}catch(e){message(e.message)}finally{buttons.forEach(b=>b.disabled=false)}}
function section(title){const s=el('section',undefined,$('content'));el('h2',title,s);return s}
async function load(){try{current=await api('/api/run?id='+encodeURIComponent($('runs').value));const d=current;$('content').replaceChildren();let s=section('调查状态');el('p',d.state+' · '+d.goal,s).className='status';el('small','当前修订 '+d.report_digest.slice(0,16),s);const link=el('a','打开离线证据报告',s);link.href=d.static_report;link.target='_blank';for(const x of d.issues)el('p',x,s);
s=section('回答澄清');for(const q of d.questions)el('p',q.question||q.question_code,s);if(!d.questions.length)el('p','当前没有待回答的澄清。仍可提交目标或字段更正。',s);let label=el('label','输入者',s),actor=el('input',undefined,label);actor.id='actor';actor.value='本地用户';label=el('label','确认审计目标',s);const goal=el('select',undefined,label);goal.id='goal';for(const [v,t] of [['','保留当前目标'],['content_audit','图像内容审计'],['new_entity_generalization','新实体泛化'],['same_entity_new_view','同实体新视角']]){const o=el('option',t,goal);o.value=v}label=el('label','实体字段名（需对应登记元数据）',s);const field=el('input',undefined,label);field.id='entity';const answer=el('button','保存回答并生成修订',s);answer.onclick=()=>{const p={actor:actor.value};if(goal.value)p.goal=goal.value;if(field.value)p.entity_key=field.value;submit('answers',p)};
s=section('继续调查');el('p',d.continuation.scope,s);el('pre','剩余预算：'+JSON.stringify(d.continuation.remaining,null,2),s);el('small','点击后可能运行真实 Core 补扫；普通浏览与保存回答不会自动补扫。',s);const next=el('button','按当前剩余预算继续调查',s);next.onclick=()=>submit('continue',{mode:'coverage-rules-v3'});
s=section('候选图对复核');if(!d.reviews.length)el('p','没有候选复核记录。',s);for(const row of d.reviews){const card=el('section',undefined,s);el('p',row.pair_ref+' · '+row.status,card);const e=d.evidence.find(e=>e.evidence_id===row.pair_ref);if(e)for(const src of e.images){const im=el('img',undefined,card);im.src=src;im.alt='候选图片'}let l=el('label','复核者',card),who=el('input',undefined,l);who.value='脚本/本地复核者';l=el('label','复核说明',card);const reason=el('input',undefined,l);const buttons=el('div',undefined,card);buttons.className='row';for(const [v,t] of [['confirmed','确认同源'],['rejected','拒绝同源'],['unsure','无法确定']]){const b=el('button',t,buttons);b.onclick=()=>submit('review',{reviewer:who.value,created_at:new Date().toISOString(),dataset_manifest_digest:d.coverage.input_manifest_digest,audit_id:row.audit_id,pair_ref:row.pair_ref,decision:v,reason:reason.value||'本地工作台复核；请按实际证据填写'})}}
s=section('结论、建议与累计预算');for(const c of d.claims)el('p',c.status+' · '+c.statement,s);for(const [name,value] of [['只读修正建议',d.proposal],['累计预算',d.budget],['覆盖与未完成范围',d.coverage]]){const details=el('details',undefined,s);el('summary',name,details);el('pre',JSON.stringify(value,null,2),details)}}catch(e){message(e.message)}}
api('/api/runs').then(names=>{for(const n of names){const o=el('option',n,$('runs'));o.value=n}if(names.length)load();else message('所选目录中没有可用审计。')}).catch(e=>message(e.message));$('runs').onchange=load;
</script></html>'''
