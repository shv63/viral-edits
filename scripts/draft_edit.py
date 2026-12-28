"""Draft an edit.json from a beat map and scanned clips: cuts on the strongest hits, action peaks on the cuts.

  python draft_edit.py beat.json clips.json --style hype -o edit.json
  python draft_edit.py beat.json clips.json --style talk-drop --intro 3 -o edit.json   # clip #3 is the intro
  python draft_edit.py beat.json clips.json --style velocity --use 4 -o edit.json      # one clip, ramped
  python draft_edit.py beat.json clips.json --style cinematic --order 7,2,9,4 -o edit.json

A draft gets the timing right. It cannot know the story: reorder and swap shots before the final render.
Shot lengths come from the measured edits in references/benchmarks.json.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from common import die

# Target shot length (s) before and after the drop, look, effects on the drop, on strong cuts, on other cuts.
STYLES = {
    "hype": dict(pre=1.5, post=0.62, look="vivid", drop=["flash", "punch", "shake"], strong=["punch", "shake"],
                 weak=[], ramp="in"),
    "talk-drop": dict(pre=99, post=0.65, look="phonk", drop=["flash", "punch", "shake", "rgb"], strong=["punch"],
                      weak=[], ramp="in"),
    "velocity": dict(pre=2.2, post=1.0, look="vivid", drop=["flash", "punch", "shake"], strong=["flash", "shake"],
                     weak=["blur"], ramp="slow-hit"),
    "showcase": dict(pre=1.2, post=0.95, look="vivid", drop=["punch"], strong=["zoom_in"], weak=["zoom_in"], ramp=0.6),
    "cinematic": dict(pre=2.8, post=1.6, look="film", drop=["punch"], strong=["zoom_in"], weak=["zoom_in"], ramp=0.6),
}
LEAD = 0.033  # cuts in popular edits sit slightly before the sound, never after it


def place_cuts(b, st, length):
    """Walk the song choosing, inside each allowed window, the hit that is loudest and closest to the target length."""
    beats = np.array(b["beats"])
    marks = {round(t, 3): 0.12 for t in beats}
    for h in b["hits"]:
        near = [m for m in marks if abs(m - h["t"]) < 0.06]
        for m in near:
            del marks[m]
        marks[h["t"]] = h["s"] + (0.25 if near else 0)  # a hit on the grid beats a stray one
    for t in b["bars"]:
        for m in marks:
            if abs(m - t) < 0.06:
                marks[m] += 0.15
    drop = b["drop"]
    ts = np.array(sorted(marks))
    sc = np.array([marks[t] for t in ts])
    cuts, t = [], 0.0
    while True:
        pre = drop is not None and t < drop - 0.05
        want = st["pre"] if pre else st["post"]
        stop = drop if pre else length
        ok = (ts > t + want * 0.55) & (ts < t + want * 1.7) & (ts < stop - (0.45 * min(want, 2) if pre else 0.4))
        if not ok.any():
            nxt = ts[(ts > t + 0.2) & (ts < stop - 0.4)]
            if pre:
                t = drop
                cuts.append((t, 2.0))
                continue
            if not len(nxt) or nxt[0] - t > want * 3:
                break
            k = int(np.flatnonzero(ts == nxt[0])[0])
        else:
            i = np.flatnonzero(ok)
            k = i[np.argmax(sc[i] - 0.45 * np.abs(np.log(np.maximum(ts[i] - t, 0.05) / want)))]
        t = float(ts[k])
        cuts.append((t, float(sc[k])))
    return cuts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("beat")
    ap.add_argument("clips")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--style", choices=STYLES, default="hype")
    ap.add_argument("--size", default="1080x1920")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--look")
    ap.add_argument("--order", help="comma separated clip ids to use, in this order")
    ap.add_argument("--intro", type=int, help="clip id to hold before the drop (talk-drop)")
    ap.add_argument("--use", type=int, help="clip id to use for every shot (velocity)")
    a = ap.parse_args()
    b = json.loads(Path(a.beat).read_text(encoding="utf-8"))
    clips = {c["id"]: c for c in json.loads(Path(a.clips).read_text(encoding="utf-8"))}
    st = STYLES[a.style]
    length = b["length"]
    if a.style == "talk-drop" and b["drop"] is None:
        die("talk-drop needs a drop in the window; run beatmap.py with another --start or --length")
    cuts = place_cuts(b, st, length)
    times = [(0.0, 0.0)] + cuts
    ends = [t for t, _ in cuts] + [length]
    ids = [int(x) for x in a.order.split(",")] if a.order else None
    for i in (ids or []) + [x for x in (a.intro, a.use) if x is not None]:
        if i not in clips:
            die(f"clip id {i} is not in {a.clips}")
    W, H = map(int, a.size.split("x"))

    # Best clips go to the drop and the opening, because those two moments decide whether people stay.
    pool = sorted((c for c in clips.values() if c["id"] != a.intro), key=lambda c: -c["score"])
    if ids:
        pick = [clips[ids[i % len(ids)]] for i in range(len(times))]
    elif a.use is not None:
        pick = [clips[a.use]] * len(times)
    else:
        di = next((i for i, (t, _) in enumerate(times) if b["drop"] is not None and abs(t - b["drop"]) < 1e-6), None)
        prio = [i for i in (di, 0) if i is not None]
        prio = list(dict.fromkeys(prio)) + [i for i in range(len(times)) if i not in prio]
        pick, used, prev = [None] * len(times), {}, {}
        for n, i in enumerate(prio):
            need = ends[i] - times[i][0]
            nb = [pick[j]["src"] + str(pick[j]["start"]) for j in (i - 1, i + 1) if 0 <= j < len(times) and pick[j]]
            best = max(pool, key=lambda c: c["score"] - 2.5 * used.get(c["id"], 0)
                       - 3 * (c["src"] + str(c["start"]) in nb) - 1.2 * (c["end"] - c["start"] < need * 0.6))
            pick[i] = best
            used[best["id"]] = used.get(best["id"], 0) + 1
    if a.intro is not None:
        for i, (t, _) in enumerate(times):
            if b["drop"] is not None and t < b["drop"] - 0.05:
                pick[i] = clips[a.intro]

    shots, seen, warn = [], {}, 0
    for i, ((t, s), t1, c) in enumerate(zip(times, ends, pick)):
        isdrop = b["drop"] is not None and abs(t - b["drop"]) < 1e-6
        pre = b["drop"] is not None and t < b["drop"] - 0.05
        at = 0.0 if i == 0 else round(t - LEAD, 3)
        L = t1 - t
        avail = c["end"] - c["start"]
        x = {"at": at, "src": c["src"], "clip": c["id"], "focus": c["focus"]}
        if c.get("trim_bars"):
            x["trim_bars"] = c["trim_bars"]
        hold = pre and a.style == "talk-drop"
        if hold:
            x.update({"in": c["start"], "speed": 1, "fx": ["zoom_in"], "volume": 1.0})
            if avail < L:
                print(f"  note: intro clip #{c['id']} is {avail:.1f}s but {L:.1f}s is needed; shorten --lead in beatmap.py")
        elif a.use is not None:
            step = avail / max(1, len(times))
            mid = c["start"] + step * (i + 0.5)
            x.update({"hit": round(mid, 2), "hit_at": round(t + L / 2, 3), "speed": st["ramp"]})
        else:
            n = seen.get(c["id"], 0)
            seen[c["id"]] = n + 1
            sp = 0.6 if pre and st["ramp"] == "in" else st["ramp"]
            mean = 1.2 if sp == "in" else 1.5 if sp == "slow-hit" else sp
            if L * mean > avail:  # not enough footage: slow it down rather than freeze or run into the next shot
                sp = round(max(0.25, avail / L * 0.95), 2)
            hit = c["hit"] if n == 0 else c["start"] + (0.15 + 0.3 * n) % 0.8 * avail
            mean = sp if isinstance(sp, float) else mean
            hit = min(max(hit, c["start"] + 0.15), max(c["start"] + 0.15, c["end"] - L * mean))
            x.update({"hit": round(hit, 2), "hit_at": round(t, 3), "speed": sp})
            warn += n > 0
        fx = st["drop"] if isdrop else [] if i == 0 else st["strong"] if s > 0.6 else st["weak"]
        if not hold:
            x["fx"] = [f if f in ("zoom_in", "zoom_out") else {"type": f, "at": round(t, 3)} for f in fx]
        shots.append(x)
    e = {"size": [W, H], "fps": a.fps, "end": round(length, 3), "music": b["song"], "music_start": b["music_start"],
         "look": a.look or st["look"], "drop": b["drop"], "shots": shots, "texts": [],
         "sfx": [{"at": b["drop"], "file": "impact", "gain_db": -12}] if b["drop"] else []}
    if a.style == "talk-drop":
        e["duck"] = [{"from": 0, "to": round(b["drop"] - 0.4, 2), "gain_db": -12}]
    Path(a.out).write_text(json.dumps(e, indent=1), encoding="utf-8")
    print(f"{a.style}: {len(shots)} shots in {length:.1f}s, drop at {b['drop']}, {len(set(c['id'] for c in pick))} different "
          f"clips -> {a.out}" + (f"\n  note: {warn} shots reuse a clip; more footage would help" if warn else ""))


if __name__ == "__main__":
    main()
