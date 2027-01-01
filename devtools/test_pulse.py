"""Real application playback -> sink monitor -> authenticated viewer payload."""
import base64, os, subprocess, sys, tempfile, time
from pathlib import Path
from array import array

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"runtime"))
from companion import Runner, TOOLS

with tempfile.TemporaryDirectory() as tmp:
    r=Runner(tmp)
    scope=dict(workspace="1"*32,job="2"*16)
    r.call(dict(scope,op="begin"))
    s=next(iter(r.sessions.values()))
    env=s.env()
    try:
        s.audio_start(env)
        assert s.pulse and "ALSA_CONFIG_PATH" in env,s.audio_route()
        server=s.pulse
        assert env["PULSE_SERVER"].startswith("unix:") and s.monitor is None
        def read():
            return base64.b64decode(r.call(dict(scope,op="audio_read"))["pcm"])
        read()
        effect=TOOLS/"sfx/rush.ogg"
        # Wait for live monitor samples before the first 282 ms sound.
        limit=time.monotonic()+6
        while not read():
            assert s.monitor.poll() is None and time.monotonic()<limit,"No monitor data"
            time.sleep(.02)
        wav=Path(tmp)/"rush.wav"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(effect),"-ac","1","-ar","24000",str(wav)],check=True)
        for backend in ("paplay","pulse","alsa"):
            # FFmpeg does not drain an unfinished PulseAudio prebuffer on exit.
            # paplay drains even very short clips. Request low latency for streams.
            cmd=["paplay",str(wav)] if backend=="paplay" else [
                "ffmpeg","-nostdin","-v","error","-stream_loop","-1","-re","-i",str(wav),
                "-t","2","-f",backend,*(["-buffer_duration","80","-prebuf","0"] if backend=="pulse" else []),"default"]
            player=subprocess.Popen(cmd,env=env)
            try:
                peak=0
                end=time.monotonic()+9
                while time.monotonic()<end:
                    chunk=read()
                    assert len(chunk)<=9600 and len(chunk)%2==0
                    peak=max(peak,max(map(abs,array("h",chunk)),default=0))
                    if player.poll() is not None and peak>128:break
                    time.sleep(.035)
                assert player.wait(timeout=3)==0 and peak>128,(backend,peak)
                print(backend,"non-silent playback PASS",peak,flush=True)
            finally:
                if player.poll() is None:player.kill();player.wait()
            # Drain before the second driver, so its test cannot pass on old PCM.
            end=time.monotonic()+1
            while time.monotonic()<end:read();time.sleep(.03)
            assert max(map(abs,array("h",read())),default=0)<128
        monitor=s.monitor
        s.monitor_last-=2
        r.sweep()
        assert monitor.poll() is not None and s.monitor is None
    finally:
        r.call(dict(scope,op="release"))
    assert server.poll() is not None and not Path(env["PULSE_COOKIE"]).exists()
    print("Monitor idle stop and session cleanup PASS")
