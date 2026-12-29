"""Experimental action links: real local HTTP, optional simulated DOM (Node), no AI."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import quote

with tempfile.TemporaryDirectory() as tmp:
    work=Path(tmp)/'workspace';work.mkdir()
    (work/'calc.py').write_text('def add(a,b):\n    return a-b\n')
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    origin=f'http://127.0.0.1:{port}'
    env=dict(os.environ,HOME=tmp)
    p=subprocess.Popen([sys.executable,'qpeo-universal.py','--workspace',str(work),'--desk','--desk-links','--port',str(port)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    def req(method,path='/',body=None,headers=None):
        c=HTTPConnection('127.0.0.1',port,timeout=4)
        try:
            c.request(method,path,body,headers or {});r=c.getresponse();return r.status,r.read().decode(),dict(r.getheaders())
        finally:c.close()
    try:
        for _ in range(50):
            try:status,html,h=req('GET');break
            except OSError:time.sleep(.05)
        else:raise AssertionError('Desk failed to start')
        assert status==200 and 'Cache-Control' in h and h['X-Frame-Options']=='DENY'
        assert "connect-src 'self'" in h['Content-Security-Policy'] and 'Access-Control-Allow-Origin' not in h
        token=json.loads(re.search(r'const token=("[^"\n]+"), boot=',html).group(1))
        assert 'links=true' in html and 'function loadLink()' in html
        edit={'ops':[{'tool':'edit','args':{'path':'calc.py','changes':[{'old':'a-b','new':'a+b'}]}}]}
        raw=json.dumps(edit,separators=(',',':'))
        fragment='#q='+quote(raw,safe='')
        # Fragment is browser-local; ordinary GET cannot execute the action.
        assert 'a-b' in (work/'calc.py').read_text()
        headers={'Origin':origin,'X-Qpeo-Session':token,'Content-Type':'application/json'}
        assert req('POST','/run',raw,{'Content-Type':'application/json'})[0]==403
        assert req('POST','/run',raw,{**headers,'Origin':'https://evil.invalid'})[0]==403
        assert req('POST','/run',raw,{**headers,'Host':'evil.invalid'})[0]==403
        assert req('POST','/run',raw,{**headers,'X-Qpeo-Session':'invalid'})[0]==403
        assert 'a-b' in (work/'calc.py').read_text()
        # Simulated DOM for fragment decoding, user review, and no silent dispatch.
        js='SKIPPED (Node unavailable)'
        if shutil.which('node'):
            script=re.search(r'<script>(.*?)</script>',html,re.S).group(1)
            harness=r'''const vm=require('vm'),assert=require('assert');
const input=JSON.parse(require('fs').readFileSync(0,'utf8'));
let calls=0,shareCalls=0; const nodes={};
const node=()=>({value:'',checked:false,disabled:false,hidden:false,textContent:'',parentElement:{appendChild(x){nodes[x.id]=x}},focus(){},select(){},blur(){},scrollIntoView(){}});
const document={getElementById(id){return nodes[id]??=node()},createElement:node,querySelector:node};
const location={hash:input.fragment,pathname:'/',search:''};let hashHandler;
const context={document,location,history:{replaceState(){location.hash=''}},window:{addEventListener(_,fn){hashHandler=fn}},navigator:{share:async()=>{shareCalls++}},TextEncoder,TextDecoder,fetch:async()=>{calls++;return {ok:true,text:async()=>'{"receipt":"fixture","results":[]}'}}};
vm.runInNewContext(input.script,context);const el=id=>document.getElementById(id);
(async()=>{assert.equal(calls,0);assert.equal(location.hash,'');assert.deepStrictEqual(JSON.parse(el('packet').value),input.edit);assert(el('run').disabled);assert(!el('review').checked);await el('run').onclick();assert.equal(calls,0);el('review').checked=true;el('review').onchange();assert(!el('run').disabled);await el('run').onclick();assert.equal(calls,1);assert(el('run').disabled);assert.equal(shareCalls,0);await el('shareResult').onclick();assert.equal(shareCalls,1);location.hash='#q=%ZZ';hashHandler();assert(el('run').disabled);assert.equal(calls,1);location.hash='#q='+encodeURIComponent(JSON.stringify({ops:[{tool:'bash_run',args:{script:'echo bad'}}]}));hashHandler();assert(el('run').disabled);assert.equal(calls,1);location.hash='#c=high%20score';hashHandler();assert.equal(JSON.parse(el('packet').value).ops[0].args.query,'high score');assert(el('run').disabled);assert.equal(calls,1);console.log('PASS');})().catch(e=>{console.error(e);process.exitCode=1});'''
            subprocess.run(['node','-e',harness],input=json.dumps({'script':script,'fragment':fragment,'edit':edit}),text=True,check=True,timeout=10)
            js='PASS (simulated DOM)'
        bad={'ops':[edit['ops'][0],{'tool':'bash_run','args':{'script':'echo bad'}}]}
        assert req('POST','/run',json.dumps(bad),headers)[0]==400
        assert 'a-b' in (work/'calc.py').read_text()
        status,body,_=req('POST','/run',raw,headers)
        assert status==200 and json.loads(body)['receipt'] and 'a+b' in (work/'calc.py').read_text()
        status,body,_=req('POST','/run',json.dumps({'ops':[{'tool':'read','args':{'path':'../private'}}]}),headers)
        assert status==200 and json.loads(body)['reason'] and not json.loads(body)['results']
        print(json.dumps({'action_link_http':'PASS','actual_fixture_edit':True,'explicit_review_js':js,'native_app_integration':'UNVERIFIED','model_turns':0}))
    finally:
        p.terminate();p.wait(timeout=5)
