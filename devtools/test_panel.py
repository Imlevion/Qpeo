"""Local app end-to-end HTTP test, simulated relay; no model or network."""
import json,os,re,signal,subprocess,sys,tempfile,time
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp);home=base/'home';home.mkdir()
    fake=base/'cloudflared';relay=base/'relay.json'
    fake.write_text('#!'+sys.executable+'\nimport json,os,sys,time\nif "--version" in sys.argv: print("cloudflared version 2026.10.2"); sys.exit(0)\nopen(os.environ["FAKE_RELAY"],"w").write(json.dumps({"url":sys.argv[sys.argv.index("--url")+1],"pid":os.getpid()}))\nprint("https://qpeo-panel-test.trycloudflare.com",flush=True)\nwhile True: time.sleep(.2)\n')
    fake.chmod(0o700)
    env=dict(os.environ,HOME=str(home),TMPDIR=tmp,PATH=str(base)+os.pathsep+os.environ['PATH'],FAKE_RELAY=str(relay))
    process=subprocess.Popen([sys.executable,'qpeo-universal.py','--app'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    def req(port,path,headers,body=None,method='POST'):
        conn=HTTPConnection('127.0.0.1',port,timeout=12)
        try:
            conn.request(method,path,json.dumps(body) if body is not None else None,headers)
            response=conn.getresponse();raw=response.read();headers=dict(response.getheaders())
            return response.status,headers,json.loads(raw) if 'application/json' in headers.get('Content-Type','') and raw else raw
        finally:conn.close()
    try:
        startup=process.stdout.readline();url=urlsplit(startup.split('siap: ',1)[1].strip());origin=f'http://{url.netloc}'
        again=subprocess.run([sys.executable,'qpeo-universal.py','--app'],env=env,text=True,capture_output=True,timeout=5)
        assert again.returncode==0 and url.geturl() in again.stdout
        assert (home/'.qpeo-local/panel-session.json').stat().st_mode & 0o077 == 0
        local={'Host':url.netloc,'Origin':origin,'X-Qpeo-Local':url.fragment,'Content-Type':'application/json'}
        def app(action,**args):
            st,h,r=req(url.port,'/control',local,{'action':action,**args})
            assert st==200,(action,st,r)
            return r
        def wait_phase(phase):
            deadline=time.monotonic()+12
            while time.monotonic()<deadline:
                d=app('status')
                if d['phase']==phase:return d
                time.sleep(.1)
            raise AssertionError((phase,d))
        assert req(url.port,'/',{'Host':url.netloc},method='GET')[0]==200
        assert req(url.port,'/control',{**local,'Origin':'https://evil.example'},{'action':'status'})[0]==403
        assert req(url.port,'/control',{**local,'X-Qpeo-Local':'wrong'},{'action':'status'})[0]==403
        assert req(url.port,'/mcp',local,{'action':'status'})[0]==403
        assert app('status')['phase']=='idle'
        browse=app('browse',path='~/Projects',offset=0,for_new=True)
        assert browse['selectable'] and browse['label']=='Projects' and not browse['items'] and not (home/'Projects').exists()
        (home/'Documents').mkdir();(home/'.private').mkdir()
        home_picker=app('browse',path=str(home),offset=0,for_new=False)
        assert not home_picker['selectable'] and {'Documents'}<={x['name'] for x in home_picker['items']} and '.private' not in {x['name'] for x in home_picker['items']}
        existing=app('browse',path=str(home/'Documents'),offset=0,for_new=False)
        assert existing['selectable'] and existing['parent']==str(home)
        assert req(url.port,'/control',local,{'action':'browse','path':str(base),'offset':0,'for_new':True})[0]==400
        prepared=app('prepare',mode='new',name='first-project',parent='~/Projects',scope=64,readonly=False,share=[])
        root=home/'Projects/first-project';assert root.is_dir() and not prepared['files']
        app('start');active=wait_phase('active');port=urlsplit(json.loads(relay.read_text())['url']).port;old_key=active['key']
        remote={'Host':'qpeo-panel-test.trycloudflare.com','Authorization':'Bearer '+old_key,'Content-Type':'application/json','Accept':'application/json, text/event-stream'}
        def rpc(port,headers,method,params):
            st,h,r=req(port,'/mcp',headers,{'jsonrpc':'2.0','id':1,'method':method,'params':params})
            assert st==200,(st,r)
            if 'Mcp-Session-Id' in h:headers.update({'Mcp-Session-Id':h['Mcp-Session-Id'],'MCP-Protocol-Version':'2025-06-18'})
            else:
                sid=next((v for k,v in h.items() if k.lower()=='mcp-session-id'),None)
                if sid:headers.update({'Mcp-Session-Id':sid,'MCP-Protocol-Version':'2025-06-18'})
            return r['result']
        init={'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'offline','version':'1'}}
        rpc(port,remote,'initialize',init)
        tool=rpc(port,remote,'tools/list',{})['tools'][0]
        assert 'write' in tool['inputSchema']['properties']['ops']['items']['properties']['tool']['enum']
        files={'index.html':'<!doctype html><title>Local project</title><h1>First project</h1><script src="main.js"></script>','main.js':'document.body.dataset.ready = "yes";'}
        result=rpc(port,remote,'tools/call',{'name':'qpeo','arguments':{'ops':[{'tool':'write','args':{'path':path,'text':content}} for path,content in files.items()]}})
        assert not result['isError'],result
        assert not list(root.iterdir())
        app('stop');review=wait_phase('review');assert len(review['changes'])==2 and 'key' not in review
        assert 'First project' in app('diff',path='index.html',offset=0)['text']
        assert not list(root.iterdir())
        saved=app('apply');assert saved['result']['verified'] and saved['preview_available']
        assert all((root/p).read_text()==v for p,v in files.items()) and not (root/'.git').exists()
        preview=urlsplit(app('preview')['preview_url'])
        assert req(preview.port,preview.path,{'Host':preview.netloc},method='GET')[0]==200
        assert req(preview.port,preview.path.rsplit('/',1)[0]+'/../qpeo-universal.py',{'Host':preview.netloc},method='GET')[0]==404
        # Closing project revokes old preview and remote. Second scope gets different key.
        app('reset');app('prepare',mode='new',name='second-project',parent='~/Projects',scope=64,readonly=False,share=[])
        app('start');second=wait_phase('active');second_port=urlsplit(json.loads(relay.read_text())['url']).port
        assert second['key']!=old_key
        st,_,_=req(second_port,'/mcp',remote,{'jsonrpc':'2.0','id':2,'method':'initialize','params':init});assert st==401
        app('stop');wait_phase('review');app('discard');assert (root/'index.html').read_text()==files['index.html']
        app('exit');process.wait(timeout=12);assert process.returncode==0 and not (home/'.qpeo-local/panel-session.json').exists()
    finally:
        if process.poll() is None:
            process.send_signal(signal.SIGTERM)
            try:process.wait(timeout=20)
            except subprocess.TimeoutExpired:process.kill();process.wait()
    print(json.dumps({'local_panel':'PASS','folder_picker':True,'auth_and_origin':True,'new_project':True,'remote_create':True,'reviewed_apply':True,'static_preview':True,'project_switch_key_rotation':True,'model_turns':0}))
