"""Real scoped workspace HTTP: read grant, edit grant, backups and guarded undo."""
import os,json,re,socket,subprocess,sys,tempfile,time,signal
from pathlib import Path
from http.client import HTTPConnection
with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)/'home';project=home/'.qpeo-local/workspace/game';sibling=project.parent/'other';project.mkdir(parents=True);sibling.mkdir();(sibling/'private.txt').write_text('sibling')
    src=project/'game.py';src.write_text('def score(a,b):\n    return a+b\n');(project/'.private').write_text('hidden');(project/'.secret_dir').mkdir();(project/'.secret_dir'/'x.txt').write_text('hidden nested')
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    origin=f'http://127.0.0.1:{port}'
    p=subprocess.Popen([sys.executable,'qpeo-universal.py','--webmcp-workspace','--workspace',str(project),'--port',str(port)],env=dict(os.environ,HOME=str(home),TMPDIR=tmp),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    def req(path='/',body=None,headers=None):
        c=HTTPConnection('127.0.0.1',port,timeout=5)
        try:
            c.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),headers or {});r=c.getresponse();return r.status,r.read().decode()
        finally:c.close()
    try:
        for _ in range(80):
            try:status,html=req();break
            except OSError:time.sleep(.05)
        else:raise AssertionError('Server not started')
        assert status==200 and 'Qpeo Local Workspace' in html
        token=json.loads(re.search(r'const token=("[^"\n]+"),project=',html).group(1));h={'Origin':origin,'X-Qpeo-Session':token,'Content-Type':'application/json'}
        def call(path,body):status,text=req(path,body,h);return status,json.loads(text)
        def tool(*ops):return call('/tool',{'ops':list(ops)})
        def op(name,**args):return {'tool':name,'args':args}
        edit=op('edit',path='game.py',changes=[{'old':'a+b','new':'a*b'}]);read=op('read',path='game.py')
        assert req('/arm',{'write':True})[0]==403
        assert req('/arm',{'write':True},{**h,'Origin':'https://evil.invalid'})[0]==403
        assert tool(read)[1]['expired']
        assert call('/arm',{'write':False})[1]['armed']
        assert tool(read)[1]['results'][0]['result']['text'].rstrip().endswith('a+b')
        st,data=tool(op('tree',path='.',depth=3));assert st==200 and '.private' not in str(data) and '.secret_dir' not in str(data)
        assert tool(op('tree',path='game'))[1]['results'][0]['result']['paths']==['game.py']
        st,batch=tool(op('tree',path='.'),op('search',path='game',query='score'));assert st==200 and len(batch['results'])==2 and batch['results'][1]['result']['hits']
        assert tool(edit)[0]==400 and 'a+b' in src.read_text()
        assert call('/arm',{'write':True})[1]['write']
        assert tool(edit,op('bash_run',script='echo bad'))[0]==400
        assert tool(op('read',path='../other/private.txt'))[0]==400
        assert tool(op('read',path='.private'))[0]==400
        assert tool(op('edit',path='game.py',changes=[{'old':'a+b','new':'('}]))[0]==400
        assert tool(op('write',path='new.py',text='bad'))[0]==400
        assert 'a+b' in src.read_text()
        st,data=tool(edit);assert st==200 and data['backup'] and 'a*b' in src.read_text()
        backups=list((home/'.qpeo-local/universal-state').glob('*/webmcp-backups/*/manifest.json'));assert len(backups)==1 and (backups[0].parent/'0').read_text().endswith('a+b\n')
        assert call('/undo',{})[1]['undone'] and 'a+b' in src.read_text()
        assert tool(read)[1]['expired']
        call('/arm',{'write':True});assert tool(edit)[1]['backup'];src.write_text('changed externally\n')
        assert call('/undo',{})[0]==400 and src.read_text()=='changed externally\n'
        assert call('/stop',{})[1]['stopped'] and tool(read)[1]['expired']
        assert (sibling/'private.txt').read_text()=='sibling'
        print(json.dumps({'webmcp_workspace':'PASS','read_only':True,'scoped_edit':True,'backup':True,'undo':True,'conflict_protection':True,'actual_browser':'UNVERIFIED','model_turns':0}))
    finally:
        p.send_signal(signal.SIGINT);out,err=p.communicate(timeout=10);assert p.returncode==0,(out,err)
        logs=[json.loads(line) for line in out.splitlines() if line.startswith('{')]
        assert any(x.get('webmcp')=='received' for x in logs)
        assert any(x.get('webmcp')=='response_ready' and x.get('result_bytes',0)>0 for x in logs)
        assert any(x.get('webmcp')=='rejected' for x in logs)
        assert 'a+b' not in out and 'a*b' not in out
