"""Authenticated Streamable HTTP fixture test and simulated tunnel lifecycle; no external network."""
import json,os,re,signal,socket,subprocess,sys,tempfile,time
from pathlib import Path
from http.client import HTTPConnection
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp);home=base/'home';home.mkdir();private=home/'.qpeo-local/workspace/private.txt';private.parent.mkdir(parents=True);private.write_text('private sentinel')
    fake=base/'cloudflared'
    fake.write_text('#!'+sys.executable+'\nimport os,sys,time\nif "--version" in sys.argv: print("cloudflared version 2026.10.2"); sys.exit(0)\nprint("https://qpeo-fixture-test.trycloudflare.com",flush=True)\nopen(os.environ["FAKE_PID"],"w").write(str(os.getpid()))\nwhile True: time.sleep(.2)\n');fake.chmod(0o700)
    env=dict(os.environ,HOME=str(home),TMPDIR=tmp,PATH=str(base)+os.pathsep+os.environ['PATH'],FAKE_PID=str(base/'fake.pid'))
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    p=subprocess.Popen([sys.executable,'qpeo-universal.py','--remote-trial','--port',str(port)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        lines=[]
        # The outer check runner imposes a hard timeout.
        for _ in range(6):
            line=p.stdout.readline()
            if not line:raise AssertionError('Failed to start')
            lines.append(line)
            if 'expires within' in line:break
        startup=''.join(lines)
        assert 'https://qpeo-fixture-test.trycloudflare.com/mcp' in startup,startup
        token=re.search(r'Local access key \(private\): ([\w-]+)',startup).group(1)
        headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','Accept':'application/json, text/event-stream','Host':'qpeo-fixture-test.trycloudflare.com'}
        def request(msg,extra=None,auth=True,path='/mcp',method='POST'):
            h={**headers,**(extra or {})}
            if not auth:h.pop('Authorization',None)
            c=HTTPConnection('127.0.0.1',port,timeout=5)
            try:
                body=json.dumps(msg).encode() if msg is not None else None
                c.request(method,path,body,h);r=c.getresponse();raw=r.read();return r.status,dict(r.getheaders()),json.loads(raw) if raw else None
            finally:c.close()
        def rpc(method,params=None,i=1):return {'jsonrpc':'2.0','id':i,'method':method,'params':params or {}}
        init=rpc('initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'fixture','version':'1'}})
        assert request(init,auth=False)[0]==401
        assert request(init,{'Authorization':'Bearer wrong'})[0]==401
        assert request(init,{'Host':'unrelated.example'})[0]==403
        assert request(init,{'Origin':'https://evil.example'})[0]==403
        assert request(init,path='/')[0]==404
        st,h,r=request(init);assert st==200 and r['result']['serverInfo']['name']=='Qpeo Remote Trial'
        session={'Mcp-Session-Id':h['Mcp-Session-Id'],'MCP-Protocol-Version':'2025-06-18'}
        assert request({'jsonrpc':'2.0','method':'notifications/initialized'},session)[0]==202
        assert request(None,session,method='GET')[0]==405
        assert [x['name'] for x in request(rpc('tools/list'),session)[2]['result']['tools']]==['qpeo']
        meta={'io.modelcontextprotocol/protocolVersion':'2026-07-28','io.modelcontextprotocol/clientCapabilities':{}}
        modern={'MCP-Protocol-Version':'2026-07-28','Mcp-Method':'server/discover'}
        st,_,r=request(rpc('server/discover',{'_meta':meta}),modern)
        assert st==200 and 'fixture' in r['result']['instructions'] and r['result']['_meta']['io.modelcontextprotocol/serverInfo']['name']=='Qpeo Remote Trial'
        st,_,r=request(rpc('tools/list',{'_meta':meta}),{**modern,'Mcp-Method':'tools/list'})
        assert st==200 and [x['name'] for x in r['result']['tools']]==['qpeo']
        def call(ops,name='qpeo'):
            st,_,r=request(rpc('tools/call',{'name':name,'arguments':{'ops':ops}}),session)
            assert st==200;return r['result']
        def op(name,**args):return {'tool':name,'args':args}
        assert call([op('read',path='../private.txt')])['isError']
        assert call([op('bash_run',script='echo bad')])['isError']
        assert call([op('read',path='game_rules.py')],name='read')['isError']
        assert call([op('edit',path='game_rules.py',sha256='0'*64,changes=[{'old':'base + multiplier','new':'base * multiplier'}])])['isError']
        read=call([op('read',path='game_rules.py',query='base + multiplier')]);assert not read['isError']
        data=json.loads(read['content'][0]['text']);row=data['results'][0]['result'];assert 'base + multiplier' in row['text']
        edit=lambda new:op('edit',path='game_rules.py',sha256=row['sha256'],changes=[{'old':'base + multiplier','new':new}])
        assert call([edit('base + multiplier')])['isError'];assert call([edit('999')])['isError']
        result=call([edit('base * multiplier')]);assert not result['isError'],result
        proof=json.loads(result['content'][0]['text']);assert proof['remote_trial']=='PASS' and proof['unit_tests']=='3/3' and proof['actual_file_edit'] and proof['verified'] and proof['challenge']==data['challenge'] and proof['tool_calls']==2
        assert call([edit('base * multiplier')])['isError']
        assert private.read_text()=='private sentinel'
        print(json.dumps({'remote_trial':'PASS','auth':True,'scoped':True,'verified_edit':True,'tests':'3/3','fake_tunnel':True,'real_claude':'UNVERIFIED','model_turns':0}))
    finally:
        p.send_signal(signal.SIGINT);out,err=p.communicate(timeout=10);assert p.returncode==0,(out,err)
        pid=int((base/'fake.pid').read_text())
        try:os.kill(pid,0)
        except ProcessLookupError:pass
        else:raise AssertionError('Tunnel child still running')
        assert not list(base.glob('qpeo-remote-trial-*'))
