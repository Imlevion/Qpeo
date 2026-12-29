"""End-to-end trial listener with isolated fixture and real unit test execution."""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from http.client import HTTPConnection
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)/'home';home.mkdir()
    production=home/'.qpeo-local'/'workspace';production.mkdir(parents=True)
    (production/'game_rules.py').write_text('production sentinel\n')
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    origin=f'http://127.0.0.1:{port}'
    p=subprocess.Popen([sys.executable,'qpeo-universal.py','--phone-trial','--port',str(port)],env=dict(os.environ,HOME=str(home),TMPDIR=tmp),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    def req(method,path='/',body=None,headers=None):
        c=HTTPConnection('127.0.0.1',port,timeout=5)
        try:
            c.request(method,path,body,headers or {});r=c.getresponse();return r.status,r.read().decode()
        finally:c.close()
    try:
        for _ in range(80):
            try:status,html=req('GET');break
            except OSError:time.sleep(.05)
        else:raise AssertionError('Trial listener failed')
        assert status==200 and 'Uji terisolasi' in html and 'links=true' in html
        token=json.loads(re.search(r'const token=("[^"\n]+"), boot=',html).group(1))
        headers={'Origin':origin,'X-Qpeo-Session':token,'Content-Type':'application/json'}
        edit={'tool':'edit','args':{'path':'game_rules.py','changes':[{'old':'base + multiplier','new':'base * multiplier'}]}}
        read={'tool':'read','args':{'path':'game_rules.py'}}
        packet={'ops':[read,edit]}
        raw=json.dumps(packet,separators=(',',':'))
        assert req('POST','/run',raw,{'Content-Type':'application/json'})[0]==403
        for bad in ({'ops':[edit,{'tool':'bash_run','args':{'script':'echo forbidden'}}]}, {'ops':[{'tool':'write','args':{'path':'game_rules.py','text':'bad'}}]}, {'ops':[{'tool':'edit','args':{'path':'../private','changes':edit['args']['changes']}}]}):
            assert req('POST','/run',json.dumps(bad),headers)[0]==400
        # A real local edit and three actual unit tests, no inference.
        status,body=req('POST','/run',raw,headers);proof=json.loads(body)
        assert status==200 and proof['phone_trial']=='PASS',proof
        assert proof['actual_file_edit'] and proof['unit_tests']=='3/3' and proof['ops']==2
        assert proof['model_tokens'] is None and re.fullmatch('[a-f0-9]{12}',proof['challenge'])
        assert req('POST','/run',raw,headers)[0]==400 # replay denied
        assert (production/'game_rules.py').read_text()=='production sentinel\n'
        print(json.dumps({'phone_trial_fixture':'PASS','local_unit_tests':'3/3','production_unchanged':True,'replay_denied':True,'model_turns':0}))
    finally:
        p.send_signal(__import__('signal').SIGINT)
        out,err=p.communicate(timeout=10)
        assert p.returncode==0,(out,err)
        assert not list(Path(tmp).glob('qpeo-phone-trial-*')), 'Temporary fixture leaked'
