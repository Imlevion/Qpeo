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
        for backend in ("pulse","alsa"):
            player=subprocess.Popen(["ffmpeg","-nostdin","-v","error","-re","-i",str(effect),
                "-t","1","-f",backend,"default"],env=env)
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
