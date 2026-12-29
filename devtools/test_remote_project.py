"""Scoped staging, real HTTP, verified apply, conflict/rollback tests. No external network."""
import json, os, runpy, tempfile, threading
from pathlib import Path
from http.client import HTTPConnection
with tempfile.TemporaryDirectory() as tmp:
    os.environ['HOME']=tmp
    m=runpy.run_path('qpeo-universal.py')
    root=Path(tmp)/'.qpeo-local/workspace/game';root.mkdir(parents=True)
    main=root/'main.py';main.write_text('def score(a,b):\n    return a+b\n')
    sibling=root/'private.txt';sibling.write_text('not selected')
    secret=root/'config.js';secret.write_text('const api_key="sk-abcdefghijklmnopqrstuvwxyz";')
    engine=m['Engine'](root,m['BASE'],False)
    def deny(fn):
        try:fn()
        except m['Fail']:return
        raise AssertionError('Expected rejection')
    base=Path(tmp)/'staging';base.mkdir()
    deny(lambda:m['RemoteProject'](engine,['config.js'],base,True))
    base=Path(tmp)/'staging2';base.mkdir()
    project=m['RemoteProject'](engine,['main.py'],base,True)
    project.public_host='qpeo-scope-test.trycloudflare.com'
    http=m['http_server'](project.e,0,'test-key',True,False,trial=project)
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    headers={'Authorization':'Bearer test-key','Host':project.public_host,'Content-Type':'application/json','Accept':'application/json, text/event-stream'}
    def rpc(method,params=None):return {'jsonrpc':'2.0','id':1,'method':method,'params':params or {}}
    def req(msg,extra=None):
        c=HTTPConnection('127.0.0.1',http.server_port,timeout=8)
        try:
            c.request('POST','/mcp',json.dumps(msg),{**headers,**(extra or {})});r=c.getresponse();raw=r.read()
            return r.status,dict(r.getheaders()),json.loads(raw) if raw else None
        finally:c.close()
    try:
        init=rpc('initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'test','version':'1'}})
        assert req(init,{'Authorization':'Bearer wrong'})[0]==401
        st,h,r=req(init);assert st==200 and r['result']['serverInfo']['name']=='Qpeo Remote Project'
        session={'Mcp-Session-Id':h['Mcp-Session-Id'],'MCP-Protocol-Version':'2025-06-18'}
        assert [x['name'] for x in req(rpc('tools/list'),session)[2]['result']['tools']]==['qpeo']
        def call(*ops):
            st,_,r=req(rpc('tools/call',{'name':'qpeo','arguments':{'ops':list(ops)}}),session)
            assert st==200
            res=r['result'];return res,json.loads(res['content'][0]['text']) if not res['isError'] else None
        def op(name,**args):return {'tool':name,'args':args}
        r,data=call(op('tree',path='.'),op('search',query='not selected'))
        assert not r['isError'] and data['results'][0]['result']['paths']==['main.py'] and not data['results'][1]['result']['hits']
        assert call(op('read',path='private.txt'))[0]['isError']
        assert call(op('read',path='../private.txt'))[0]['isError']
        assert call(op('bash_run',script='echo fail'))[0]['isError']
        assert call(op('edit',path='main.py',sha256='0'*64,changes=[{'old':'a+b','new':'a*b'}]))[0]['isError']
        r,read=call(op('read',path='main.py',query='a+b'));sha=read['results'][0]['result']['sha256']
        assert call(op('edit',path='main.py',sha256=sha,changes=[{'old':'a+b','new':'a+b'}]))[0]['isError']
        r,edit=call(op('edit',path='main.py',sha256=sha,changes=[{'old':'a+b','new':'a*b'}]))
        assert not r['isError'] and edit['stage_only'] and not edit['applied_to_project'] and edit['results'][0]['result']['verified']
        assert 'a+b' in main.read_text() and 'a*b' in (project.e.root/'main.py').read_text()
        assert call(op('edit',path='main.py',sha256=sha,changes=[{'old':'a*b','new':'a-b'}]))[0]['isError']
    finally:http.shutdown();http.server_close();thread.join(timeout=5);project.session.stop()
    changes=project.changed()
    main.write_text('external change')
    deny(lambda:project.apply(changes));assert main.read_text()=='external change'
    main.write_text('def score(a,b):\n    return a+b\n')
    proof=project.apply(changes);assert proof['applied'] and proof['verified'] and 'a*b' in main.read_text() and sibling.read_text()=='not selected'
    backup=engine.state/'remote-project-backups'/proof['backup'];rows=json.loads((backup/'manifest.json').read_text())
    undo=m['WorkspaceSession'](engine,backup.parent);undo.last=(proof['backup'],rows)
    assert undo.undo()['undone'] and 'a+b' in main.read_text()
    base=Path(tmp)/'readonly';base.mkdir();read_only=m['RemoteProject'](engine,['main.py'],base,False)
    deny(lambda:read_only.run({'ops':[op('edit',path='main.py',sha256=sha,changes=[{'old':'a+b','new':'a*b'}])]}))
    deny(lambda:read_only.apply(changes))
    server=m['RemoteTrialServer'](read_only);server.message(init)
    tools=server.message(rpc('tools/list'))['result']['tools']
    assert 'edit' not in tools[0]['inputSchema']['properties']['ops']['items']['properties']['tool']['enum']
    print(json.dumps({'remote_project':'PASS','selected_scope':True,'stage_only':True,'verified_apply':True,'conflict_refused':True,'rollback':True,'read_only':True,'actual_claude_project':'UNVERIFIED','model_turns':0}))
