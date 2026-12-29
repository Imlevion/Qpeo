import json,sys,time
def send(v):print(json.dumps(v),flush=True)
for line in sys.stdin:
 m=json.loads(line);method=m.get('method');i=m.get('id')
 if method=='initialize':send({'id':i,'result':{'userAgent':'test'}})
 elif method=='account/read':send({'id':i,'result':{'account':{'type':'chatgpt','planType':'test'},'requiresOpenaiAuth':False}})
 elif method=='model/list':send({'id':i,'result':{'data':[{'model':'test','displayName':'Test model','isDefault':True,'supportedReasoningEfforts':[{'reasoningEffort':'low'},{'reasoningEffort':'medium'}]}]}})
 elif method=='thread/start':send({'id':i,'result':{'thread':{'id':'thread1'},'model':'test'}})
 elif method=='turn/start':
  assert m['params'].get('effort')=='low',m
  send({'id':i,'result':{'turn':{'id':'turn1'}}})
  send({'method':'turn/started','params':{'threadId':'thread1','turn':{'id':'turn1'}}})
  send({'method':'item/started','params':{'threadId':'thread1','item':{'id':'tool1','type':'mcpToolCall','server':'qpeo','tool':'status'}}})
  send({'method':'item/completed','params':{'threadId':'thread1','item':{'id':'tool1','type':'mcpToolCall','server':'qpeo','tool':'status','status':'completed'}}})
  send({'method':'item/agentMessage/delta','params':{'threadId':'thread1','itemId':'a1','delta':'Qpeo connected'}})
  send({'method':'item/completed','params':{'threadId':'thread1','item':{'id':'a1','type':'agentMessage','text':'Qpeo connected!'}}})
  send({'method':'thread/tokenUsage/updated','params':{'threadId':'thread1','tokenUsage':{'total':{'totalTokens':123,'cachedInputTokens':42},'last':{'totalTokens':123}}}})
  send({'method':'turn/completed','params':{'threadId':'thread1','turn':{'id':'turn1','status':'completed'}}})
 elif method=='turn/interrupt':send({'id':i,'result':{}})
