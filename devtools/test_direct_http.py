"""Direct Streamable HTTP integration, real loopback sockets; no Codex/model."""
import importlib.util
import tempfile
import threading
import json
from pathlib import Path
from http.client import HTTPConnection

spec=importlib.util.spec_from_file_location("qpeo",Path("qpeo-universal.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)/"work";root.mkdir();base=Path(tmp)/"state"
    (root/"input.txt").write_text("hello direct Qpeo")
    (root/"large.txt").write_text("x"*100+"\n"*1 + ("abc "*44+"\n")*80)
    sizes={}
    for compact in (False,True):
        e=m.Engine(root,base,False);token=m.http_token(e)
        http=m.http_server(e,0,token,False,compact)
        t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
        headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Accept":"application/json"}
        def call(method,params=None,extra=None,auth=True):
            h=dict(headers);h.update(extra or {})
            if not auth:h.pop("Authorization",None)
            c=HTTPConnection("127.0.0.1",http.server_port,timeout=5)
            try:
                c.request("POST","/mcp",json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params or {}}),h)
                r=c.getresponse();return r.status,dict(r.getheaders()),json.loads(r.read())
            finally:c.close()
        try:
            init={"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"direct-http-fixture","version":"1"}}
            assert call("initialize",init,auth=False)[0]==401
            assert call("initialize",init,{"Origin":"https://evil.invalid"})[0]==403
            st,h,_=call("initialize",init);assert st==200
            headers.update({"Mcp-Session-Id":h["Mcp-Session-Id"],"MCP-Protocol-Version":"2025-06-18"})
            st,_,body=call("tools/list");tools=body["result"]["tools"];sizes[str(compact)]={"tools":len(tools),"catalog_bytes":len(m.compact(tools).encode())}
            if not compact:continue
            assert len(tools)==1 and tools[0]["name"]=="qpeo"
            def invoke(ops,budget=1200):
                _,_,r=call("tools/call",{"name":"qpeo","arguments":{"ops":ops,"budget_bytes":budget}})
                return r["result"]
            r=invoke([{"tool":"read","args":{"path":"input.txt"}},{"tool":"status","args":{}}])
            assert not r["isError"],r
            assert json.loads(r["content"][0]["text"])["results"][0]["result"]["text"]=="hello direct Qpeo"
            r=invoke([{"tool":"read","args":{"path":"large.txt","lines":80}}])
            assert len(r["content"][0]["text"].encode())<=1200 and r["isError"] and json.loads(r["content"][0]["text"])["results"][0]["result_omitted"]
            assert invoke([{"tool":"write","args":{"path":"bad.txt","text":"bad"}}])["isError"]
            assert not (root/"bad.txt").exists()
            assert invoke([{"tool":"read","args":{"path":"../private.txt"}}])["isError"]
            _,_,r=call("tools/call",{"name":"read","arguments":{"path":"input.txt"}})
            assert r["result"]["isError"]
            # Modern stateless requests do not use the legacy session.
            headers.pop("Mcp-Session-Id",None)
            headers["MCP-Protocol-Version"]=m.MODERN_PROTOCOL
            meta={"io.modelcontextprotocol/protocolVersion":m.MODERN_PROTOCOL,"io.modelcontextprotocol/clientCapabilities":{}}
            st,_,r=call("tools/list",{"_meta":meta},{"Mcp-Method":"tools/list"})
            assert st==200 and [x["name"] for x in r["result"]["tools"]]==["qpeo"]
            st,_,r=call("tools/call",{"name":"qpeo","arguments":{"ops":[{"tool":"read","args":{"path":"input.txt"}}]},"_meta":meta},{"Mcp-Method":"tools/call","Mcp-Name":"qpeo"})
            assert st==200 and not r["result"]["isError"]
        finally:http.shutdown();t.join();http.server_close()
    e=m.Engine(root,base,False);e.compact_http=True
    r=m.compact_dispatch(e,{"ops":[{"tool":"write","args":{"path":"output.txt","text":"direct"}}]})
    assert not r.get("reason") and (root/"output.txt").read_text()=="direct"
    print(json.dumps({"direct_loopback":"PASS","compact_catalog":sizes,"catalog_reduction_percent":round(100*(1-sizes["True"]["catalog_bytes"]/sizes["False"]["catalog_bytes"]),1),"model_turns":0}))
