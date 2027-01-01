"""Loopback-only test adapter between the real mobile MCP dispatcher and the Android emulator."""
import base64,importlib.util,io,json,socket,sys,tempfile,time,urllib.request
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"android/app/src/main/python"))
from qpeo_local_runtime import LocalRuntime,RuntimeManager
from qpeo_external import ExternalRuntime
from qpeo_hub import Backend
spec=importlib.util.spec_from_file_location("qpeo",ROOT/"qpeo-universal.py")
q=importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
with tempfile.TemporaryDirectory() as tmp, socket.socket() as server:
    server.settimeout(40)
    server.bind(("127.0.0.1",37996))
    server.listen(1)
    Path(sys.argv[1]).touch()
    conn,_=server.accept()
    conn.settimeout(12)
    reader=conn.makefile('rb')
    root=Path(tmp)
    src=root/"src"
    src.mkdir()
    (root/"stage").mkdir()
    html="""<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{margin:0;background:#c02020}button{width:160px;height:100px}</style>
<button>Go</button><script>window.qpeoVisualState={clicked:false};
document.querySelector('button').onclick=()=>{document.body.style.background='#20c020';qpeoVisualState.clicked=true}</script>"""
    (src/"index.html").write_text(html)
    project=q.RemoteProject(q.Engine(src,root/"state",False),["index.html"],root/"stage",True)
    project.compact_mobile=project.preview_capable=True
    calls=[]
    def device(body):
        calls.append(body["op"])
        conn.sendall(json.dumps(body).encode()+b"\n")
        return json.loads(reader.readline(128000))
    def unused(_):raise AssertionError("No scripts or cloud runs")
    local=LocalRuntime(project,unused,lambda:True,q.remote_secret_guard,device)
    bridge=RuntimeManager(local,ExternalRuntime(project,unused,lambda:False,q.remote_secret_guard))
    project.runtime_bridge=bridge
    project.owner_action=lambda kind:local._text({"permission":kind})
    backend=Backend(q,project)
    try:
        headers={"Authorization":"Bearer "+backend.token,"Content-Type":"application/json","Accept":"application/json"}
        def rpc(method,params):
            req=urllib.request.Request("http://127.0.0.1:"+str(backend.http.server_port)+"/mcp",data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),headers=headers)
            with urllib.request.urlopen(req,timeout=10) as response:
                if response.headers.get("Mcp-Session-Id"):headers["Mcp-Session-Id"]=response.headers["Mcp-Session-Id"]
                return json.load(response)["result"]
        rpc("initialize",{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"1"}});headers["MCP-Protocol-Version"]="2025-06-18"
        schema=rpc("tools/list",{})["tools"][0]["inputSchema"];assert "viewport_open" in schema["properties"]["ops"]["items"]["properties"]["tool"]["enum"]
        def call(name,**args):return rpc("tools/call",{"name":"qpeo","arguments":{"ops":[{"tool":name,"args":args}]}})
        def meta(r):return json.loads(r["content"][0]["text"])
        assert meta(call("preview"))["permission"]=="local_runtime" and not calls
        bridge.enable(True)
        start=time.monotonic()
        first=call("preview")
        def pixels(result):
            assert not result["isError"] and len(result["content"])==2,meta(result)
            block=result["content"][1]
            assert block["mimeType"]=="image/jpeg"
            return Image.open(io.BytesIO(base64.b64decode(block["data"]))).getpixel((300,300))
        r,g,b=pixels(first)
        print("MCP first image",r,g,b,"elapsed",round(time.monotonic()-start,2))
        assert r>g+80 and meta(first)["origin"]=="live_viewport"
        assert meta(call("viewport_input",action="tap",x=60,y=45))["accepted"]
        for _ in range(25):
            time.sleep(.25)
            updated=call("preview")
            r,g,b=pixels(updated)
            state=meta(updated).get("state") or {}
            if g>r+80 and (state.get("project_state") or {}).get("clicked"):break
        else:raise AssertionError("Missing pixels or JS state")
        assert meta(updated)["sequence"]>meta(first)["sequence"] and calls.count("open")==1
        assert project.preview_frame is None
        assert meta(call("viewport_close"))["phase"]=="closed"
        print("MCP to Android WebView automatic open, JPEG, input, JS state, reuse and close: PASS")
    finally:
        backend.close()
        conn.sendall(b"done\n")
        reader.close()
        conn.close()
