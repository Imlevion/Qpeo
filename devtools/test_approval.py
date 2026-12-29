import importlib.util,pathlib,tempfile,threading,json,urllib.request,urllib.error
p=pathlib.Path('qpeo-web.py').resolve()
s=importlib.util.spec_from_file_location('qweb',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class Fake:
 def __init__(self):self.sent=[]
 def send(self,p):self.sent.append(p)
def req(i,server='qpeo',args=None,mode='form',tool='batch',schema=None):
 return {'id':i,'method':'mcpServer/elicitation/request','params':{'threadId':'t','serverName':server,'mode':mode,'message':'Allow local tool?', 'requestedSchema':schema if schema is not None else {'type':'object','properties':{}},'_meta':{'codex_approval_kind':'mcp_tool_call','tool_name':tool,'tool_params':{'ops':[{'tool':'status','args':{}}]} if args is None else args}}}
with tempfile.TemporaryDirectory() as tmp:
 d=m.Desk(pathlib.Path(tmp),p.with_name('qpeo-universal.py'))
 f=Fake();d.rpc=f;d.thread='t';d.busy=True
 srv=m.make_server(d,0,'private');th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
 base=f'http://127.0.0.1:{srv.server_port}'
 def api(path,body=None,token='private'):
  headers={'X-Qpeo-Token':token,'Origin':base,'Content-Type':'application/json'}
  return json.load(urllib.request.urlopen(urllib.request.Request(base+path,headers=headers,data=None if body is None else json.dumps(body).encode()),timeout=5))
 try:
  d.event(f,req(11))
  assert not f.sent,'must wait for user'
  form=api('/state')['approvals'][0]
  assert form['tool']=='qpeo.batch' and json.loads(form['arguments'])['ops'][0]['tool']=='status'
  try:api('/approve',{'id':form['id'],'allow':True},'wrong-token')
  except urllib.error.HTTPError as e:assert e.code==401
  else:raise AssertionError('invalid token accepted')
  assert not f.sent
  api('/approve',{'id':form['id'],'allow':True})
  assert f.sent==[{'id':11,'result':{'action':'accept','content':{}}}]
  assert not api('/state')['approvals']
  d.event(f,req(12));form=api('/state')['approvals'][0]
  api('/approve',{'id':form['id'],'allow':False})
  assert f.sent[-1]=={'id':12,'result':{'action':'decline','content':None}}
  for req_bad in [req(13,server='other'),req(14,mode='url'),req(15,tool='bash_run'),req(16,schema={'type':'object','properties':{'password':{'type':'string'}}}),req(17,args={'text':'x'*70000})]:
   d.event(f,req_bad)
   assert f.sent[-1]['result']['action']=='decline'
   assert not api('/state')['approvals']
  d.event(f,req(18));assert api('/state')['approvals']
  d.event(f,{'method':'serverRequest/resolved','params':{'threadId':'t','requestId':18}})
  assert not api('/state')['approvals']
  print('PASS: approval shown, user grant/deny, no auto grant, token auth, other MCP/URL/forms/shell blocked, oversized args declined, resolved cleanup.')
 finally:
  srv.shutdown();srv.server_close();th.join()
