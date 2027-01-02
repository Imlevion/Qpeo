"""Real HTTP roundtrip through the companion, plus installed engine probes. No Android APK."""
import importlib.util,json,os,shutil,socket,subprocess,sys,tempfile,threading,time,hmac,hashlib,secrets
from pathlib import Path
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"android/app/src/main/python"))
from qpeo_native import NativeBridge,PORT
from qpeo_artifacts import ArtifactVault
from qpeo_assets import AssetResolver
from qpeo_local_runtime import LocalRuntime,RuntimeManager
from qpeo_external import ExternalRuntime
from qpeo_android import _runtime_viewer_frame
spec=importlib.util.spec_from_file_location("qpeo",ROOT/"qpeo-universal.py");q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
def refused(fn):
    try:fn()
    except ValueError:return
    raise AssertionError("Expected refusal")
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);src=root/"src";src.mkdir();(src/"main.py").write_text("print('hello')\n")
    (src/"input.csv").write_text("x,y\n1,42\n");cache=root/"cache";cache.mkdir();stage=root/"stage";stage.mkdir()
    command=json.loads(os.environ["QPEO_COMPANION_COMMAND"]) if os.environ.get("QPEO_COMPANION_COMMAND") else [sys.executable,str(ROOT/"runtime/companion.py"),"--root",str(root/"runner"),"--stop-on-stdin"]
    runner=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
    http=None;http_thread=None
    try:
        line=runner.stdout.readline().strip();assert line.startswith("Qpeo local companion pairing key: "), "Companion did not start: "+runner.stderr.read()[:2000]
        key=line.split(": ",1)[1];assert len(key)==43
        assert "127.0.0.1" in runner.stdout.readline()
        alias=root/"android-cache";alias.symlink_to(cache,target_is_directory=True)
        native=NativeBridge(lambda:key,alias);caps=native.capabilities();assert caps["execution"]
        if os.environ.get("QPEO_COMPANION_COMMAND"):
            assert caps["installed"]["blender"] and caps["installed"]["godot3-server"],caps
        from qpeo_native import CompanionRejected
        try:NativeBridge(lambda:"A"*43,cache).capabilities()
        except CompanionRejected as exc:assert exc.status==403 and exc.code=="runtime_auth"
        else:raise AssertionError("Invalid key accepted")
        from unittest.mock import patch
        with patch.object(native,"_send",side_effect=[CompanionRejected(429),{"pending":True}]) as busy:
            assert native.send("poll")["pending"] and busy.call_count==2
        with patch.object(native,"_send",side_effect=CompanionRejected(429)) as busy:
            refused(lambda:native.send("start"))
            assert busy.call_count==1
        # A valid authenticated request must not be accepted twice, even
        # with the larger bounded replay cache used for streaming assets.
        nonce=secrets.token_hex(16);stamp=str(int(time.time()));body=b'{"op":"capabilities"}'
        proof=hmac.new(key.encode(),(stamp+"."+nonce+".").encode()+body,hashlib.sha256).hexdigest()
        def replay_request():
            conn=HTTPConnection("127.0.0.1",PORT,timeout=10)
            try:
                conn.request("POST","/v1",body,{"X-Qpeo-Nonce":nonce,"X-Qpeo-Time":stamp,"X-Qpeo-Proof":proof})
                res=conn.getresponse();res.read();return res.status
            finally:conn.close()
        assert replay_request()==200 and replay_request()==403
        project=q.RemoteProject(q.Engine(src,root/"state",False),["main.py"],stage,True)
        vault=ArtifactVault(stage/"vault",cache);assets=AssetResolver(src,cache=alias,vault=vault)
        def no_cloud(_):raise AssertionError("No implicit cloud or WASM")
        local=LocalRuntime(project,no_cloud,lambda:True,q.remote_secret_guard,None,assets,vault,native)
        # Close JavaScript/Python mock is swallowed; native only starts on explicit consent.
        bridge=RuntimeManager(local,ExternalRuntime(project,no_cloud,lambda:False,q.remote_secret_guard))
        def call(n,**a):return json.loads(bridge.operation(n,a)["content"][0]["text"])
        def wait(r,timeout=90):
            end=time.monotonic()+timeout
            while time.monotonic()<end:
                p=call("runtime_poll",job=r["job"])
                if p["status"]!="pending":return p
                time.sleep(.1)
            raise AssertionError("Job timeout")
        bridge.enable(True);refused(lambda:call("runtime_run",engine="native",script="echo hello"))
        bridge.enable(True,"native")
        slow=call("runtime_run",engine="native",script="sleep 50",outputs=["slow.txt"])
        assert slow["parallel_slots"]==2
        refused(lambda:call("runtime_run",engine="native",script="true",outputs=["slow.txt"]))
        # A queued job does not consume a running slot until admitted.
        deadline=time.monotonic()+5
        while call("runtime_status")["active_jobs"][0]["phase"]=="queued":
            assert time.monotonic()<deadline,"Slow job never entered its slot"
            time.sleep(.01)
        local.resources=lambda:dict(low=True,available=3000,cores=8)
        refused(lambda:call("runtime_run",engine="native",script="true"))
        local.resources=lambda:dict(low=False,available=1800,cores=8)
        fast=call("runtime_run",engine="native",script="echo fast")
        assert fast["parallel_slots"]==0 and wait(fast)["exit_code"]==0
        assert [j["job"] for j in call("runtime_status")["active_jobs"]]==[slow["job"]]
        call("runtime_cancel",job=slow["job"])
        assert wait(slow)["status"]=="cancelled"
        local.resources=None
        print("Parallel native jobs, low memory, output reservation and cancellation: PASS",flush=True)
        project.compact_mobile=True
        longjob=call("runtime_run",engine="native",script="""python3 -c 'print("HEAD"+"abcd"*30000+"ERROR: sentinel")'; exit 7""")
        report=wait(longjob)
        assert report["exit_code"]==7 and "ERROR: sentinel" in report["output"] and len(json.dumps(report))<20480,report
        assert report["output_chars"]==120020,report
        cursor=0;full=[]
        while cursor is not None:
            page=call("runtime_poll",job=longjob["job"],offset=cursor,output_chars=12000)
            full.append(page["output"]);cursor=page["next_offset"]
        assert "".join(full)=="HEAD"+"abcd"*30000+"ERROR: sentinel\n"
        print("Real Linux 120020-character failed job, tail and exact local log reconstruction: PASS",flush=True)
        local.journal=stage/"stress-receipts.json"
        def launch(script,**options):
            return call("runtime_run",engine="native",script=script,**options)["job"]
        def poll(job,wait_ms=8000):
            result=bridge.operation("runtime_poll",dict(job=job,wait_ms=wait_ms))
            assert not result["isError"],result
            return json.loads(result["content"][0]["text"])
        snap=call("env_snapshot")
        print("Native snapshot",snap,flush=True)
        if os.environ.get("QPEO_EXPECT_OIDN"):assert snap["oidn_cpu_cli"],snap
        assert snap["arch"] and snap["disk_free_bytes"] and "oidn_native" in snap
        assert call("env_snapshot")["python"]==snap["python"]
        a=launch('echo "Fra:1"; sleep 2; echo ok > "$QPEO_OUTPUT_DIR/r.txt"',seconds=0,workload="heavy",outputs=["r.txt"],frame_total=150)
        b=launch('cat artifacts/r.txt > "$QPEO_OUTPUT_DIR/m.txt"',seconds=3600,depends_on=a,outputs=["m.txt"])
        c=launch('grep ok artifacts/m.txt',depends_on=b)
        d=launch('exit 7',workload="heavy")
        assert poll(d,20)["phase"]=="queued"
        assert poll(launch("echo light"))["exit_code"]==0
        assert poll(c)["exit_code"]==0
        assert poll(d)["exit_code"]==7
        assert poll(a)["frame_progress"]=="1/150" and poll(a)["timeout_s"]==0
        assert poll(launch("exit 0",depends_on=d))["status"]=="skipped"
        killed=poll(launch("echo partial | grep partial; kill -9 $$"))
        assert killed["kill_reason"]=="SIGKILL_unknown" and "partial" in killed["output"],killed
        reopened=LocalRuntime(project,no_cloud,lambda:True,q.remote_secret_guard,None,assets,vault,native,journal=local.journal)
        assert all(j in reopened.jobs for j in (a,b,c,d))
        assert json.loads(reopened.jobs[b]["result"]["content"][0]["text"])["artifacts"][0]["bytes"]==3
        local.journal=None
        print("Heavy queue, dependencies, zero timeout, signal, nonzero exit and receipts: PASS",flush=True)
        project.compact_mobile=False
        # Real provider-facing Streamable HTTP endpoint; no provider account or
        # inference is invoked. Verify actual catalog and typed image responses.
        project.runtime_bridge=bridge
        access=q.http_token(project.e)
        http=q.http_server(project.e,0,access,True,False,trial=project)
        http_thread=threading.Thread(target=http.serve_forever,daemon=True);http_thread.start()
        headers={"Authorization":"Bearer "+access,"Content-Type":"application/json","Accept":"application/json"}
        def rpc(method,params=None):
            c=HTTPConnection("127.0.0.1",http.server_port,timeout=40)
            try:
                c.request("POST","/mcp",json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params or {}}),headers)
                r=c.getresponse();assert r.status==200,r.status;return dict(r.getheaders()),json.loads(r.read())["result"]
            finally:c.close()
        h,_=rpc("initialize",{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"qpeo-native-provider-fixture","version":"1"}})
        headers.update({"Mcp-Session-Id":h["Mcp-Session-Id"],"MCP-Protocol-Version":"2025-06-18"})
        _,catalog=rpc("tools/list")
        props=catalog["tools"][0]["inputSchema"]["properties"]["ops"]["items"]["properties"]
        assert "native" in props["args"]["properties"]["engine"]["enum"]
        assert all(v in props["args"]["properties"] for v in ("count","interval_ms","script","assets","outputs"))
        def remote(name,**args):
            _,res=rpc("tools/call",{"name":"qpeo","arguments":{"ops":[{"tool":name,"args":args}]}})
            assert not res["isError"],res;return res
        def remote_text(name,**args):return json.loads(remote(name,**args)["content"][0]["text"])
        capabilities=remote_text("runtime_capabilities")
        assert capabilities["adapters"][-1]["available"]
        assert capabilities["routing"]["native_cli"]["ready"]
        assert capabilities["routing"]["source_only"]["engine"] is None
        assert capabilities["routing"]["native_visual"]["ready"]==bool(caps["display"])
        assert not capabilities["cloud_fallback"]
        print("Provider-facing HTTP tool schema and native capability: PASS",flush=True)
        assert call("runtime_capabilities")["adapters"][-1]["available"]
        selection=["input.csv"]
        if caps["installed"].get("blender"):
            import base64,io
            from PIL import Image
            project.compact_mobile=True
            project.preview_capable=True
            with patch.object(native,"_send",side_effect=CompanionRejected(403)) as denied:
                rejected=remote_text("runtime_run",engine="native",script="exit 42")
                if rejected["status"]=="pending":rejected=remote_text("runtime_poll",job=rejected["job"])
                assert rejected["status"]=="error" and rejected["error_code"]=="runtime_auth" and rejected["http_status"]==403,rejected
                assert rejected["mcp_connected"] and not rejected["retry_automatically"]
                assert denied.call_count==1
            print("Runtime rejection returned through MCP without relaunch PASS")
            if os.environ.get("QPEO_COMPANION_COMMAND"):
                detection=wait(call("runtime_run",engine="native",script="command -v blender; ls -l $QPEO_TOOLS/blender_compat/bin; blender --version | head -1"))
                print("Guest Blender launcher",detection["output"],flush=True)
            # Repeat the three-asset workflow with a project model and a GLB
            # from an earlier native job. All requests share the MCP session.
            export="""blender -b -t 2 --factory-startup --python-exit-code 1 --python-expr 'import bpy,os; bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5); bpy.ops.export_scene.gltf(filepath=os.environ["QPEO_OUTPUT_DIR"]+"/env.glb",export_format="GLB")'"""
            created=wait(remote_text("runtime_run",engine="native",script=export,outputs=["env.glb"],seconds=120),timeout=150)
            assert created.get("exit_code")==0,created
            glb=vault.get("artifacts/env.glb")[0].read_bytes()
            assert glb[:4]==b"glTF" and len(glb)>49152
            (src/"model.glb").write_bytes(glb)
            selection.extend(["model.glb","artifacts/env.glb"])
            inventory={item["path"] for item in remote_text("viewport_assets")["assets"]}
            assert set(selection)<=inventory,inventory
            digest=hashlib.sha256(glb).hexdigest()
            copied=wait(remote_text("runtime_run",engine="native",assets=selection,
                script=f"echo '{digest}  model.glb' | sha256sum -c - && cmp model.glb artifacts/env.glb && test -s input.csv"))
            assert copied.get("exit_code")==0,copied
            print("MCP native three-asset GLB transfer and previous-job reuse PASS",flush=True)
            scene="""import bpy
from pathlib import Path
assert Path("model.glb").read_bytes()==Path("artifacts/env.glb").read_bytes()
assert Path("input.csv").is_file()
bpy.ops.import_scene.gltf(filepath=str(Path("model.glb").resolve()))
assert any(o.type=="MESH" and len(o.data.vertices)>1000 for o in bpy.context.scene.objects)
s=bpy.context.scene
s.render.engine='CYCLES'
s.cycles.samples=2
s.cycles.use_denoising=False
s.render.resolution_x=128
s.render.resolution_y=96
s.render.resolution_percentage=100
s.world.use_nodes=True
c=s.world.node_tree.nodes.get('Background').inputs[0]
for f,color in [(1,(1,0,0,1)),(7,(0,0,1,1))]:
    c.default_value=color
    c.keyframe_insert(data_path='default_value',frame=f)
"""
            # Exercise the real HTTP schema, Linux runner, encoder and job poll.
            project.run({"ops":[{"tool":"write","args":{"path":"scene.py","text":scene}}]})
            assert "scene.py" in project.baseline
            made=wait(call("runtime_run",engine="native",script="""blender -b --factory-startup --python-exit-code 1 -P scene.py --python-expr 'import bpy,os; bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.environ["QPEO_OUTPUT_DIR"],"test.blend"))'""",outputs=["test.blend"],assets=selection))
            assert made.get("exit_code")==0,made
            print("Blender GLB mesh imported and saved in native scene PASS",flush=True)
            for num,path,dominant in [(1,"scene.py",0),(7,"artifacts/test.blend",2)]:
                jid=remote_text("blender_preview",path=path,frame=num,assets=selection)["job"]
                for _ in range(600):
                    res=remote("runtime_poll",job=jid)
                    info=json.loads(res["content"][0]["text"])
                    if info["status"]!="pending":break
                    time.sleep(.15)
                assert info.get("frame_available") and not info["stale"] and info["render_job"]==jid,info
                selected=remote("preview")
                assert selected["content"][1]==res["content"][1]
                assert json.loads(selected["content"][0]["text"])["requested_frame"]==num
                block=res["content"][1]
                assert block["type"]=="image" and block["mimeType"]=="image/jpeg"
                data=base64.b64decode(block["data"],validate=True)
                assert hashlib.sha256(data).hexdigest()==info["frame_sha256"]
                img=Image.open(io.BytesIO(data)).convert("RGB")
                color=img.getpixel((3,3))
                assert img.size==(128,96) and color[dominant]>color[2-dominant]+80,color
                assert len(remote("runtime_poll",job=jid,if_frame=info["frame_sha256"])["content"])==1
                assert len(remote("runtime_poll",job=jid,offset=0)["content"])==1
                print("MCP Blender image:",path,num,img.size,color,flush=True)
            project.preview_revision+=1
            stale=remote("runtime_poll",job=jid)
            assert len(stale["content"])==1 and json.loads(stale["content"][0]["text"])["stale"]
            bridge.enable(False,"native")
            assert not bridge.frame and len(remote("runtime_poll",job=jid)["content"])==1
            bridge.enable(True,"native")
            project.compact_mobile=False
        assert call("runtime_packages",engine="native",query="python")["registry"]=="installed native distro packages"
        r=wait(call("runtime_run",engine="native",script='python3 -c "import pathlib,os; pathlib.Path(os.environ[\'QPEO_OUTPUT_DIR\'],\'report.csv\').write_bytes(pathlib.Path(\'input.csv\').read_bytes()+b\'7\'*100000)"',assets=["input.csv"],outputs=["report.csv"]))
        assert r.get("exit_code")==0,r
        assert vault.get("artifacts/report.csv")[0].read_bytes()==b"x,y\n1,42\n"+b"7"*100000
        # Native libraries exchange formats outside the WebView catalog.
        (src/"lighting.exr").write_bytes(b"opaque-data")
        fmt=wait(call("runtime_run",engine="native",assets=["lighting.exr"],outputs=["scene.customcache"],
            script='cp lighting.exr "$QPEO_OUTPUT_DIR/scene.customcache"'))
        assert fmt.get("exit_code")==0,fmt
        reread=wait(call("runtime_run",engine="native",assets=["artifacts/scene.customcache"],
            script='cat artifacts/scene.customcache'))
        assert reread.get("output")=="opaque-data",reread
        print("Opaque native input, custom suffix output and re-import PASS",flush=True)
        # Exercise actual binary transfer beyond the previous 8 MiB output cap.
        # Simulate app process loss after an accepted native job. Restore from
        # only the durable job identifier; never re-submit the original script.
        from qpeo_drafts import atomic_json
        wid=secrets.token_hex(16);jid=secrets.token_hex(8)
        native.upload(wid,jid,[])
        native.send("start",workspace=wid,job=jid,script='sleep 1; printf recovered > "$QPEO_OUTPUT_DIR/recovered.txt"',seconds=30,outputs=["recovered.txt"],frame_path="renders/frame.png")
        journal=root/"recovery-job.json"
        # Wait until the companion has a verified manifest, then place a
        # correctly identified partial file as if the app died mid-transfer.
        until=time.monotonic()+35
        while time.monotonic()<until:
            native_result=native.send("poll",workspace=wid,job=jid)
            if not native_result.get("pending"):break
            time.sleep(.1)
        assert not native_result.get("pending"),"Recovery fixture did not finish"
        output_dir=cache/("qpeo-runtime-output-"+wid+"-"+jid);output_dir.mkdir()
        atomic_json(output_dir/".resume.json",native_result["artifacts"])
        (output_dir/"part-0").write_bytes(b"rec")
        transferred=[]
        original_send=native.send
        def capture_offset(op,**args):
            if op=="read" and args.get("job")==jid:transferred.append(args["offset"])
            return original_send(op,**args)
        native.send=capture_offset
        atomic_json(journal,{"workspace":wid,"job":jid,"state":"pending","revision":project.preview_revision,"deadline":time.time()+40,"frame":"renders/frame.png","outputs":["recovered.txt"]})
        recovered=LocalRuntime(project,no_cloud,lambda:True,q.remote_secret_guard,None,assets,vault,native,journal)
        recovered_manager=RuntimeManager(recovered,ExternalRuntime(project,no_cloud,lambda:False,q.remote_secret_guard))
        assert recovered_manager.status()["recoverable_native_job"]==jid and not recovered_manager.enabled
        recovered_manager.enable(True,"native")
        end=time.monotonic()+40
        while time.monotonic()<end:
            result=json.loads(recovered_manager.operation("runtime_poll",{"job":jid})["content"][0]["text"])
            if result["status"]!="pending":break
            time.sleep(.1)
        assert result["status"]=="done" and result["exit_code"]==0,result
        assert result["raw_duration_s"]>=0 and result["log_bytes"]>=0,result
        assert vault.get("artifacts/recovered.txt")[0].read_text()=="recovered"
        assert transferred==[3],transferred
        native.send=original_send
        assert json.loads(journal.read_text())["state"]=="done"
        recovered_manager.close()
        print("Native job recovery without script replay: PASS",flush=True)
        stress=os.environ.get("QPEO_NATIVE_STRESS")=="1"
        size_mib=128 if stress else 10
        r=wait(call("runtime_run",engine="native",script=f'dd if=/dev/zero of="$QPEO_OUTPUT_DIR/large.bin" bs=1M count={size_mib} status=none',outputs=["large.bin"]),timeout=360 if stress else 90)
        assert r.get("exit_code")==0,r
        large,meta=vault.get("artifacts/large.bin")
        assert large.stat().st_size==size_mib*1024*1024
        r=wait(call("runtime_run",engine="native",script='cp artifacts/large.bin "$QPEO_OUTPUT_DIR/large-copy.bin"',assets=["artifacts/large.bin"],outputs=["large-copy.bin"]),timeout=360 if stress else 90)
        assert r.get("exit_code")==0,r
        assert vault.get("artifacts/large-copy.bin")[1]["sha256"]==meta["sha256"]
        print(f"Native {size_mib} MiB binary output, input reuse, checksum: PASS",flush=True)
        r=wait(call("runtime_run",engine="native",script="printf '#!/bin/sh\\nprintf persistent\\n' > \"$QPEO_PACKAGE_DIR/bin/qpeo-probe\"; chmod 700 \"$QPEO_PACKAGE_DIR/bin/qpeo-probe\""))
        assert r.get("exit_code")==0,r
        r=wait(call("runtime_run",engine="native",script="qpeo-probe"))
        assert r["output"]=="persistent",r
        r=wait(call("runtime_run",engine="native",script='cp artifacts/report.csv "$QPEO_OUTPUT_DIR/reuse.csv"',assets=["artifacts/report.csv"],outputs=["reuse.csv"]))
        assert r.get("exit_code")==0,r
        r=wait(call("runtime_run",engine="native",script='ln -s /etc/passwd "$QPEO_OUTPUT_DIR/bad.txt"',outputs=["bad.txt"]))
        assert r["status"]=="error" and not any(x["path"].endswith("bad.txt") for x in vault.list()),r
        r=call("runtime_run",engine="native",script="sleep 60",seconds=60)
        time.sleep(.6);call("runtime_cancel",job=r["job"]);assert wait(r)["status"]=="cancelled"
        r=wait(call("runtime_run",engine="native",script="""python3 - <<'RENDER'
import os
from PIL import Image
Image.new("RGB",(160,120),(100,20,50)).save(os.path.join(os.environ["QPEO_RENDER_DIR"],"frame.png"))
RENDER
"""))
        assert r["frame_available"],r
        assert wait(call("runtime_preview",path="renders/frame.png"))["origin"]=="local_runtime"
        if os.environ.get("QPEO_REQUIRE_GENERAL")=="1":
            script="""python3 - <<'DATA'
import numpy as np,os
a=np.arange(100,dtype=np.float64).reshape(10,10)
np.savetxt(os.path.join(os.environ["QPEO_OUTPUT_DIR"],"matrix.csv"),a@a.T,delimiter=",",fmt="%.0f")
DATA
printf '#include <stdio.h>\nint main(void){puts("compiler,ready");return 0;}\n' > probe.c
gcc probe.c -o probe && ./probe > "$QPEO_OUTPUT_DIR/compiler.csv" &&
ffmpeg -v error -f lavfi -i testsrc2=size=128x96:rate=12 -t 1 -an -c:v mpeg4 "$QPEO_OUTPUT_DIR/silent.mp4" &&
ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$QPEO_OUTPUT_DIR/silent.mp4"
"""
            r=wait(call("runtime_run",engine="native",script=script,outputs=["matrix.csv","compiler.csv","silent.mp4"],seconds=120),timeout=180)
            assert r.get("exit_code")==0 and "128,96" in r["output"],r
            assert vault.get("artifacts/matrix.csv")[0].read_text().split(",")[0]=="285"
            assert vault.get("artifacts/compiler.csv")[0].read_text()=="compiler,ready\n"
            assert vault.get("artifacts/silent.mp4")[0].stat().st_size>1000
            print("Actual native NumPy data, GCC compile, FFmpeg media and verified artifacts: PASS",flush=True)
        if caps["installed"]["blender"]:
            script='blender -b --factory-startup --python-expr "import bpy,os; bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.environ[\'QPEO_OUTPUT_DIR\'],\'scene.blend\'))"'
            modeling=call("runtime_run",engine="native",script=script,seconds=120,outputs=["scene.blend"])
            independent=call("runtime_run",engine="native",script="python3 -c 'print(6*7)'")
            assert wait(independent)["exit_code"]==0
            r=wait(modeling,timeout=130)
            assert r.get("exit_code")==0,r
            print("Actual Blender bpy save and transfer: PASS",flush=True)
            if os.environ.get("QPEO_NATIVE_PBR")=="1":
                # Generated test assets, not downloaded materials. Exercise a
                # real packed material with a source texture over the old cap.
                from PIL import Image
                texture_paths=["albedo.png","roughness.png","normal.png"]
                for name,side in zip(texture_paths,(4096,1024,1024)):
                    Image.frombytes("RGB",(side,side),os.urandom(side*side*3)).save(src/name,compress_level=1)
                assert (src/"albedo.png").stat().st_size>16*1024*1024
                pbr_script="""cat > material_probe.py <<'PYCODE'
import bpy,os
m=bpy.data.materials.new("Qpeo Material Probe")
m.use_nodes=True
nodes=m.node_tree.nodes
links=m.node_tree.links
bsdf=nodes.get("Principled BSDF")
for path,key in [("albedo.png","Base Color"),("roughness.png","Roughness"),("normal.png","Normal")]:
    tex=nodes.new("ShaderNodeTexImage")
    tex.image=bpy.data.images.load(os.path.abspath(path))
    if key!="Base Color":tex.image.colorspace_settings.name="Non-Color"
    tex.image.pack()
    if key=="Normal":
        normal=nodes.new("ShaderNodeNormalMap")
        links.new(tex.outputs["Color"],normal.inputs["Color"])
        links.new(normal.outputs["Normal"],bsdf.inputs[key])
    else:links.new(tex.outputs["Color"],bsdf.inputs[key])
bpy.context.active_object.data.materials.append(m)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.environ["QPEO_OUTPUT_DIR"],"pbr.blend"))
PYCODE
blender -b --factory-startup --python material_probe.py"""
                r=wait(call("runtime_run",engine="native",script=pbr_script,seconds=120,assets=texture_paths,outputs=["pbr.blend"]),timeout=360)
                assert r.get("exit_code")==0,r
                packed,metadata=vault.get("artifacts/pbr.blend")
                assert packed.stat().st_size>16*1024*1024
                verify="""blender -b artifacts/pbr.blend --python-expr 'import bpy; m=bpy.data.materials["Qpeo Material Probe"]; assert len([n for n in m.node_tree.nodes if n.type=="TEX_IMAGE" and n.image.packed_file])==3; assert m.node_tree.nodes["Principled BSDF"].inputs["Normal"].is_linked; print("PBR_OK")'"""
                r=wait(call("runtime_run",engine="native",script=verify,seconds=120,assets=["artifacts/pbr.blend"]),timeout=360)
                assert r["exit_code"]==0 and "PBR_OK" in r["output"],r
                print("Actual Blender large texture PBR pack, transfer and reopen: PASS",flush=True)
        godot=next((x for x in ("godot","godot4") if caps["installed"][x]),None)
        if godot:
            script="printf '[application]\\nconfig/name=\\\"QpeoProbe\\\"\\n' > project.godot\n"+"""cat > probe.gd <<'EOF'
extends SceneTree
func _initialize():
 var f = FileAccess.open(OS.get_environment("QPEO_OUTPUT_DIR")+"/godot.csv", FileAccess.WRITE)
 f.store_string("engine,ready")
 f.close()
 quit()
EOF
"""+godot+" --headless --path . --script probe.gd"
            r=wait(call("runtime_run",engine="native",script=script,seconds=90,outputs=["godot.csv"]))
            assert r.get("exit_code")==0,r
            assert vault.get("artifacts/godot.csv")[0].read_text()=="engine,ready"
            print("Actual Godot headless script and artifact: PASS",flush=True)
        if caps["installed"].get("godot3-server"):
            script="""printf '[application]\nconfig/name=\"QpeoProbe\"\n' > project.godot
cat > probe.gd <<'EOF'
extends SceneTree
func _init():
 var f = File.new()
 f.open(OS.get_environment("QPEO_OUTPUT_DIR") + "/godot3.csv", File.WRITE)
 f.store_string("engine,ready")
 f.close()
 quit()
EOF
godot3-server --path . --script probe.gd
"""
            r=wait(call("runtime_run",engine="native",script=script,seconds=90,outputs=["godot3.csv"]))
            assert r.get("exit_code")==0,r
            assert vault.get("artifacts/godot3.csv")[0].read_text()=="engine,ready"
            print("Actual Godot 3 headless script and artifact: PASS",flush=True)
        if caps["display"]:
            script="""python3 - <<'PYVIS'
import os,json,tkinter as tk
from pathlib import Path
with open(os.environ["QPEO_AUDIO_FIFO"],"wb") as audio:
    audio.write(bytes(range(128))*8)
root=tk.Tk()
root.geometry("480x480+0+0")
root.configure(background="#c02020")
def change():
    root.configure(background="#20c020")
    Path(os.environ["QPEO_VISUAL_STATE"]).write_text(json.dumps({"clicked":True}))
    Path(os.environ["QPEO_OUTPUT_DIR"],"visual.csv").write_text("clicked,true")
tk.Button(root,text="Tap",command=change).place(x=20,y=20,width=100,height=70)
root.mainloop()
PYVIS
"""
            project.compact_mobile=True
            project.preview_capable=True
            if "model.glb" in selection:
                script=f"set -e; echo '{digest}  model.glb' | sha256sum -c -; cmp model.glb artifacts/env.glb; test -s input.csv\n"+script
            remote_text("viewport_open",engine="native",script=script,width=480,height=480,seconds=90,assets=selection)
            import base64,io
            from PIL import Image
            def seen(green=False):
                for _ in range(8):
                    r=remote("preview");m=json.loads(r["content"][0]["text"])
                    if len(r["content"])==2:
                        pixel=Image.open(io.BytesIO(base64.b64decode(r["content"][1]["data"]))).getpixel((300,300))
                        if (pixel[1]>pixel[0]+40 if green else pixel[0]>pixel[1]+40):return m
                    time.sleep(.3)
                raise AssertionError("Expected actual display pixels")
            before=seen()
            view=local.viewport
            pcm=native.send("audio_read",workspace=local.workspace,job=view.native_request.__self__.job)
            assert base64.b64decode(pcm["pcm"])==bytes(range(128))*8
            measured=call("env_snapshot")
            assert measured["gpu"]==before["graphics"] and measured["hint"]
            print("Authenticated native viewport PCM and GL snapshot PASS",flush=True)
            viewer=_runtime_viewer_frame(project,bridge)
            assert viewer["phase"]=="ready" and viewer["live"] and viewer["frame_age_ms"]<=5000,viewer
            pixel=Image.open(io.BytesIO(base64.b64decode(viewer["data"]))).getpixel((300,300))
            assert pixel[0]>pixel[1]+40
            expected_virgl=bool(os.environ.get("QPEO_EXPECT_VIRGL"))
            assert before["graphics"]["requested_profile"]==("virgl" if expected_virgl else "software"),before["graphics"]
            assert before["graphics"]["bridge_verified"]==expected_virgl,before["graphics"]
            if shutil.which("glxinfo") or os.environ.get("QPEO_REQUIRE_DISPLAY"):
                assert before["graphics"]["status"]=="verified",before["graphics"]
                if not expected_virgl:assert before["graphics"]["hardware_accelerated"] is False,before["graphics"]
                else:assert "virgl" in before["graphics"]["renderer"].lower(),before["graphics"]
            assert remote_text("viewport_input",action="tap",x=60,y=50)["accepted"]
            later=seen(True);assert later["sequence"]>before["sequence"] and later["project_state"]["clicked"]
            viewer=_runtime_viewer_frame(project,bridge)
            assert viewer["phase"]=="ready" and viewer["sequence"]>=later["sequence"]
            assert Image.open(io.BytesIO(base64.b64decode(viewer["data"]))).getpixel((300,300))[1]>Image.open(io.BytesIO(base64.b64decode(viewer["data"]))).getpixel((300,300))[0]+40
            watched=remote("viewport_watch",count=2,interval_ms=250)
            assert len(watched["content"])==4 and all(watched["content"][i]["type"]=="image" for i in (1,3))
            samples=[json.loads(watched["content"][i]["text"]) for i in (0,2)]
            assert samples[1]["sequence"]>samples[0]["sequence"]
            assert all(watched["content"][i]["mimeType"]=="image/jpeg" for i in (1,3))
            print("Provider-facing HTTP ordered native image/state blocks and input: PASS",flush=True)
            ex=call("viewport_export",outputs=["visual.csv"]);ex=call("viewport_export_poll",job=ex["job"])
            assert vault.get("artifacts/visual.csv")[0].read_text()=="clicked,true"
            call("viewport_close")
            project.compact_mobile=False
            print("Actual native X11 viewport pixels, input, state, watch and artifact: PASS",flush=True)
            if expected_virgl:
                call("viewport_open",engine="native",script="glxgears -geometry 400x400+0+0 -info",width=480,height=480,seconds=45)
                for _ in range(15):
                    frame=bridge.operation("viewport_observe",{})
                    meta=json.loads(frame["content"][0]["text"])
                    if len(frame["content"])==2:
                        image=Image.open(io.BytesIO(base64.b64decode(frame["content"][1]["data"]))).convert("RGB")
                        colored=sum(1 for red,green,blue in image.getdata() if max(red,green,blue)>60 and max(red,green,blue)-min(red,green,blue)>30)
                        if colored>1500 and meta["graphics"]["bridge_verified"]:break
                    time.sleep(.3)
                else:raise AssertionError("VirGL did not draw actual colored GL pixels")
                call("viewport_close")
                print("VirGL guest bridge + real GL viewport rendering: PASS",flush=True)
        else:
            assert not os.environ.get("QPEO_REQUIRE_DISPLAY"),"Required display dependencies unavailable"
            print("Native X11 viewport: NOT RUN; Xvfb/xdotool/xauth unavailable",flush=True)
        bridge.close()
        # Shutdown must release the listening socket and stop an active guest job.
        native.send("begin",workspace="a"*16,job="b"*16)
        native.send("start",workspace="a"*16,job="b"*16,script="sleep 120",seconds=120,outputs=[])
        print("Native companion actual transport, owner opt-in, cancellation, output checksum and reuse: PASS",flush=True)
    finally:
        if http is not None:http.shutdown();http_thread.join(timeout=5);http.server_close()
        try:
            if runner.poll() is None:
                runner.stdin.write("STOP\n");runner.stdin.flush();runner.stdin.close()
                assert runner.wait(timeout=15)==0,"Managed runtime failed graceful shutdown"
            with socket.socket() as sock:
                sock.settimeout(1)
                assert sock.connect_ex(("127.0.0.1",38741))!=0,"Runtime port still live after stop"
            print("Managed owner-pipe shutdown and closed runtime port: PASS",flush=True)
        finally:
            if runner.poll() is None:runner.kill();runner.wait(timeout=5)
