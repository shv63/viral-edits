"""Turn raw footage into a list of usable moments, with a contact sheet to choose from.

  python scan_clips.py folder_or_files... -o clips.json --sheet clips.jpg [--aspect 9:16] [--top 40]
  python scan_clips.py movie.mkv --from 600 --to 1500 -o clips.json --sheet clips.jpg

Each moment: id, src, start, end, hit (peak of the action, the instant to put on a beat), focus (where to
crop, 0 left - 1 right), motion, sharp, light, score. The sheet shows the hit frame with the crop drawn on it.
"""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from common import die, find_cuts, frames, need, probe

FPS, W = 15, 256
EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".ts"}


def scan(job):
    path, t0, t1, aspect = job
    cv2.setNumThreads(1)
    out = []
    end = min(t1 or 1e9, probe(path)["duration"])
    a = t0
    # Black bars baked into the source: find them once from frames spread over the file.
    dur = end - t0
    probe_f = np.concatenate([frames(path, FPS, W, t0 + dur * q, 0.2)[:1] for q in np.linspace(0.05, 0.9, 12)])
    lit = np.percentile(probe_f.max(3), 90, axis=0) > 26
    ys, xs = np.flatnonzero(lit.mean(1) > 0.1), np.flatnonzero(lit.mean(0) > 0.1)
    H = lit.shape[0]
    y0, y1, x0, x1 = (ys[0], ys[-1] + 1, xs[0], xs[-1] + 1) if len(ys) and len(xs) else (0, H, 0, W)
    trim = None
    if (y1 - y0) < 0.95 * H or (x1 - x0) < 0.95 * W:
        y0, y1, x0, x1 = y0 + (y0 > 0), y1 - (y1 < H), x0 + (x0 > 0), x1 - (x1 < W)
        trim = [round(float(v), 4) for v in (x0 / W, y0 / H, (x1 - x0) / W, (y1 - y0) / H)]
    while a < end - 0.3:  # 60 s chunks keep memory flat on long files
        fr = frames(path, FPS, W, a, min(60, end - a))
        if len(fr) < 4:
            break
        if trim:
            fr = np.ascontiguousarray(fr[:, y0:y1, x0:x1])
        g = np.stack([cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in fr])
        diff = np.abs(np.diff(g.astype(np.int16), axis=0)).astype(np.float32)
        mot = np.r_[0, diff.mean((1, 2))]
        b = [0] + find_cuts(fr, FPS) + [len(fr)]
        for s, e in zip(b[:-1], b[1:]):
            if e - s < 6:
                continue
            for q in range(s, e, FPS * 6):  # split long takes so one clip can give several moments
                z = min(e, q + FPS * 6)
                if z - q < 6:
                    continue
                m = np.convolve(mot[q + 1:z], np.ones(3) / 3, "same")
                k = q + 1 + int(np.argmax(m[1:-1])) + 1 if len(m) > 4 else (q + z) // 2
                im = g[k]
                sharp = float(np.median([cv2.Laplacian(x, cv2.CV_32F).var() for x in g[q:z:5]]))
                light, con = float(im.mean()), float(im.std())
                score = min(m.mean() / 12, 1) + 0.8 * min(m.max() / (m.mean() + 1) / 4, 1) + min(sharp / 900, 1) \
                    + min(con / 60, 1) - (1.2 if light < 18 or light > 235 else 0)
                out.append(dict(src=str(Path(path).resolve()), start=round(a + q / FPS, 2), end=round(a + z / FPS, 2),
                                hit=round(a + k / FPS, 2), focus=0.5, motion=round(float(m.mean()), 1),
                                peak=round(float(m.max()), 1), sharp=round(sharp), light=round(light), score=round(float(score), 2), trim_bars=trim, _im=fr[k].copy()))
        a += 60
    return out


def distinct(clips, top):
    """Best first, skipping moments that look the same as one already kept."""
    keep, sig = [], []
    for c in sorted(clips, key=lambda c: -c["score"]):
        v = cv2.resize(cv2.GaussianBlur(c["_im"], (0, 0), 4), (24, 14), interpolation=cv2.INTER_AREA).astype(np.float32)
        v = (v - v.mean()).ravel()
        v /= np.linalg.norm(v) + 1e-6
        if all(float(v @ o) < 0.80 for o in sig):
            keep.append(c)
            sig.append(v)
        if len(keep) == top:
            break
    return keep


def set_focus(clips, aspect):
    """Centre the crop on the subject. Uses a small subject-detection model when rembg is installed."""
    try:
        from rembg import new_session, remove
        ses = new_session("u2netp")  # 5 MB, downloaded once
    except Exception as e:
        ses = None
        print(f"  note: no subject model ({type(e).__name__}), crop follows detail only; check the boxes on the sheet")
    for c in clips:
        im = c["_im"]
        h, w = im.shape[:2]
        cw = aspect * h / w
        if cw >= 1:
            continue
        col = np.abs(cv2.Laplacian(cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (0, 0), 1.5), cv2.CV_32F)).sum(0)
        col = col / (col.sum() + 1e-6)
        if ses:
            m = np.asarray(remove(im[..., ::-1].copy(), session=ses, only_mask=True), np.float32)
            m[m < 90] = 0
            m = m.reshape(h, w)
            if m.sum() > 255 * h * w * 0.01:
                m[: h // 2] *= 1.6  # favour heads over legs
                col = 0.12 * col + m.sum(0) / m.sum()
        n = max(1, int(cw * w))
        got = np.convolve(col, np.hanning(n + 2)[1:-1], "valid")
        c["focus"] = round(float(np.argmax(got)) / max(1, len(got) - 1), 2)


def sheet(clips, out, aspect, cols=6, w=250):
    ims = []
    for c in clips:
        k = min(w / c["_im"].shape[1], 150 / c["_im"].shape[0])
        im = cv2.resize(c["_im"], None, fx=k, fy=k)
        h, iw = im.shape[:2]
        cw = min(iw, int(h * aspect))
        x = int((iw - cw) * c["focus"])
        cv2.rectangle(im, (x, 0), (x + cw - 1, h - 1), (0, 255, 255), 1)
        box = np.zeros((170, w, 3), np.uint8)
        box[:h, :iw] = im
        cv2.putText(box, f"#{c['id']} {Path(c['src']).stem[:12]} hit {c['hit']}", (3, 165), 0, 0.4, (0, 255, 255), 1, cv2.LINE_AA)
        ims.append(box)
    ims += [np.zeros_like(ims[0])] * (-len(ims) % cols)
    cv2.imwrite(str(out), np.vstack([np.hstack(ims[i:i + cols]) for i in range(0, len(ims), cols)]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--sheet")
    ap.add_argument("--aspect", default="9:16")
    ap.add_argument("--top", type=int, default=48)
    ap.add_argument("--from", dest="t0", type=float, default=0)
    ap.add_argument("--to", dest="t1", type=float)
    ap.add_argument("-j", type=int, default=3)
    a = ap.parse_args()
    need("ffmpeg", "ffprobe")
    x, y = map(float, a.aspect.split(":"))
    files = []
    for p in map(Path, a.inputs):
        files += sorted(f for f in p.rglob("*") if f.suffix.lower() in EXT) if p.is_dir() else [p]
    if not files:
        die("no video files found")
    with ProcessPoolExecutor(min(a.j, len(files))) as ex:
        clips = [c for r in ex.map(scan, [(str(f), a.t0, a.t1, x / y) for f in files]) for c in r]
    if not clips:
        die("no usable moments found (is the footage shorter than half a second?)")
    clips = distinct(clips, a.top)
    set_focus(clips, x / y)
    clips.sort(key=lambda c: (c["src"], c["start"]))
    clips = [{"id": i, **c} for i, c in enumerate(clips)]
    if a.sheet:
        sheet(clips, a.sheet, x / y)
    out = [{k: v for k, v in c.items() if k != "_im" and v is not None} for c in clips]
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"{len(clips)} moments from {len(files)} file(s) -> {a.out}" + (f", look at {a.sheet}" if a.sheet else ""))
