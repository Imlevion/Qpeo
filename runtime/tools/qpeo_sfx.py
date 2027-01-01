"""Frame-synced CC0 effects. Frames are one-based, rates relative to 48 kHz."""
from pathlib import Path
import subprocess

BANK = Path(__file__).resolve().parent / "sfx"

def rupture(impact=61, fps=30):
    # Sample, onset frame, gain dB, playback rate, source trim (s), stereo balance.
    def at(seconds):
        return impact + round(fps * seconds)
    return [
        ("lift", at(-1.42), -10, .84, 0, 0),
        ("rush", at(-.32), -6, .72, 0, -.55),
        ("edge", at(-.1), -6, 1.16, 0, .58),
        ("boom", impact, -6, .88, 2.96, 0),
        ("strike", impact, -2, .94, 0, 0),
        ("body", impact, -3, .68, 0, 0),
        ("glass", at(.067), -13, .76, 0, -.35),
        ("glass", at(.16), -17, 1.13, 0, .6),
        ("tail", impact, -11, .9, .27, 0),
    ]

def mix(output, cues, frames=150, fps=30):
    if not cues or fps <= 0 or frames < 1:
        raise ValueError("Expected cues and a positive duration")
    samples = round(frames * 48000 / fps)
    args = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    chains, labels = [], []
    for i, (name, frame, gain, rate, trim, pan) in enumerate(cues):
        if name not in {p.stem for p in BANK.glob("*.ogg")}:
            raise ValueError(f"Unknown sample {name}")
        if not (1 <= frame <= frames and .25 <= rate <= 4 and -1 <= pan <= 1 and trim >= 0):
            raise ValueError(f"Invalid cue {name} at {frame}")
        args.extend(["-i", str(BANK / (name + ".ogg"))])
        delay = round((frame-1) * 48000 / fps)
        chains.append(f"[{i}:a]atrim=start={trim},asetpts=PTS-STARTPTS,"
                      f"asetrate={round(48000*rate)},aresample=48000,"
                      f"aformat=channel_layouts=stereo,stereotools=balance_out={pan},"
                      f"volume={gain}dB,adelay={delay}S:all=1[c{i}]")
        labels.append(f"[c{i}]")
    chains.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0,"
                  "highpass=f=28,aecho=0.9:0.95:37|83|151:0.16|0.09|0.05,"
                  "alimiter=limit=0.88:level=0:latency=1,apad,"
                  f"atrim=end_sample={samples},afade=t=out:ss={max(0,samples-9600)}:ns={min(samples,9600)}[out]")
    subprocess.run(args + ["-filter_complex", ";".join(chains), "-map", "[out]",
                           "-c:a", "pcm_s16le", "-f", "wav", str(output)], check=True)
