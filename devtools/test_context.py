import importlib.util,pathlib,tempfile,os,json,subprocess,sys,threading,time,urllib.request
base=pathlib.Path('.').resolve()
def load(name,p):s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
e=load('eng',base/'qpeo-universal.py');w=load('web',base/'qpeo-web.py')
with tempfile.TemporaryDirectory() as temp:
 d=pathlib.Path(temp);root=d/'work';root.mkdir();game=root/'game';game.mkdir();(root/'other').mkdir()
 gamefile=game/'combo.js';gamefile.write_text('// irrelevant filler\n'*500+'function comboMultiplier(score) { return score * 2; }\n')
 (game/'physics.js').write_text('// collision filler\n'*500+'function collision() {}\n')
 (game/'.env').write_text('comboMultiplier=SECRET_VALUE');(game/'credentials.json').write_text('comboMultiplier SECRET_VALUE')
 (game/'auth.js').write_text('const password = "comboMultiplier SECRET_VALUE"\n')
 (game/'node_modules').mkdir();(game/'node_modules'/'x.js').write_text('comboMultiplier')
 eng=e.Engine(game,d/'state');x=eng.context('combo multiplier',mode='focus',budget_bytes=1200)
 assert x['files'][0]['path']=='combo.js',x
 assert 'comboMultiplier' in json.dumps(x['files'][0]['matches'])
 assert 'SECRET_VALUE' not in json.dumps(x)
 assert len(e.compact(x).encode())<=1200
 assert eng.context('combo multiplier',mode='focus',budget_bytes=1200,if_context=x['context_id'])['unchanged']
 gamefile.write_text(gamefile.read_text().replace('score * 2','score * 3'))
 assert not eng.context('combo multiplier',mode='focus',budget_bytes=1200,if_context=x['context_id']).get('unchanged')
 print('Fixture source bytes',gamefile.stat().st_size,'context response bytes',len(e.compact(x).encode()),'top path',x['files'][0]['path'])
 # Fake Codex logs exact user input, then completes. No model calls.
 fake=d/'fake.py';capture=d/'captured.jsonl'
 fake.write_text('''import sys,json
for line in sys.stdin:
 x=json.loads(line)
 if 'id' not in x:continue
 p=x.get('params',{});m=x['method']
 if m=='initialize':r={}
 elif m=='account/read':r={'account':{'type':'chatgpt'}}
 elif m=='model/list':r={'data':[{'model':'gpt-test','isDefault':True,'supportedReasoningEfforts':[{'reasoningEffort':'low'}]}]}
 elif m=='thread/start':r={'thread':{'id':'t'},'model':'gpt-test'}
 elif m=='turn/start':
  with open(sys.argv[1],'a') as f:f.write(json.dumps(p)+'\\n')
  r={'turn':{'id':'u'}}
 else:r={}
 print(json.dumps({'id':x['id'],'result':r}),flush=True)
 if m=='turn/start':print(json.dumps({'method':'turn/completed','params':{'turn':{'status':'completed'}}}),flush=True)
''')
 wd=w.Desk(root,base/'qpeo-universal.py',command=[sys.executable,str(fake),str(capture)]);wd.note_root=d/'notes'
 srv=w.make_server(wd,0,'private');th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
 url=f'http://127.0.0.1:{srv.server_port}'
 def api(path,body=None):
  return json.load(urllib.request.urlopen(urllib.request.Request(url+path,headers={'X-Qpeo-Token':'private','Origin':url,'Content-Type':'application/json'},data=None if body is None else json.dumps(body).encode()),timeout=8))
 def done():
  for _ in range(100):
   state=api('/state')
   if not state['busy']:return state
   time.sleep(.03)
  raise AssertionError('busy')
 try:
  api('/note',{'project':'game','note':'Keep combo at 3'})
  assert api('/note?project=game')['note']=='Keep combo at 3' and api('/note?project=other')['note']==''
  prev=api('/context',{'project':'game','text':'combo multiplier','budget':1200})
  assert prev['bytes']<=1200 and not wd.rpc and not capture.exists()
  try:api('/send',{'project':'game','text':'different prompt','preview_id':prev['id']})
  except urllib.error.HTTPError as ex:assert ex.code==400
  else:raise AssertionError('stale accepted')
  api('/send',{'project':'game','text':'combo multiplier','preview_id':prev['id']});state=done()
  assert state['local_context_bytes']==prev['bytes'] and state['local_note_bytes']>0,state
  api('/send',{'project':'game','text':'next'});state=done()
  sent=[q['input'][0]['text'] for q in map(json.loads,capture.read_text().splitlines())]
  assert 'Keep combo at 3' in sent[0] and 'comboMultiplier' in sent[0] and sent[1]=='next',sent
  api('/new',{'project':'game'});api('/send',{'project':'game','text':'new thread'});done()
  assert 'Keep combo at 3' in json.loads(capture.read_text().splitlines()[-1])['input'][0]['text']
  api('/note',{'project':'game','note':''});assert api('/note?project=game')['note']==''
  print('PASS context ranking/budget/hash invalidation, local preview zero model, per-project note persistence, attach only once, stale preview rejection.')
 finally:srv.shutdown();srv.server_close();wd.disconnect();th.join()
