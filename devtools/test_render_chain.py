"""Local native acceptance test, actual Cycles, live JPEG and FFmpeg. No model."""
import shlex, importlib.util, json, sys, subprocess, tempfile, time, hashlib, wave
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"android/app/src/main/python"))
from qpeo_native import NativeBridge
from qpeo_artifacts import ArtifactVault
from qpeo_assets import AssetResolver
from qpeo_local_runtime import LocalRuntime, RuntimeManager
from qpeo_external import ExternalRuntime
spec=importlib.util.spec_from_file_location("q",ROOT/"qpeo-universal.py")
q=importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    src=root/"src"
    stage=root/"stage"
    for folder in (src,stage):folder.mkdir()
    (src/"scene.py").write_text("""import bpy,os,shutil
s=bpy.context.scene
s.render.engine='CYCLES'
s.cycles.samples=2
s.cycles.use_denoising=False
s.render.resolution_x=90
s.render.resolution_y=160
s.render.resolution_percentage=100
s.render.filepath=os.environ['QPEO_RENDER_DIR']+'/frame.png'
bpy.ops.render.render(write_still=True)
shutil.copyfile(s.render.filepath,os.environ['QPEO_OUTPUT_DIR']+'/sample.png')
""")
    project=q.RemoteProject(q.Engine(src,root/"original",False),["scene.py"],stage,True)
    project.compact_mobile=True
    vault=ArtifactVault(stage/"vault",root)
    alias=root/"android-cache";alias.symlink_to(root,target_is_directory=True)
    assets=AssetResolver(src,cache=alias,vault=vault)
    runner=subprocess.Popen([sys.executable,str(ROOT/"runtime/companion.py"),"--stop-on-stdin","--root",str(root/"runner")],
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    try:
        key=runner.stdout.readline().strip().split(": ")[1]
        assert "127.0.0.1" in runner.stdout.readline()
        native=NativeBridge(lambda:key,alias)
        def denied(_):raise AssertionError("Unexpected adapter")
        local=LocalRuntime(project,denied,lambda:True,q.remote_secret_guard,None,assets,vault,native,stage/"jobs.json")
        bridge=project.runtime_bridge=RuntimeManager(local,ExternalRuntime(project,denied,lambda:False,q.remote_secret_guard))
        bridge.enable(True,"native")
        def op(tool,**args):
            result=bridge.operation(tool,args)
            assert not result["isError"],result
            return json.loads(result["content"][0]["text"])
        def start(script,**args):return op("runtime_run",engine="native",script=script,**args)["job"]
        def wait(j):
            for _ in range(16):
                r=op("runtime_poll",job=j,wait_ms=8000)
                if r["status"]!="pending":return r
            raise AssertionError("Stalled pipeline")
        # An Android cache alias must not be confused with a linked project file.
        blocked=op("viewport_open",engine="native",script="exit 77",assets=["environment.glb"])
        assert blocked["error_code"]=="asset_snapshot" and blocked["command_started"] is False,blocked
        missing=wait(start("exit 77",assets=["environment.glb"]))
        assert missing["error_code"]=="asset_snapshot" and missing["command_started"] is False,missing
        subprocess.run(["blender","-b","-t","2","--factory-startup","--python-exit-code","1",
            "--python-expr","import bpy; bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5); bpy.ops.export_scene.gltf(filepath='environment.glb',export_format='GLB')"],cwd=src,check=True)
        glb=(src/"environment.glb").read_bytes()
        assert glb[:4]==b"glTF" and len(glb)>49152
        check="import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath='environment.glb'); assert any(o.type=='MESH' and len(o.data.vertices)>1000 for o in bpy.context.scene.objects); print('GLB_OK')"
        command=f"echo '{hashlib.sha256(glb).hexdigest()}  environment.glb' | sha256sum -c - && blender -b -t 2 --factory-startup --python-exit-code 1 --python-expr {shlex.quote(check)}"
        imported=wait(start(command,assets=["environment.glb"],seconds=120))
        assert imported["exit_code"]==0 and "GLB_OK" in imported["output"],imported
        print("Missing asset handled as a job error, then original GLB verified and imported in Blender PASS")
        renamed=wait(start('cp environment.glb "$QPEO_OUTPUT_DIR/env.glb"',assets=["environment.glb"],outputs=["env.glb"]))
        assert renamed["artifacts"][0]["duplicate_of"]=="environment.glb" and not vault.pending(),renamed
        assert wait(start("cmp environment.glb artifacts/env.glb",assets=["environment.glb","artifacts/env.glb"]))["exit_code"]==0
        assert not (src/"artifacts").exists()
        print("Renamed GLB remains usable without exporting a duplicate PASS")
        # Monitor a real native task across a loopback listener and backend restart.
        from qpeo_hub import Hub, ROUTES
        import http.client
        hub=Hub(q,local_only=True)
        hub.event_path=stage/"transport.log"
        hub.start()
        try:
            until=time.monotonic()+8
            while not hub.ready and time.monotonic()<until:time.sleep(.05)
            hub.attach("claude",project)
            headers={"Authorization":"Bearer "+hub.keys["claude"],"Content-Type":"application/json","Accept":"application/json"}
            def rpc(method,params):
                c=http.client.HTTPConnection("127.0.0.1",hub.http.server_port,timeout=15)
                try:
                    c.request("POST",ROUTES["claude"],json.dumps(dict(jsonrpc="2.0",id=1,method=method,params=params)),headers)
                    r=c.getresponse();body=json.loads(r.read())
                    assert r.status==200 and "result" in body,body
                    if method=="initialize":
                        headers.update({"Mcp-Session-Id":r.getheader("Mcp-Session-Id"),"MCP-Protocol-Version":"2025-06-18"})
                    return body["result"]
                finally:c.close()
            def remote(name,**args):
                response=rpc("tools/call",dict(name="qpeo",arguments=dict(ops=[dict(tool=name,args=args)])))
                assert not response["isError"],response
                return json.loads(response["content"][0]["text"])
            rpc("initialize",dict(protocolVersion="2025-06-18",capabilities={},clientInfo=dict(name="chain",version="1")))
            snap=remote("env_snapshot")
            assert snap["blender_build"] and "cycles" in snap["blender_build"]["true"]
            assert snap["filters"]["amix"] and snap["encoders"]["aac"]
            features=remote("env_snapshot",checks=["deb:bash","cmd:python3","py:json","filter:amix","encoder:aac","blender:cycles","cmd:qpeo-missing-792","blender:unknown_1"])
            assert features["missing"]==["cmd:qpeo-missing-792"] and features["unknown"]==(["blender:unknown_1"] if Path("/var/lib/dpkg/status").is_file() else ["deb:bash","blender:unknown_1"]),features
            if Path("/var/lib/dpkg/status").is_file():assert features["checks"]["deb:bash"]
            assert features["checks"]["blender:cycles"]
            rid=remote("runtime_run",engine="native",script='sleep 1; echo once >> "$QPEO_PACKAGE_DIR/starts"; echo yes > "$QPEO_OUTPUT_DIR/marker.txt"',outputs=["marker.txt"])["job"]
            old=(hub.http_thread,hub.backend.thread)
            hub.http.shutdown();hub.backend.http.shutdown()
            until=time.monotonic()+8
            while (hub.http_thread is old[0] or hub.backend.thread is old[1]) and time.monotonic()<until:time.sleep(.05)
            assert hub.http_thread is not old[0] and hub.backend.thread is not old[1]
            receipt=remote("runtime_poll",job=rid,wait_ms=8000)
            assert receipt["exit_code"]==0 and receipt["artifacts"][0]["bytes"]==4,receipt
            assert remote("runtime_poll",job=rid)["completed_at"]==receipt["completed_at"]
            assert (root/"runner/packages/starts").read_text().splitlines()==["once"]
            assert "listener stopped" in hub.event_path.read_text()
            print("MCP listener and backend restart, original session, durable receipt, no replay: PASS")
        finally:
            hub.detach(preserve_runtime=True)
            hub.close()
        stats=dict(available=500,low=True,cores=8,thermal_status=1)
        local.resources=lambda:stats
        render=start('blender -b -t 2 --factory-startup --python-exit-code 1 -P scene.py && sleep 3',outputs=["sample.png"],frame_total=1)
        assert op("runtime_poll",job=render,wait_ms=100)["waiting_for"]=="memory"
        stats.update(available=2048,low=False,thermal_status=4)
        assert op("runtime_poll",job=render,wait_ms=1200)["waiting_for"]=="thermal"
        stats.update(thermal_status=1,threshold_mb=1900)
        assert op("runtime_poll",job=render,wait_ms=1300)["waiting_for"]=="memory"
        stats["threshold_mb"]=256
        mux=start('ffmpeg -loglevel error -loop 1 -framerate 30 -i artifacts/sample.png -f lavfi -i anullsrc -t 5 -c:v libx264 -threads 2 -pix_fmt yuv420p -c:a aac "$QPEO_OUTPUT_DIR/test.mp4"',outputs=["test.mp4"],depends_on=render)
        verify=start('ffprobe -v error -show_entries stream=codec_type,nb_frames -of json artifacts/test.mp4',depends_on=mux)
        until=time.monotonic()+45
        while time.monotonic()<until:
            try:
                if native.send("render_peek",workspace=local.workspace,job=render).get("frame"):break
            except ValueError:pass
            time.sleep(.2)
        else:raise AssertionError(op("runtime_poll",job=render))
        check=wait(verify)
        assert check["exit_code"]==0,check
        streams=json.loads(check["output"])["streams"]
        assert any(s["codec_type"]=="video" and int(s["nb_frames"])==150 for s in streams)
        assert any(s["codec_type"]=="audio" for s in streams)
        print("Cycles live JPEG -> FFmpeg -> ffprobe",streams,flush=True)
        copied=wait(start('mkdir -p video; cp artifacts/test.mp4 video/ultimate.mp4; ln -s video/ultimate.mp4 alias.mp4',assets=["artifacts/test.mp4"]))
        assert [r["path"] for r in copied["artifacts"]]==["artifacts/video/ultimate.mp4"],copied
        saved=vault.save("artifacts/video/ultimate.mp4",src)
        assert saved["destination"]=="video/ultimate.mp4" and not (src/"artifacts").exists()
        data=subprocess.check_output(["ffprobe","-v","error","-show_entries","stream=codec_type,nb_frames","-of","json",str(src/saved["destination"])])
        assert json.loads(data)["streams"]==streams
        print("Undeclared working-directory MP4 saved, input and symlink excluded PASS")
        killed=start('(echo partial; sleep 40) | grep partial',seconds=10)
        report=wait(killed)
        assert report["peak_rss_bytes"]>0 and report["cpu_pct"]>=0 and report["min_ram_mb"]==2048,report
        assert report["kill_reason"]=="timeout" and "partial" in report["output"],report
        print("Timeout and grep",report,flush=True)
        cancel=start("echo keep; sleep 30",seconds=0)
        assert "keep" in op("runtime_poll",job=cancel,wait_ms=1500)["tail"]
        op("runtime_cancel",job=cancel)
        assert "keep" in wait(cancel)["output"]
        print("Manual stop retained output",flush=True)
        # Stand in for the WebView worker only. Exercise real vault transfer,
        # native asset staging and ffprobe without exposing raw bytes to MCP.
        def wasm_fixture(req):
            if req["op"]!="start":return {}
            folder=Path(tempfile.mkdtemp(prefix="qpeo-runtime-output-",dir=root))
            wav=folder/"part-0"
            with wave.open(str(wav),"wb") as f:
                f.setparams((1,2,8000,0,"NONE",""))
                f.writeframes(bytes(16000))
            data=wav.read_bytes()
            return dict(exit_code=0,output="",artifacts=[dict(name="sfx.wav",local_path=str(wav),
                bytes=len(data),sha256=hashlib.sha256(data).hexdigest())])
        local.request=wasm_fixture
        first=op("runtime_run",engine="python",script="pass",outputs=["sfx.wav"])
        probe=start("ffprobe -v error -show_entries stream=sample_rate artifacts/sfx.wav",depends_on=first["job"])
        assert "8000" in wait(probe)["output"]
        print("WASM artifact fixture -> native ffprobe PASS")

    finally:
        runner.stdin.close()
        runner.wait(timeout=15)
