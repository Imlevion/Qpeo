"""Local native PCM transport. Does not require a phone speaker."""
import base64,os,sys,tempfile,time,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from runtime.companion import Runner

with tempfile.TemporaryDirectory() as tmp:
    r=Runner(tmp)
    a=dict(workspace="1"*32,job="2"*16)
    r.call(dict(a,op="begin"))
    s=next(iter(r.sessions.values()))
    env={}
    from unittest.mock import patch
    with patch("runtime.companion.shutil.which",return_value=None):s.audio_start(env)
    effect=Path(__file__).resolve().parents[1]/"runtime/tools/sfx/rush.ogg"
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(effect),"-ac","1","-ar","24000","-f","s16le","-"])
    assert len(raw)>9600
    with open(env["QPEO_AUDIO_FIFO"],"wb") as f:f.write(raw)
    limit=time.monotonic()+2
    while time.monotonic()<limit:
        with s.audio_lock:
            if s.audio_buffer==raw[-9600:]:break
        time.sleep(.01)
    assert base64.b64decode(r.call(dict(a,op="audio_read"))["pcm"])==raw[-9600:]
    assert not r.call(dict(a,op="audio_read"))["pcm"]
    r.call(dict(a,op="release"))
    assert not Path(env["QPEO_AUDIO_FIFO"]).exists()
    print("Bounded PCM, drop oldest, one-shot delivery and cleanup PASS")
