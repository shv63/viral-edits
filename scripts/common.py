"""Shared helpers: decoding, audio analysis, shot detection. Used by the other scripts."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np

# librosa compiles itself on first use (~18 s). Its default cache can be read-only, so keep our own.
os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(tempfile.gettempdir(), "viral-edits-numba"))

SR = 22050
HOP = 256  # 11.6 ms: finer than one video frame, so beat times are frame accurate


def die(msg):
    sys.exit(f"ERROR: {msg}")


def need(*tools):
    for t in tools:
        if not shutil.which(t):
            die(f"{t} not found on PATH. Run scripts/check_env.py for install commands.")


def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, **kw)
    if p.returncode:
        die(f"{cmd[0]} failed:\n{p.stderr.decode('utf-8', 'replace')[-2500:]}")
    return p


def probe(path):
    p = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    j = json.loads(p.stdout)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    out = {"duration": float(j["format"].get("duration", 0)), "has_audio": a is not None}
    if v:
        n, d = map(int, v["avg_frame_rate"].split("/"))
        w, h = v["width"], v["height"]
        rot = next((abs(int(s["rotation"])) for s in v.get("side_data_list", []) if "rotation" in s), 0)
        if rot % 180 == 90:
            w, h = h, w
        out.update(width=w, height=h, fps=n / d if d else 0)
    return out


def frames(path, fps=30, w=160, start=None, dur=None):
    """Decode to a small BGR uint8 array [n,h,w,3]."""
    info = probe(path)
    if "width" not in info:
        die(f"{path} has no video stream")
    h = max(2, round(info["height"] * w / info["width"] / 2) * 2)
    cmd = ["ffmpeg", "-v", "error", "-threads", "2"]
    if start is not None:
        cmd += ["-ss", str(start)]
    if dur is not None:
        cmd += ["-t", str(dur)]
    cmd += ["-i", str(path), "-map", "0:v:0", "-vf", f"fps={fps},scale={w}:{h}:flags=area",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    raw = run(cmd).stdout
    n = len(raw) // (w * h * 3)
    return np.frombuffer(raw[: n * w * h * 3], np.uint8).reshape(n, h, w, 3)


def audio(path, start=None, dur=None):
    cmd = ["ffmpeg", "-v", "error"]
    if start is not None:
        cmd += ["-ss", str(start)]
    if dur is not None:
        cmd += ["-t", str(dur)]
    cmd += ["-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(run(cmd).stdout, np.float32)


def loudness(path):
    """Integrated LUFS and true peak via ffmpeg ebur128."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0",
                        "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True)
    t = p.stderr.decode("utf-8", "replace").split("Summary:")[-1]
    val = lambda key: next((float(l.split()[1]) for l in t.splitlines()
                            if l.strip().startswith(key) and l.split()[1] not in ("-inf", "nan")), None)
    return val("I:"), val("Peak:")


def music(y):
    """Beats, strong hits and the drop. Times in seconds."""
    import librosa
    env = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP, aggregate=np.median)
    tempo, bf = librosa.beat.beat_track(onset_envelope=env, sr=SR, hop_length=HOP)
    t = lambda f: librosa.frames_to_time(f, sr=SR, hop_length=HOP)
    pk = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP)
    st = env[pk] / (env.max() + 1e-9) if len(pk) else np.array([])
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=HOP)) ** 2
    fr = librosa.fft_frequencies(sr=SR, n_fft=2048)
    low, full = S[fr < 150].sum(0), S.sum(0)
    # Drop = biggest sustained jump in energy (2 s after vs 2 s before), bass weighted.
    n = int(2 * SR / HOP)
    drop, jump, drops = None, 0.0, []
    if len(full) > 3 * n:
        def step(x):
            c = np.cumsum(np.r_[0, x])
            i = np.arange(n, len(x) - n)
            e = lambda s: 10 * np.log10(s / n + 1e-6 * x.max() + 1e-12)
            return i, e(c[i + n] - c[i]) - e(c[i] - c[i - n])
        i, a = step(low)
        _, b = step(full)
        sc = 0.6 * a + 0.4 * b
        k = int(np.argmax(sc))
        drop, jump = float(t(i[k])), float(sc[k])

        def snap(x):  # to the nearest strong hit, so the reveal lands on the transient
            near = [(abs(t(p) - x) - 0.25 * s, float(t(p))) for p, s in zip(pk, st) if abs(t(p) - x) < 0.35]
            return min(near)[1] if near else x

        def edge(x):  # the 2 s windows find the region; the drop itself is the sharpest rise inside it
            q = int(0.4 * SR / HOP)
            c = np.cumsum(np.r_[0, full + 3 * low])
            j = np.arange(max(q, int((x - 0.6) * SR / HOP)), min(len(full) - q, int((x + 2.4) * SR / HOP)))
            if not len(j):
                return x
            fl = 0.02 * (c[-1] / len(full)) * q  # floor, so near silence does not count as a huge rise
            return float(t(j[int(np.argmax(np.log((c[j + q] - c[j] + fl) / (c[j] - c[j - q] + fl))))]))
        drop = snap(edge(drop))
        left = sc.copy()
        while len(drops) < 4 and left.max() > 2:  # other candidates, at least 6 s apart
            q = int(np.argmax(left))
            drops.append({"t": round(snap(edge(float(t(i[q])))), 2), "db": round(float(left[q]), 1)})
            left[max(0, q - 3 * n):q + 3 * n] = -99
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=HOP)[0]
    return {"bpm": float(np.atleast_1d(tempo)[0]), "beats": [float(x) for x in t(bf)],
            "hits": [float(x) for x in t(pk)], "hit_strength": [float(x) for x in st],
            "drop": drop, "drop_jump_db": jump, "drops": drops, "rms": rms, "rms_t": t(np.arange(len(rms)))}


def _norm(f):
    f = f - f.mean((1, 2), keepdims=True)
    return f / (np.sqrt((f ** 2).mean((1, 2), keepdims=True)) + 4.0)


def find_cuts(fr, fps=30):
    """Frame indices that start a new shot.

    Compares brightness-normalised frames, so a flash or a fade on the same shot is not a cut,
    and requires the picture to stay different across a wider gap, so one-frame glitches are not either.
    """
    import cv2
    g = np.stack([cv2.GaussianBlur(cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (48, 48),
                  interpolation=cv2.INTER_AREA), (5, 5), 0) for f in fr]).astype(np.float32)
    z = _norm(g)
    ncc = lambda a, b: (a * b).mean((1, 2))
    n = len(z)
    if n < 6:
        return []
    hist = np.stack([cv2.calcHist([cv2.cvtColor(f, cv2.COLOR_BGR2HSV)], [0, 1], None, [16, 8],
                    [0, 180, 0, 256]).ravel() for f in fr])
    hist = hist / hist.sum(1, keepdims=True)
    d1 = np.r_[0, 1 - ncc(z[:-1], z[1:])]
    h1 = np.r_[0, 0.5 * np.abs(np.diff(hist, axis=0)).sum(1)]
    s = d1 + 0.7 * h1
    cuts = []
    for i in range(1, n):
        a, b = max(0, i - 7), min(n, i + 8)
        around = np.r_[s[a:max(a, i - 1)], s[i + 2:b]]
        base = np.median(around) if len(around) else 0
        if s[i] < 0.35 or s[i] < base * 2.2 + 0.18 or s[i] < s[max(0, i - 2):i + 3].max():
            continue
        p, q = max(0, i - 2), min(n - 1, i + 2)
        wide = (1 - ncc(z[p:p + 1], z[q:q + 1])[0]) + 0.7 * 0.5 * np.abs(hist[p] - hist[q]).sum()
        if wide > 0.33 and (not cuts or i - cuts[-1] >= 3):
            cuts.append(i)
    return cuts
