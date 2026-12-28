"""Word-timed captions from speech, as "texts" entries for edit.json.

  python captions.py clip.mp4 --from 12.0 --to 18.5 --at 0 -o caps.json --key never,king
  python captions.py clip.mp4 --from 12 --to 18.5 --at 0 --into edit.json     # write straight into the timeline

--from/--to: the part of the clip that is used. --at: where that part starts in the edit (speed must be 1).
--key: words to colour. Read the printed text: speech recognition gets names wrong.
"""
import argparse
import json
import re
from pathlib import Path

from common import audio, die, need

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clip")
    ap.add_argument("--from", dest="a", type=float, default=0)
    ap.add_argument("--to", dest="b", type=float)
    ap.add_argument("--at", type=float, default=0)
    ap.add_argument("-o", "--out")
    ap.add_argument("--into")
    ap.add_argument("--key", default="")
    ap.add_argument("--key-color", default="#ffd21f")
    ap.add_argument("--style", default="caption")
    ap.add_argument("--words", type=int, default=3, help="most words on screen at once")
    ap.add_argument("--model", default="base", help="tiny, base, small, medium: slower is more accurate")
    ap.add_argument("--lang")
    a = ap.parse_args()
    need("ffmpeg", "ffprobe")
    if not (a.out or a.into):
        die("give -o or --into")
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        die("faster-whisper is not installed. Run scripts/check_env.py for the command.")
    import librosa
    y = librosa.resample(audio(a.clip, a.a, a.b - a.a if a.b else None), orig_sr=22050, target_sr=16000)
    segs, _ = WhisperModel(a.model, device="cpu", compute_type="int8").transcribe(
        y, word_timestamps=True, language=a.lang, vad_filter=True)
    words = [w for s in segs for w in s.words]
    if not words:
        die("no speech found in that part of the clip")
    clean = lambda s: re.sub(r"[^\w']", "", s).lower()
    keys = {clean(k) for k in a.key.split(",") if k}
    groups, cur = [], []
    for w in words:  # new caption at a pause, a sentence end, a key word, or when full
        if cur and (len(cur) >= a.words or w.start - cur[-1].end > 0.35 or cur[-1].word.strip()[-1] in ".?!,"
                    or clean(w.word) in keys or clean(cur[-1].word) in keys):
            groups.append(cur)
            cur = []
        cur.append(w)
    groups.append(cur)
    out = []
    for i, g in enumerate(groups):
        end = g[-1].end + 0.25
        if i + 1 < len(groups):
            end = min(end + 0.2, groups[i + 1][0].start)
        t = {"at": round(a.at + g[0].start, 3), "end": round(a.at + max(end, g[0].start + 0.12), 3),
             "text": "".join(w.word for w in g).strip().upper().rstrip(".,"), "style": a.style}
        if any(clean(w.word) in keys for w in g):
            t["color"] = a.key_color
        out.append(t)
    print(" | ".join(t["text"] for t in out))
    if a.into:
        e = json.loads(Path(a.into).read_text(encoding="utf-8"))
        lo, hi = out[0]["at"], out[-1]["end"]
        e["texts"] = [t for t in e.get("texts", []) if not (t.get("style") == a.style and lo <= t["at"] < hi)] + out
        Path(a.into).write_text(json.dumps(e, indent=1), encoding="utf-8")
    if a.out:
        Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
