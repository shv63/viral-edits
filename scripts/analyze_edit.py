"""Measure how an edit is built: pacing, beat sync, drop, flashes, shake, zoom, speed ramps, colour.

  python analyze_edit.py ref.mp4 [more.mp4 ...] [-o report.json] [--sheet sheet.jpg] [-j 3]
  python analyze_edit.py ref.mp4 --strip 7.2 --sheet strip.jpg   # 24 consecutive frames around 7.2 s

Look at the sheet as well as the numbers: numbers cannot see subject, text or story.
"""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from common import audio, find_cuts, frames, loudness, music, need, probe

FPS = 30


def camera(g):
    """Per-frame global motion: dx, dy (fraction of width), log scale; plus dense motion amount."""
    out, flow = np.zeros((len(g), 3)), np.zeros(len(g))
    w = g.shape[2]
    for i in range(1, len(g)):
        p = cv2.goodFeaturesToTrack(g[i - 1], 80, 0.01, 6)
        flow[i] = np.abs(g[i].astype(np.int16) - g[i - 1]).mean()
        if p is None or len(p) < 8:
            continue
        q, ok, _ = cv2.calcOpticalFlowPyrLK(g[i - 1], g[i], p, None, winSize=(15, 15), maxLevel=2)
        ok = ok.ravel() == 1
        if ok.sum() < 8:
            continue
        m, inl = cv2.estimateAffinePartial2D(p[ok], q[ok], ransacReprojThreshold=1.5)
        if m is None or inl.mean() < 0.4:
            continue
        c = np.array([w / 2, g.shape[1] / 2, 1])
        d = m @ c - c[:2]
        out[i] = d[0] / w, d[1] / w, np.log(max(1e-3, np.hypot(m[0, 0], m[1, 0])))
    return out, flow


def sync(cuts, marks, tol=0.05, lags=np.arange(-0.2, 0.2001, 1 / 60)):
    """How tightly cuts follow a set of audio marks, allowing one constant offset for the whole edit.

    Returns share of cuts on a mark, ratio to random placement (which gets the same lag search, so 1.0
    really means chance), and the lag in seconds (negative = cuts come before the sound).
    """
    if len(cuts) < 5 or len(marks) < 3:
        return None, None, None
    m, c = np.asarray(marks), np.asarray(cuts)

    def best(c):
        h = (np.abs(c[None, :, None] - lags[:, None, None] - m[None, None]).min(2) <= tol).mean(1)
        k = np.flatnonzero(h == h.max())
        return h.max(), lags[k[np.abs(lags[k]).argmin()]]
    real, lag = best(c)
    rng = np.random.default_rng(0)
    rand = np.mean([best(rng.uniform(m[0], m[-1], len(c)))[0] for _ in range(60)])
    return round(float(real), 2), round(float(real / max(rand, 1e-3)), 2), round(float(lag), 3)


def analyze(path):
    info = probe(path)
    fr = frames(path, FPS)
    n = len(fr)
    dur = n / FPS
    g = np.stack([cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in fr])
    luma = g.mean((1, 2))
    cuts = find_cuts(fr, FPS)
    ct = np.array(cuts) / FPS
    shots = np.diff(np.r_[0, ct, dur])
    cam, mot = camera(g)

    # Flash: brightness spikes above both sides, then returns within ~0.3 s.
    flashes, dips = [], []
    for i in range(2, n - 2):
        lo, hi = max(0, i - 8), min(n, i + 9)
        pre, post = luma[lo:i].min(), luma[i + 1:hi].min()
        if luma[i] == luma[max(0, i - 4):i + 5].max() and luma[i] - pre > 45 and luma[i] - post > 35 and luma[i] > 120:
            if not flashes or i - flashes[-1] > 5:
                flashes.append(i)
        if luma[i] < 8 and luma[lo:i].max() > 35 and luma[i + 1:hi].max() > 35 and (not dips or i - dips[-1] > 8):
            dips.append(i)

    is_cut = np.zeros(n, bool)
    for c in cuts:
        is_cut[max(0, c - 1):c + 2] = True
    # Shake: camera offset that keeps reversing direction.
    shake = np.zeros(n)
    for a in (0, 1):
        v = np.where(is_cut, 0, cam[:, a])
        rev = np.r_[0, (np.sign(v[1:]) * np.sign(v[:-1]) < 0) * np.minimum(abs(v[1:]), abs(v[:-1]))]
        shake += np.convolve(rev, np.ones(5) / 5, "same")
    shake_share = float((shake > 0.004).mean())
    zoom_v = np.abs(np.where(is_cut, 0, cam[:, 2]))
    zoom_share = float((np.convolve(zoom_v, np.ones(3) / 3, "same") > 0.012).mean())
    # Speed ramp: motion inside one shot swings by 3x or more.
    ramps = longish = 0
    b = np.r_[0, cuts, n].astype(int)
    for s, e in zip(b[:-1], b[1:]):
        if e - s >= 15:
            m = np.convolve(mot[s + 2:e - 1], np.ones(4) / 4, "valid")
            longish += 1
            if len(m) > 4 and np.percentile(m, 92) > 3 * np.percentile(m, 25) + 1.5:
                ramps += 1

    hsv = np.stack([cv2.cvtColor(f, cv2.COLOR_BGR2HSV) for f in fr[::5]])
    f5 = fr[::5].astype(np.float32)
    bars = (g.max(0) < 24).mean(1) > 0.97
    cols = (g.max(0) < 24).mean(0) > 0.97
    r = {
        "file": Path(path).name, "duration": round(dur, 2), "size": f"{info['width']}x{info['height']}",
        "source_fps": round(info["fps"], 2),
        "picture_aspect": round((~cols).sum() / max(1, (~bars).sum()), 2),
        "cuts": len(cuts), "cuts_per_s": round(len(cuts) / dur, 2),
        "shot_median": round(float(np.median(shots)), 2), "shot_p10": round(float(np.percentile(shots, 10)), 2),
        "shot_max": round(float(shots.max()), 2),
        "first_cut": round(float(ct[0]), 2) if len(ct) else None,
        "cuts_first_3s": int((ct < 3).sum()),
        "flashes_per_10s": round(len(flashes) / dur * 10, 2), "black_dips_per_10s": round(len(dips) / dur * 10, 2),
        "shake_share": round(shake_share, 3), "zoom_share": round(zoom_share, 3),
        "ramp_share": round(ramps / longish, 2) if longish else None,
        "motion": round(float(np.median(mot)), 2),
        "motion_first_1s_ratio": round(float(mot[1:FPS].mean() / (mot[1:].mean() + 1e-6)), 2),
        "luma": round(float(luma.mean()), 1), "sat": round(float(hsv[..., 1].mean()), 1),
        "contrast": round(float(np.mean([np.percentile(x, 95) - np.percentile(x, 5) for x in g[::5]])), 1),
        "warmth_r_minus_b": round(float((f5[..., 2] - f5[..., 0]).mean()), 1),
        "loop_similarity": round(float(np.corrcoef(g[0].ravel(), g[-1].ravel())[0, 1]), 2)
        if g[0].std() > 1 and g[-1].std() > 1 else None,
        "cut_times": [round(float(x), 2) for x in ct],
        "flash_times": [round(i / FPS, 2) for i in flashes],
    }
    if info["has_audio"]:
        y = audio(path)
        if len(y) > 22050 * 4 and np.abs(y).max() > 1e-4:
            m = music(y)
            grid = np.array(m["beats"])
            half = np.sort(np.r_[grid, (grid[1:] + grid[:-1]) / 2]) if len(grid) > 1 else grid
            strong = [t for t, s in zip(m["hits"], m["hit_strength"]) if s > 0.3]
            on_b, lift_b, lag_b = sync(ct, half)
            on_h, lift_h, lag_h = sync(ct, strong)
            d = m["drop"]
            lufs, peak = loudness(path)
            rms = m["rms"]
            r.update(bpm=round(m["bpm"], 1), drop=round(d, 2) if d else None,
                     drop_jump_db=round(m["drop_jump_db"], 1), drop_pos=round(d / dur, 2) if d else None,
                     cuts_on_half_beat=on_b, half_beat_lift=lift_b, cut_lag_vs_beat=lag_b,
                     cuts_on_hit=on_h, hit_lift=lift_h, cut_lag_vs_hit=lag_h,
                     lufs=lufs, true_peak=peak,
                     audio_starts_at=round(float(m["rms_t"][np.argmax(rms > 0.1 * rms.max())]), 2))
            if len(ct) and len(grid) > 1:
                r["beats_per_shot"] = round(float(np.median(shots) / np.median(np.diff(grid))), 2)
            if d and 2 < d < dur - 2:
                r["cut_rate_before_drop"] = round(float((ct < d).sum() / d), 2)
                r["cut_rate_after_drop"] = round(float((ct >= d - 0.05).sum() / (dur - d)), 2)
                r["cut_within_100ms_of_drop"] = bool(len(ct) and np.abs(ct - d).min() <= 0.1)
                k = int(d * FPS)
                r["motion_after_vs_before_drop"] = round(float(mot[k:].mean() / (mot[1:k].mean() + 1e-6)), 2)
    return r


def label(img, text):
    cv2.putText(img, text, (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, text, (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 255, 255), 1, cv2.LINE_AA)
    return img


def sheet(path, out, strip=None, cells=30, cols=6, w=240):
    if strip is not None:
        start = max(0, strip - 12 / FPS)
        fr, off = frames(path, FPS, w, start, 24 / FPS), start
        idx = range(len(fr))
    else:
        fr, off = frames(path, FPS, w), 0
        b = [0] + find_cuts(fr, FPS) + [len(fr)]
        idx = [min(s + max(2, (e - s) // 3), e - 1) for s, e in zip(b[:-1], b[1:])]
        if len(idx) > cells:  # keep the opening, thin out the rest evenly
            idx = idx[:6] + [idx[i] for i in np.linspace(6, len(idx) - 1, cells - 6).astype(int)]
        elif len(idx) < 12:
            idx = sorted(set(idx) | set(np.linspace(0, len(fr) - 1, 18).astype(int)))
    im = [label(fr[i].copy(), f"{off + i / FPS:.2f}s") for i in idx]
    im += [np.zeros_like(im[0])] * (-len(im) % cols)
    cv2.imwrite(str(out), np.vstack([np.hstack(im[i:i + cols]) for i in range(0, len(im), cols)]),
                [cv2.IMWRITE_JPEG_QUALITY, 82])


def safe(p):
    try:
        cv2.setNumThreads(1)
        return analyze(p)
    except (Exception, SystemExit) as e:
        return {"file": Path(p).name, "error": str(e)[:300]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("videos", nargs="+")
    ap.add_argument("-o", "--out")
    ap.add_argument("--sheet", help="contact sheet path (one video), one frame per shot")
    ap.add_argument("--strip", type=float, help="with --sheet: consecutive frames around this time")
    ap.add_argument("-j", type=int, default=3)
    a = ap.parse_args()
    need("ffmpeg", "ffprobe")
    if a.sheet:
        sheet(a.videos[0], a.sheet, a.strip)
        print("wrote", a.sheet)
        if a.strip is not None:
            raise SystemExit
    if len(a.videos) == 1:
        res = [safe(a.videos[0])]
    else:
        with ProcessPoolExecutor(a.j) as ex:
            res = list(ex.map(safe, a.videos))
    txt = json.dumps(res if len(res) > 1 else res[0], indent=1)
    if a.out:
        Path(a.out).write_text(txt, encoding="utf-8")
        print("wrote", a.out, f"({sum('error' in x for x in res)} failed of {len(res)})")
    else:
        print(txt)
