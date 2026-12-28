"""Map a song: tempo, beats, strong hits, drops, and the best window for an edit.

  python beatmap.py song.m4a -o beat.json --png beat.png            # pick the window for me
  python beatmap.py song.m4a -o beat.json --length 22 --lead 8      # 22 s, drop 8 s in
  python beatmap.py song.m4a -o beat.json --start 61.5 --length 18  # I choose the window

Times in beat.json are relative to music_start, so they are edit timeline times. Copy, do not convert.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from common import SR, audio, music, need


def picture(png, y, start, length, d):
    import cv2
    W, H = 1600, 320
    im = np.full((H, W, 3), 24, np.uint8)
    x = lambda t: int(t / length * W)
    seg = np.abs(y[int(start * SR):int((start + length) * SR)])
    for i in range(W):
        c = seg[i * len(seg) // W:(i + 1) * len(seg) // W + 1]
        h = int(c.max() * 120) if len(c) else 0
        cv2.line(im, (i, 150 - h), (i, 150 + h), (150, 110, 60), 1)
    for t in d["beats"]:
        cv2.line(im, (x(t), 20), (x(t), 280), (90, 90, 90), 1)
    for t in d["bars"]:
        cv2.line(im, (x(t), 20), (x(t), 280), (230, 230, 230), 1)
    for h in d["hits"]:
        cv2.circle(im, (x(h["t"]), 290), int(2 + 6 * h["s"]), (0, 200, 255), -1)
    for t in np.arange(0, length, 1):
        cv2.putText(im, f"{t:.0f}", (x(t) + 2, 316), 0, 0.4, (200, 200, 200), 1, cv2.LINE_AA)
    if d["drop"] is not None:
        cv2.line(im, (x(d["drop"]), 0), (x(d["drop"]), H), (60, 60, 255), 3)
        cv2.putText(im, f"DROP {d['drop']:.2f}", (x(d["drop"]) + 6, 16), 0, 0.5, (60, 60, 255), 1, cv2.LINE_AA)
    cv2.imwrite(str(png), im)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("song")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--png")
    ap.add_argument("--length", type=float, default=20)
    ap.add_argument("--lead", type=float, help="seconds before the drop (default 35%% of length)")
    ap.add_argument("--start", type=float)
    ap.add_argument("--drop", type=float, help="use this drop (song time) instead of the strongest one")
    a = ap.parse_args()
    need("ffmpeg", "ffprobe")
    y = audio(a.song)
    total = len(y) / SR
    m = music(y)
    beats = np.array(m["beats"])
    L = min(a.length, total)
    drop = a.drop if a.drop is not None else m["drop"]
    if a.start is not None:
        start = a.start
        inside = [x for x in m["drops"] if start + 0.5 < x["t"] < start + L - 1]
        if a.drop is None:
            drop = inside[0]["t"] if inside else None
    elif drop is None:
        start = 0.0
    else:
        start = drop - (a.lead if a.lead is not None else 0.35 * L)
        if len(beats):  # open on a beat so the first frame already has energy
            start = float(beats[np.abs(beats - start).argmin()])
    start = float(np.clip(start, 0, max(0, total - L)))
    inw = lambda t: -0.02 <= t - start < L
    # Bars: the beat phase (of 4) that carries the drop, else the one with the most hit energy.
    hs = np.array(m["hits"])
    st = np.array(m["hit_strength"])
    if len(beats) >= 8:
        if drop is not None:
            ph = int(np.abs(beats - drop).argmin()) % 4
        else:
            e = [st[np.abs(hs - b) < 0.06].sum() if len(hs) else 0 for b in beats]
            ph = int(np.argmax([np.sum(e[k::4]) for k in range(4)]))
        bars = beats[ph::4]
    else:
        bars = beats
    r = lambda t: round(max(0.0, float(t - start)), 3)
    d = {
        "song": str(Path(a.song).resolve()), "music_start": round(start, 3), "length": round(L, 3),
        "bpm": round(m["bpm"], 2), "beat": round(float(np.median(np.diff(beats))), 4) if len(beats) > 1 else None,
        "drop": r(drop) if drop is not None and inw(drop) else None,
        "beats": [r(t) for t in beats if inw(t)], "bars": [r(t) for t in bars if inw(t)],
        "hits": [{"t": r(t), "s": round(float(s), 2)} for t, s in zip(hs, st) if inw(t) and s > 0.12],
        "all_drops_song_time": m["drops"], "song_length": round(total, 1),
    }
    Path(a.out).write_text(json.dumps(d, indent=1), encoding="utf-8")
    if a.png:
        picture(a.png, y, start, L, d)
    print(f"{d['bpm']} BPM, beat {d['beat']}s, window {start:.2f}-{start + L:.2f}s of {total:.0f}s, "
          f"drop at {d['drop']}s in the edit, {len(d['beats'])} beats, {len(d['hits'])} hits")
    print("drops in song:", ", ".join(f"{x['t']:.1f}s (+{x['db']:.0f}dB)" for x in m["drops"]))
