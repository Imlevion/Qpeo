"""Exercise the persistent command against a real project and simulated relay."""
import json, os, re, shutil, signal, socket, subprocess, sys, tempfile, time
from pathlib import Path
from http.client import HTTPConnection

with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp);home=base/'home';root=base/'plain-folder'
    root.mkdir(parents=True)
    (root/'js').mkdir(); main=root/'js/render.js';main.write_text("const label = 'COMBO';\n")
    (root/'index.html').write_text('<p>Game</p>')
    (root/'.env').write_text('PRIVATE=not-shared')
    (root/'config.js').write_text('const api_key="sk-abcdefghijklmnopqrstuvwxyz";')
    other=root.parent/'another';other.mkdir();(other/'other.js').write_text('not shared')
    launcher=base/'qpeo-chat';shutil.copyfile('qpeo-universal.py',launcher)
    fake=base/'cloudflared'
    fake.write_text('#!'+sys.executable+'\nimport sys,time\nif "--version" in sys.argv: print("cloudflared version 2026.10.2"); sys.exit(0)\nprint("https://qpeo-chat-test.trycloudflare.com",flush=True)\nwhile True: time.sleep(.2)\n')
    fake.chmod(0o700)
    env=dict(os.environ,HOME=str(home),TMPDIR=tmp,PATH=str(base)+os.pathsep+os.environ['PATH'])
    assert subprocess.check_output([sys.executable,str(launcher),'--version'],env=env,text=True).strip()=='0.11.0'
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    cancelled=subprocess.run([sys.executable,str(launcher),'--port',str(port)],cwd=root,env=env,input='NO\n',text=True,capture_output=True,timeout=8)
    assert cancelled.returncode==0 and 'Cancelled; no tunnel opened' in cancelled.stdout and 'config.js' not in cancelled.stdout
    p=subprocess.Popen([sys.executable,str(launcher),'--port',str(port)],cwd=root,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        p.stdin.write('SHARE\n');p.stdin.flush()
        output=''
        while 'Ctrl+C closes tunnel' not in output:
            line=p.stdout.readline()
            assert line,output
            output+=line
        assert 'index.html, js/render.js' in output and 'config.js' not in output and '.env' not in output
        token=re.search(r'Local access key \(private\): ([\w-]+)',output).group(1)
        headers={'Authorization':'Bearer '+token,'Host':'qpeo-chat-test.trycloudflare.com','Content-Type':'application/json','Accept':'application/json, text/event-stream'}
        def call(method,params):
            conn=HTTPConnection('127.0.0.1',port,timeout=5)
            try:
                conn.request('POST','/mcp',json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}),headers)
                r=conn.getresponse();data=json.loads(r.read());assert r.status==200,data
                if r.getheader('Mcp-Session-Id'):headers['Mcp-Session-Id']=r.getheader('Mcp-Session-Id');headers['MCP-Protocol-Version']='2025-06-18'
                return data['result']
            finally:conn.close()
        call('initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'offline','version':'1'}})
        def tool(name,**args):
            r=call('tools/call',{'name':'qpeo','arguments':{'ops':[{'tool':name,'args':args}]}})
            assert not r['isError'],r
            return json.loads(r['content'][0]['text'])
        read=tool('read',path='js/render.js',query='COMBO')
        sha=read['results'][0]['result']['sha256']
        edited=tool('edit',path='js/render.js',sha256=sha,changes=[{'old':'COMBO','new':'STREAK'}])
        assert edited['stage_only'] and edited['results'][0]['result']['verified'] and 'COMBO' in main.read_text()
        created=tool('write',path='docs/new.md',text='New project file\n'+'x'*18000)
        assert created['results'][0]['result']['verified'] and not (root/'docs/new.md').exists()
        p.send_signal(signal.SIGTERM)
        out,err=p.communicate('APPLY\n',timeout=12)
        assert p.returncode==0,(out,err)
        assert 'Tunnel and remote access stopped' in out and '"applied":true' in out and 'STREAK' in main.read_text() and (root/'docs/new.md').stat().st_size>16000 and 'not shared' in (other/'other.js').read_text(),out
    finally:
        if p.poll() is None:p.kill();p.wait()
    backup=re.search(r'"backup":"([0-9a-f]{12})"',out).group(1)
    rolled=subprocess.run([sys.executable,str(launcher),'--remote-rollback',backup],cwd=root,env=env,input='RESTORE\n',text=True,capture_output=True,timeout=12)
    assert rolled.returncode==0 and not (root/'docs/new.md').exists() and 'COMBO' in main.read_text(),rolled.stderr
    # The actual current subfolder is the scope, not its parent.
    narrow=subprocess.run([sys.executable,str(launcher),'--port',str(port)],cwd=root/'js',env=env,input='NO\n',text=True,capture_output=True,timeout=8)
    assert narrow.returncode==0 and 'render.js' in narrow.stdout and 'index.html' not in narrow.stdout
    explicit=subprocess.run([sys.executable,str(launcher),'--workspace',str(root),'--port',str(port)],cwd=home,env=env,input='NO\n',text=True,capture_output=True,timeout=8)
    assert explicit.returncode==0 and 'index.html, js/render.js' in explicit.stdout
    broad=subprocess.run([sys.executable,str(launcher),'--chat'],cwd=home,env=env,input='NO\n',text=True,capture_output=True,timeout=8)
    assert broad.returncode!=0 and 'HOME' in broad.stderr
    trial=home/'.qpeo-local/workspace/echo-drift';trial.mkdir(parents=True);(trial/'index.html').write_text('fixture')
    extras=trial/'unknown.txt';extras.write_text('keep')
    cleanup=lambda answer:subprocess.run([sys.executable,str(launcher),'--cleanup-trial'],env=env,input=answer,text=True,capture_output=True,timeout=8)
    assert cleanup('DELETE\n').returncode!=0 and extras.exists()
    extras.unlink()
    assert cleanup('NO\n').returncode==0 and trial.exists()
    assert cleanup('DELETE\n').returncode==0 and not trial.exists() and main.exists()
    assert not (root/'.git').exists()
    print(json.dumps({'ordinary_folder':True,'exact_scope':True,'cleanup_trial':True,'no_git':True,'chat_launcher':'PASS','persistent_command':True,'current_project':True,'scope_review':True,'cancel_no_tunnel':True,'staged_apply':True,'model_turns':0}))
