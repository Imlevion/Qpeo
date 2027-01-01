import hashlib, json, os, sys, tempfile, wave
from array import array
from pathlib import Path
sys.path.insert(0, os.getenv("QPEO_TOOLS") or str(Path(__file__).resolve().parents[1]/"runtime/tools"))
import qpeo_sfx as fx

data = json.loads((fx.BANK/"sources.json").read_text())
assert data["license"] == "CC0-1.0" and len(data["files"]) == 8
for item in data["files"]:
    assert hashlib.sha256((fx.BANK/(item["name"]+".ogg")).read_bytes()).hexdigest() == item["sha256"]
with tempfile.TemporaryDirectory() as d:
    path = Path(d)/"mix.wav"
    fx.mix(path, fx.rupture())
    with wave.open(str(path)) as w:
        assert (w.getnchannels(), w.getframerate(), w.getnframes()) == (2, 48000, 240000)
        pcm = array("h", w.readframes(240000))
    peak = max(map(abs, pcm))
    hit = max(map(abs, pcm[192000:204800]))
    print("CC0 mix peak, impact", peak, hit)
    assert 3000 < hit <= peak < 32000 and not any(pcm[:12000])
    assert pcm[::2] != pcm[1::2]
