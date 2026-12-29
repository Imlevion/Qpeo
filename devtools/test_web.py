import importlib.util,pathlib,tempfile,threading,time,urllib.request,json,sys,os
spec=importlib.util.spec_from_file_location('qweb',pathlib.Path('qpeo-web.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp)/'workspace';root.mkdir();(root/'game').mkdir()
 d=m.Desk(root,pathlib.Path('qpeo-universal.py'),False,[sys.executable,str(pathlib.Path('devtools/fake_codex.py').resolve())])
 s=m.make_server(d,0,'private');thread=threading.Thread(target=s.serve_forever,daemon=True);thread.start()
 url=f'http://127.0.0.1:{s.server_port}'
 def req(path,data=None,token='private',origin=None):
  h={'X-Qpeo-Token':token,'Origin':origin or url}
  if data is not None:h['Content-Type']='application/json'
  return urllib.request.urlopen(urllib.request.Request(url+path,headers=h,data=None if data is None else json.dumps(data).encode()),timeout=5)
 try:
  assert 'Qpeo' in req('/').read().decode()
  for path,data,token,origin,status in [('/state',None,'bad',None,401),('/send',{'project':'game','text':'bad'},'private','https://bad.invalid',403)]:
   try:req(path,data,token,origin)
   except urllib.error.HTTPError as ex:assert ex.code==status
   else:raise AssertionError('should reject')
  req('/send',{'project':'game','text':'Check Qpeo'})
  for _ in range(100):
   a=json.load(req('/state'))
   if not a['busy']:break
   time.sleep(.05)
  assert a['messages'][-1]['text']=='Qpeo connected!',a
  assert a['activity'][0]['name']=='qpeo.status' and a['activity'][0]['status']=='completed'
  assert a['usage']['total']['totalTokens']==123
  assert a['account']=='ChatGPT terhubung'
  assert json.load(req('/state?after='+str(a['rev'])))['unchanged']
  req('/new',{'project':'.'});assert not json.load(req('/state'))['messages']
  print('HTTP auth/origin, chat, streaming delta, tool activity, token count, reset: PASS')
 finally:s.shutdown();d.disconnect();thread.join();s.server_close()
