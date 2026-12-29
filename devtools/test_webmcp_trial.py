"""Real loopback fixture; simulate the browser WebMCP registry, not an AI model."""
import json,os,re,shutil,signal,socket,subprocess,sys,tempfile,time
from pathlib import Path
from http.client import HTTPConnection

with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)/'home';home.mkdir();prod=home/'.qpeo-local'/'workspace';prod.mkdir(parents=True);(prod/'game_rules.py').write_text('production sentinel')
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    origin=f'http://127.0.0.1:{port}'
    p=subprocess.Popen([sys.executable,'qpeo-universal.py','--webmcp-trial','--port',str(port)],env=dict(os.environ,HOME=str(home),TMPDIR=tmp),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    def req(path='/',body=None,headers=None):
        c=HTTPConnection('127.0.0.1',port,timeout=5)
        try:
            c.request('GET' if body is None else 'POST',path,body,headers or {});r=c.getresponse();return r.status,r.read().decode()
        finally:c.close()
    try:
        for _ in range(80):
            try:status,html=req();break
            except OSError:time.sleep(.05)
        else:raise AssertionError('Server not started')
        assert status==200 and 'Qpeo WebMCP Trial' in html
        token=json.loads(re.search(r'const token=("[^"\n]+"),api=',html).group(1))
        headers={'Origin':origin,'X-Qpeo-Session':token,'Content-Type':'application/json'}
        assert req('/arm','{}')[0]==403 and req('/arm','{}',{**headers,'Origin':'https://evil.invalid'})[0]==403
        assert req('/tool','{"action":"read"}',headers)[0]==400
        if shutil.which('node'):
            js=re.search(r'<script>(.*?)</script>',html,re.S).group(1)
            harness=r'''const vm=require('vm'),assert=require('assert');const input=JSON.parse(require('fs').readFileSync(0,'utf8'));const nodes={};let tool;const get=id=>nodes[id]??={disabled:false,textContent:''};const api={registerTool(t){tool=t;return Promise.resolve()}};const ctx={document:{modelContext:api,getElementById:get},navigator:{},fetch:(path,args)=>fetch(input.origin+path,{...args,headers:{...args.headers,Origin:input.origin}})};vm.runInNewContext(input.js,ctx);(async()=>{assert(!tool);await get('arm').onclick();assert(tool&&tool.name==='qpeo');let read=JSON.parse(await tool.execute({action:'read'}));assert(read.source.includes('base + multiplier'));assert(JSON.parse(await tool.execute({action:'edit',old:'base + multiplier',new:'base * multiplier',challenge:'wrong'})).error);assert(JSON.parse(await tool.execute({action:'edit',old:'return base + multiplier',new:'return 999',challenge:read.challenge})).error);let edit=JSON.parse(await tool.execute({action:'edit',old:'return base + multiplier',new:'return base * multiplier',challenge:read.challenge}));assert.equal(edit.webmcp_trial,'PASS');assert.equal(edit.unit_tests,'3/3');assert.equal(edit.tool_calls,2);assert(JSON.parse(await tool.execute({action:'edit',old:'return base + multiplier',new:'return base * multiplier',challenge:read.challenge})).error);let check=JSON.parse(await tool.execute({action:'read'}));assert(check.webmcp_trial==='PASS'&&check.source.includes('base * multiplier'));assert(get('receipt').textContent.includes('PASS'));console.log(JSON.stringify(edit));})().catch(e=>{console.error(e);process.exitCode=1});'''
            subprocess.run(['node','-e',harness],input=json.dumps({'js':js,'origin':origin}),text=True,check=True,timeout=15)
            js_status='PASS (simulated WebMCP registry, real HTTP)'
        else:
            assert req('/arm','{}',headers)[0]==200
            status,body=req('/tool','{"action":"read"}',headers);proof=json.loads(body);assert status==200 and 'base + multiplier' in proof['source']
            edit={'action':'edit','old':'base + multiplier','new':'base * multiplier','challenge':proof['challenge']}
            assert req('/tool',json.dumps({**edit,'challenge':'wrong'}),headers)[0]==400
            status,body=req('/tool',json.dumps(edit),headers);proof=json.loads(body);assert status==200 and proof['webmcp_trial']=='PASS' and proof['unit_tests']=='3/3'
            js_status='SKIPPED (Node unavailable)'
        status,body=req('/tool','{"action":"read"}',headers);assert status==200 and json.loads(body)['webmcp_trial']=='PASS'
        assert req('/tool','{"action":"edit"}',headers)[0]==400
        assert (prod/'game_rules.py').read_text()=='production sentinel'
        print(json.dumps({'webmcp_trial':'PASS','js':js_status,'real_browser_model':'UNVERIFIED','production_unchanged':True,'model_turns':0}))
    finally:
        p.send_signal(signal.SIGINT);out,err=p.communicate(timeout=10);assert p.returncode==0,(out,err)
        assert not list(Path(tmp).glob('qpeo-webmcp-trial-*'))
