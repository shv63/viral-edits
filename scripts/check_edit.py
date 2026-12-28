"""Check a finished edit: technical problems, timing against the music, and how it compares with popular edits.

  python check_edit.py out.mp4 --edit edit.json --style talk_drop --sheet out.jpg

FAIL = fix before posting. NOTE = judge it yourself; being outside the usual range can be a choice.
"""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np

from analyze_edit import analyze, sheet
from common import frames, need, probe

BENCH = Path(__file__).resolve().parent.parent / "references" / "benchmarks.json"


def detect(path, vf, key):
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vf", vf, "-an", "-f", "null", "-"],
                       capture_output=True)
    return [l for l in p.stderr.decode("utf-8", "replace").splitlines() if key in l]


def strobe(path):
    """Most light/dark flashes in any one second, by the WCAG 2.3.1 general flash rule.

    A flash is a pair of opposite changes of 10% or more of full relative luminance with the darker side below 0.80,
    happening over more than a quarter of the picture at once. Dark footage can dip hard and stay under it.
    """
    fr = frames(path, 60, 64)
    x = fr[..., ::-1].astype(np.float32) / 255
    lin = np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
    y = (lin @ np.array([0.2126, 0.7152, 0.0722], np.float32)).reshape(len(fr), -1)
    ref, way, turns = y[0].copy(), np.zeros(y.shape[1], int), []
    for v in y:  # per pixel: follow the last extreme, note each reversal of 0.1 or more
        d = v - ref
        turn = (np.abs(d) >= 0.1) & (np.minimum(v, ref) < 0.8) & (np.sign(d) != way)
        turns.append(turn)
        way = np.where(turn, np.sign(d), way).astype(int)
        ref = np.where(turn | (d * way > 0), v, ref)
    share = np.array(turns).mean(1)
    hit = np.flatnonzero(np.convolve(share, np.ones(2), "same") > 0.25)
    ev = [i for k, i in enumerate(hit) if k == 0 or i - hit[k - 1] > 1]
    return max((sum(i <= j < i + 60 for j in ev) // 2 for i in ev), default=0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--edit", help="edit.json it was rendered from")
    ap.add_argument("--style", default="all", help="all, talk_drop, showcase, velocity, cinematic or lyric")
    ap.add_argument("--sheet")
    a = ap.parse_args()
    need("ffmpeg", "ffprobe")
    bench = json.loads(BENCH.read_text(encoding="utf-8"))
    style = a.style.replace("-", "_")
    B = bench.get(style) or bench["all"]
    r, i = analyze(a.video), probe(a.video)
    fails = 0

    def say(ok, msg, hard=True):
        global fails
        fails += (not ok) and hard
        print(("ok   " if ok else "FAIL " if hard else "NOTE ") + msg)

    say(min(i["width"], i["height"]) >= 1080, f"resolution {i['width']}x{i['height']}", hard=False)
    say(i["has_audio"], "has audio")
    for l in detect(a.video, "blackdetect=d=0.4:pix_th=0.06", "black_start"):
        s = float(l.split("black_start:")[1].split()[0])
        say(s > r["duration"] - 1.5, f"black picture at {s:.2f}s" + (" (dead air at the start loses viewers)" if s < 0.5 else ""),
            hard=s < 0.5)
    for l in detect(a.video, "scale=320:-2,freezedetect=n=0.0008:d=0.5", "freeze_start"):
        say(False, f"frozen picture from {float(l.split('freeze_start:')[1]):.2f}s: clip ran out?", hard=True)
    if r.get("true_peak") is not None:
        say(r["true_peak"] <= 0.0, f"true peak {r['true_peak']} dBTP (above 0 distorts)")
        say(-15 <= r["lufs"] <= -7, f"loudness {r['lufs']} LUFS (popular edits: {B['lufs'][0]} to {B['lufs'][2]})", hard=False)
    fl = np.array(r["flash_times"])
    worst = max([int(((fl >= t) & (fl < t + 1)).sum()) for t in fl], default=0)
    say(worst <= 3, f"at most {worst} flashes in any second (more than 3 can trigger seizures)")
    n = strobe(a.video)
    say(n <= 3, f"strobe: at most {n} full light/dark flashes in any second (WCAG limit 3); lower gate rate or raise level")
    if a.edit:
        e = json.loads(Path(a.edit).read_text(encoding="utf-8"))
        plan = np.array([s["at"] for s in e["shots"][1:]])
        got = np.array(r["cut_times"])
        if len(plan):
            seen = np.array([len(got) > 0 and np.abs(got - t).min() < 0.07 for t in plan])
            say(seen.mean() > 0.6, f"{seen.sum()} of {len(plan)} planned cuts are visible as cuts"
                + ("" if seen.all() else f"; not visible at {[round(float(t), 2) for t in plan[~seen]][:8]}: "
                   "neighbouring shots may look too alike"), hard=False)
        d = e.get("drop")
        if d:
            say(len(got) > 0 and np.abs(got - d).min() < 0.1, f"a cut lands on the drop ({d}s)")
    print()
    for k, name in (("hit_lift", "cuts on strong hits, x chance"), ("cuts_per_s", "cuts per second"),
                    ("cut_rate_before_drop", "cuts/s before drop"), ("cut_rate_after_drop", "cuts/s after drop"),
                    ("shot_median", "median shot (s)"), ("drop_pos", "drop position"), ("flashes_per_10s", "flashes per 10 s"),
                    ("first_cut", "first cut (s)"), ("motion", "motion"), ("sat", "saturation"), ("luma", "brightness"),
                    ("duration", "duration (s)")):
        if r.get(k) is not None and k in B:
            lo, mid, hi = B[k]
            bad = r[k] < lo if k == "hit_lift" else not lo * 0.7 <= r[k] <= hi * 1.4
            say(not bad, f"{name:32s}{r[k]:7.2f}   popular {style}: {lo} - {mid} - {hi}", hard=False)
    if a.sheet:
        sheet(a.video, a.sheet)
        print("\nNow look at", a.sheet)
    print(f"\n{fails} problem(s) to fix." if fails else "\nNo technical problems. The rest is taste: watch it.")
    raise SystemExit(1 if fails else 0)
