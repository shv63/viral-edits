"""Render an edit.json timeline to a finished MP4.

  python render_edit.py edit.json -o out.mp4             # full quality
  python render_edit.py edit.json -o draft.mp4 --preview # half size, for checking timing
  python render_edit.py edit.json -o part.mp4 --preview --range 6 10

The timeline format is documented in references/edit-json.md.
"""
import argparse
import json
import os
import subprocess
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from common import die, need, probe, run

ASR = 48000

LOOKS = {  # contrast, saturation, gamma (<1 darkens mids), warmth, bloom, vignette, grain, sharpen
    "none": {},
    "clean": dict(contrast=1.06, sat=1.10, sharpen=0.25),
    "vivid": dict(contrast=1.14, sat=1.32, bloom=0.10, sharpen=0.40, vignette=0.10),
    "phonk": dict(contrast=1.26, sat=1.12, gamma=0.84, warmth=-7, bloom=0.22, vignette=0.32, grain=5, sharpen=0.35),
    "film": dict(contrast=1.05, sat=0.90, warmth=8, bloom=0.14, vignette=0.18, grain=7, lift=8),
    "dream": dict(contrast=0.96, sat=1.08, warmth=5, bloom=0.42, vignette=0.12, lift=8),
    "bw": dict(contrast=1.25, sat=0.0, gamma=0.92, vignette=0.28, grain=7, sharpen=0.3),
}
RAMPS = {  # [position in shot 0..1, speed]
    "in": [[0, 3.2], [0.35, 0.9], [1, 0.45]],              # arrive fast, settle into slow motion
    "out": [[0, 0.45], [0.6, 0.9], [1, 3.2]],              # hang, then rush into the next cut
    "slow-hit": [[0, 2.6], [0.4, 0.4], [0.65, 0.4], [1, 2.6]],  # velocity edit: rush, hang, rush
}
FX = {"punch": (0.14, 0.13), "shake": (0.022, 0.16), "flash": (0.75, 0.07), "rgb": (0.012, 0.12),
      "whip": (0.45, 0.07), "blur": (26, 0.09), "zoom_in": (0.10, 0), "zoom_out": (0.10, 0),
      "dark": (1.0, 0.10), "spin": (9, 0.10)}  # default amp, decay seconds


# ---------- timeline ----------

def load(path):
    e = json.loads(Path(path).read_text(encoding="utf-8"))
    base = Path(path).resolve().parent
    fix = lambda p: str(p if os.path.isabs(p) else base / p)
    e.setdefault("size", [1080, 1920])
    e.setdefault("fps", 60)
    e.setdefault("look", "clean")
    shots = e.get("shots") or die("edit.json has no shots")
    if "end" not in e:
        die('edit.json needs "end" (total length in seconds)')
    for i, s in enumerate(shots):
        s["i"], s["src"] = i, s["src"] if s["src"] == "black" else fix(s["src"])
        if s["src"] != "black" and not Path(s["src"]).exists():
            die(f"shot {i}: file not found: {s['src']}")
        s["t1"] = shots[i + 1]["at"] if i + 1 < len(shots) else e["end"]
        if s["t1"] - s["at"] < 1 / e["fps"]:
            die(f"shot {i} at {s['at']}s is shorter than one frame or out of order")
    if shots[0]["at"] != 0:
        die("the first shot must start at 0")
    if e.get("music"):
        e["music"] = fix(e["music"])
        if not Path(e["music"]).exists():
            die(f"music not found: {e['music']}")
    for i, x in enumerate(e.get("texts", [])):
        if "words" in x:
            load_words(x, i)
        if "box" in x and (len(x["box"]) != 4 or "words" in x):
            die(f"text {i}: box needs [x,y,w,h] and plain text")
        if x.get("blend", "normal") not in ("normal", "invert"):
            die(f"text {i}: blend must be normal or invert")
    for i, x in enumerate(e.get("insets", [])):
        x["src"] = fix(x["src"])
        if not Path(x["src"]).exists():
            die(f"inset {i}: file not found: {x['src']}")
        if x.get("matte"):
            x["matte"] = fix(x["matte"])
            if not Path(x["matte"]).exists():
                die(f"inset {i}: matte not found: {x['matte']}")
        x["i"] = f"inset {i}"
        x.setdefault("end", next((s["t1"] for s in shots if s["at"] <= x["at"] < s["t1"]), e["end"]))
        if len(x.get("box", [])) != 4 or x["end"] <= x["at"]:
            die(f"inset {i}: needs box [x,y,w,h] and an end after its at")
        if ("box_to" in x) != ("grow" in x):
            die(f"inset {i}: box_to and grow [from, to] go together")
        if x.get("masked") and "mask" not in e:
            die(f"inset {i}: masked needs a top-level mask")
    for g in e.get("gate", []):
        if g.get("mode", "strobe") not in ("strobe", "flicker") or "from" not in g or "to" not in g:
            die("gate needs from, to and mode strobe or flicker")
    for x in e.get("sfx", []):
        if x["file"] not in SFX:
            x["file"] = fix(x["file"])
    return e


def speed_curve(s, n, fps):
    """Source time for each of n output frames, honouring speed and the hit anchor."""
    sp = s.get("speed", 1)
    if isinstance(sp, str):
        sp = RAMPS.get(sp) or die(f"shot {s['i']}: unknown ramp '{sp}'. Use one of {list(RAMPS)}")
    x = np.linspace(0, 1, n)
    if isinstance(sp, (int, float)):
        v = np.full(n, float(sp))
    else:
        k = np.array(sp, float)
        j = np.clip(np.searchsorted(k[:, 0], x, "right") - 1, 0, len(k) - 2)
        u = np.clip((x - k[j, 0]) / np.maximum(k[j + 1, 0] - k[j, 0], 1e-6), 0, 1)
        u = u * u * (3 - 2 * u)
        v = k[j, 1] + (k[j + 1, 1] - k[j, 1]) * u
    if v.min() < 0:
        die(f"shot {s['i']}: negative speed is not supported")
    t = np.r_[0, np.cumsum(v)[:-1]] / fps
    if "hit" in s:  # this source moment lands exactly at hit_at on the timeline
        k = int(np.clip(round((s.get("hit_at", s["at"]) - s["at"]) * fps), 0, n - 1))
        t += s["hit"] - t[k]
    else:
        t += s.get("in", 0)
    return t, v


# ---------- picture ----------

class Reader:
    """Forward-only frame source with random access inside a small moving window."""

    def __init__(self, s, t0, t1, W, H):
        info = probe(s["src"])
        self.fps = min(info["fps"] or 30, 60)
        self.dur = info["duration"]
        lead = min(0.0, t0)
        self.t0 = max(0, t0)
        if lead < -0.05 or t1 > self.dur + 0.1:
            print(f"  warning: shot {s['i']} needs {t0:.2f}-{t1:.2f}s but {Path(s['src']).name} is "
                  f"{self.dur:.2f}s long; the edge frame will freeze")
        self.W, self.H = W, H
        fx, fy = s.get("focus", [0.5, 0.5]) if isinstance(s.get("focus", 0.5), list) else (s.get("focus", 0.5), 0.5)
        crop = f"crop='min(iw,ih*{W}/{H})':'min(ih,iw*{H}/{W})':(iw-ow)*{fx}:(ih-oh)*{fy},scale={W}:{H}:flags=lanczos"
        fit = s.get("fit", "crop")
        pre = f"fps={self.fps}"
        if s.get("trim_bars"):  # source picture area as x,y,w,h fractions
            x, y, w, h = s["trim_bars"]
            pre += f",crop=iw*{w}:ih*{h}:iw*{x}:ih*{y}"
        if fit == "crop":
            vf = f"[0:v:0]{pre},{crop}"
        elif fit == "bars":
            vf = f"[0:v:0]{pre},scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,pad={W}:{H}:-1:-1"
        elif fit == "blur":
            vf = (f"[0:v:0]{pre},split[a][b];[a]{crop},scale={W // 8}:{H // 8},gblur=6,scale={W}:{H},"
                  f"eq=brightness=-0.12[bg];[b]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos[fg];"
                  f"[bg][fg]overlay=(W-w)/2:(H-h)/2")
        else:
            die(f"shot {s['i']}: fit must be crop, bars or blur")
        self.p = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-threads", "2", "-ss", f"{self.t0:.4f}", "-i", s["src"], "-filter_complex", vf,
             "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.buf, self.n, self.last = {}, 0, None

    def get(self, i):
        i = max(0, i)
        while self.n <= i:
            b = self.p.stdout.read(self.W * self.H * 3)
            if len(b) < self.W * self.H * 3:
                if self.last is None:
                    die("no frames decoded: " + self.p.stderr.read().decode("utf-8", "replace")[-400:])
                return self.last
            self.last = np.frombuffer(b, np.uint8).reshape(self.H, self.W, 3)
            self.buf[self.n] = self.last
            self.buf.pop(self.n - 9, None)
            self.n += 1
        return self.buf.get(i, self.last)

    def close(self):
        self.p.kill()
        self.p.wait()


_dis = None
_pair = {}


def between(a, b, u, key):
    """Optical-flow in-between frame, so slow motion is smooth instead of stuttering."""
    global _dis
    if _dis is None:
        _dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    h, w = a.shape[:2]
    if _pair.get("k") != key:
        k = 270 / min(w, h)
        sm = [cv2.cvtColor(cv2.resize(x, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY) for x in (a, b)]
        cut = np.abs(sm[0].astype(np.int16) - sm[1]).mean() > 38
        f = None
        if not cut:
            f = [cv2.resize(cv2.GaussianBlur(_dis.calc(*p, None), (0, 0), 2), (w, h)) / k for p in (sm, sm[::-1])]
        _pair.update(k=key, f=f)
    if _pair["f"] is None:
        return a if u < 0.5 else b
    gx, gy = grid(w, h)
    fab, fba = _pair["f"]
    warp = lambda im, f, t: cv2.remap(im, gx - f[..., 0] * t, gy - f[..., 1] * t, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return cv2.addWeighted(warp(a, fab, u), 1 - u, warp(b, fba, 1 - u), u, 0)


@lru_cache(2)
def grid(w, h):
    x, y = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return x, y


@lru_cache(4)
def vignette(w, h, k):
    x, y = grid(w, h)
    r = ((x / w - 0.5) ** 2 + (y / h - 0.5) ** 2) / 0.5
    return cv2.merge([np.clip(1 - k * r ** 1.2 * 1.6, 0, 1).astype(np.float32)] * 3)


@lru_cache(4)
def grain_tiles(w, h, k):
    rng = np.random.default_rng(1)
    return [cv2.cvtColor(np.clip(128 + cv2.resize(rng.normal(0, k, (h * 2 // 3, w * 2 // 3)).astype(np.float32), (w, h)), 0, 255)
                         .astype(np.uint8), cv2.COLOR_GRAY2BGR) for _ in range(5)]


def grade(im, L, f):
    h, w = im.shape[:2]
    if L.get("sharpen"):
        im = cv2.addWeighted(im, 1 + L["sharpen"], cv2.GaussianBlur(im, (0, 0), w / 700), -L["sharpen"], 0)
    sat = L.get("sat", 1)
    if sat != 1:
        g = cv2.cvtColor(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        im = cv2.addWeighted(im, sat, g, 1 - sat, 0)
    if any(k in L for k in ("contrast", "gamma", "warmth", "lift")):
        x = np.arange(256) / 255
        c = L.get("contrast", 1)
        y = x ** (1 / L.get("gamma", 1))
        y = y + (c - 1) * 2.2 * (y - 0.5) * y * (1 - y) * 2  # S-curve: keeps black and white points
        y = y * (1 - L.get("lift", 0) / 255) + L.get("lift", 0) / 255
        wm = L.get("warmth", 0) / 255
        lut = np.stack([y - wm, y, y + wm], 1)
        im = cv2.LUT(im, np.clip(lut * 255, 0, 255).astype(np.uint8).reshape(256, 1, 3))
    if L.get("bloom"):
        s = cv2.resize(im, (w // 8, h // 8), interpolation=cv2.INTER_AREA)
        s = cv2.GaussianBlur(cv2.subtract(s, (110, 110, 110, 0)), (0, 0), w / 160)
        im = cv2.addWeighted(im, 1, cv2.resize(s, (w, h)), L["bloom"] * 2, 0)
    if L.get("vignette"):
        im = cv2.multiply(im, vignette(w, h, L["vignette"]), dtype=cv2.CV_8U)
    if L.get("grain"):
        im = cv2.addWeighted(im, 1, grain_tiles(w, h, L["grain"])[f % 5], 1, -128)
    return im


def fx_list(s):
    out = []
    for x in s.get("fx", []):
        x = {"type": x} if isinstance(x, str) else dict(x)
        if x["type"] not in FX:
            die(f"shot {s['i']}: unknown fx '{x['type']}'. Use one of {list(FX)}")
        a, d = FX[x["type"]]
        out.append({"at": s["at"], "amp": a, "decay": d, **x})
    return out


def effects(im, s, fxs, t, f, out_fps):
    h, w = im.shape[:2]
    z, dx, dy, rot, flash, rgb, blur, whip, dark = s.get("zoom", 1), 0, 0, 0, 0, 0, 0, None, 0
    for x in fxs:
        u = t - x["at"]
        a, d, k = x["amp"], x["decay"], x["type"]
        p = (t - s["at"]) / (s["t1"] - s["at"])
        if k == "zoom_in":
            z *= 1 + a * p
        elif k == "zoom_out":
            z *= 1 + a * (1 - p)
        elif k == "dark":  # runs up to its time, for the breath before a drop
            if -d <= u < 0 or ("at" not in x):
                dark = max(dark, a)
        elif u < -1e-6 or u > d * 6:
            continue
        else:
            e = np.exp(-u / d)
            if k == "punch":
                z *= 1 + a * e
            elif k == "shake":
                r = np.random.default_rng(int(x["at"] * 1000) * 7919 + int(u * 30))
                sg = 1 if int(u * 30) % 2 else -1  # flips direction every 1/30 s, which reads as impact
                dx += sg * a * w * e * r.uniform(0.6, 1)
                dy += -sg * a * w * e * r.uniform(0.3, 1)
                rot += sg * a * 60 * e * r.uniform(0.3, 1)
                z *= 1 + a * 2 * e
            elif k == "spin":
                rot += a * e
                z *= 1 + 0.12 * e
            elif k == "flash":
                flash = max(flash, a * e)
            elif k == "rgb":
                rgb = max(rgb, a * e)
            elif k == "blur":
                blur = max(blur, a * e)
            elif k == "whip":
                v = x.get("dir", "left")
                q = a * e * (1 if v in ("left", "up") else -1)
                if v in ("left", "right"):
                    dx += q * w
                else:
                    dy += q * h
                whip = (v in ("left", "right"), abs(q) / d / out_fps * 0.8)
    if whip and whip[1] * w > 2:
        n = int(np.clip(whip[1] * (w if whip[0] else h), 3, 160)) | 1
        im = cv2.blur(im, (n, 1) if whip[0] else (1, n))
    if z != 1 or dx or dy or rot:
        m = cv2.getRotationMatrix2D((w / 2, h / 2), rot, z)
        m[:, 2] += dx, dy
        im = cv2.warpAffine(im, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    if blur > 0.6:
        im = cv2.GaussianBlur(im, (0, 0), blur * w / 1080)
    if rgb * w > 0.7:
        b, g, r = cv2.split(im)
        sh = lambda c, k: cv2.warpAffine(c, np.float32([[1, 0, k], [0, 1, 0]]), (w, h), borderMode=cv2.BORDER_REPLICATE)
        im = cv2.merge([sh(b, -rgb * w), g, sh(r, rgb * w)])
    return im, flash, dark


# ---------- text ----------

FONTS = {"bold": ["ariblk.ttf", "Arial Black.ttf", "DejaVuSans-Bold.ttf"],
         "caption": ["seguibl.ttf", "ariblk.ttf", "Arial Black.ttf", "DejaVuSans-Bold.ttf"],
         "clean": ["seguisb.ttf", "arialbd.ttf", "Helvetica.ttc", "DejaVuSans-Bold.ttf"],
         "serif": ["georgiai.ttf", "timesi.ttf", "Georgia Italic.ttf", "DejaVuSerif.ttf"]}
SIZES = {"bold": 0.125, "caption": 0.075, "clean": 0.054, "serif": 0.066}


@lru_cache(64)
def text_image(text, style, size, color, W, font, show=None, align="center", leading=1.12):
    """show: draw only the first N words, laid out as if all were there, so built-up lines never move."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    px = int(size * W)
    f = None
    for name in ([font] if font else []) + FONTS[style]:
        try:
            f = ImageFont.truetype(name, px)
            break
        except OSError:
            continue
    if f is None:
        die(f"no usable font for style {style}; pass \"font\": \"path.ttf\"")
    sp = px * (0.22 if style == "clean" else 0)
    width = lambda s: sum(f.getlength(c) + sp for c in s) - sp if sp else f.getlength(s)
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split():
            if cur and width(cur + " " + word) > W * 0.82:
                lines.append(cur)
                cur = word
            else:
                cur = (cur + " " + word).strip()
        lines.append(cur)
    lh, pad = int(px * leading), px
    im = Image.new("RGBA", (int(max(map(width, lines))) + 2 * pad, lh * len(lines) + 2 * pad))
    d = ImageDraw.Draw(im)
    st = {"caption": px // 9, "bold": 0}.get(style, 0)
    left = show
    for i, s in enumerate(lines):
        x, y = pad if align == "left" else (im.width - width(s)) / 2, pad + i * lh
        if left is not None:
            ws = s.split()
            s, left = " ".join(ws[:left]), max(0, left - len(ws))
        if sp:
            for c in s:
                d.text((x, y), c, font=f, fill=color)
                x += f.getlength(c) + sp
        else:
            d.text((x, y), s, font=f, fill=color, stroke_width=st, stroke_fill="black")
    a = np.array(im.getchannel("A").filter(ImageFilter.GaussianBlur(px / 9)), np.float32)
    a = np.clip(a * 0.7, 0, 255)  # soft shadow keeps text readable on any shot
    rgba = np.array(im, np.float32)
    al = rgba[..., 3:] / 255
    oa = al + (a[..., None] / 255) * (1 - al)
    rgb = np.where(oa > 0, rgba[..., :3] * al / np.maximum(oa, 1e-4), 0)
    return rgb[..., ::-1], oa


@lru_cache(64)
def box_text(text, font, color, w, h):
    """One word stretched to fill exactly w x h: tall poster letters from any font."""
    from PIL import Image, ImageColor, ImageDraw, ImageFont
    f = ImageFont.truetype(font, 500)
    x0, y0, x1, y1 = f.getbbox(text)
    im = Image.new("L", (x1 - x0, y1 - y0))
    ImageDraw.Draw(im).text((-x0, -y0), text, font=f, fill=255)
    al = np.asarray(im.resize((w, h), Image.LANCZOS), np.float32)[..., None] / 255
    return np.broadcast_to(np.float32(ImageColor.getrgb(color)[:3][::-1]), (h, w, 3)), al


def load_words(x, i):
    """Text entry with "words": [[time, "word"], ...] ("\\n" before a word starts a new line)."""
    ws = x["words"]
    if not ws or any(b[0] <= a[0] for a, b in zip(ws, ws[1:])):
        die(f"text {i}: words need rising times")
    x.setdefault("at", ws[0][0])
    x["text"] = "".join(w if w.startswith("\n") or not k else " " + w for k, (_, w) in enumerate(ws))
    if "end" not in x:
        die(f"text {i}: needs an end")


def draw_texts(im, texts, t):
    H, W = im.shape[:2]
    for x in texts:
        u, left = t - x["at"], x["end"] - t
        if u < -1e-6 or left <= 1e-6:
            continue
        st = x.get("style", "clean")
        s = x["text"]
        if "box" in x:
            bx, by, bw, bh = x["box"]
            x = {**x, "pos": [bx + bw / 2, by + bh / 2]}
        blend = x.get("blend", "normal")
        anim = x.get("anim", "none" if "words" in x or "box" in x or blend == "invert" else "pop" if st == "caption" else "fade")
        show = sum(w[0] <= t + 1e-6 for w in x["words"]) if "words" in x else None
        if anim == "type":
            s = s[: max(1, int(u * x.get("cps", 24)))]
            if not s.strip():
                continue
        if "box" in x:
            rgb, al = box_text(s, x.get("font", "impact.ttf"), x.get("color", "#ffffff"), max(2, round(bw * W)), max(2, round(bh * H)))
        else:
            rgb, al = text_image(s, st, x.get("size", SIZES[st]), x.get("color", "#ffffff"), W, x.get("font"),
                                 show, x.get("align", "center"), x.get("leading", 1.12))
        op, k = 1.0, 1.0
        if anim == "fade":
            op = min(1, u / 0.15 + 0.1, left / 0.12)
        elif anim == "pop":
            k = 1 + 0.22 * np.exp(-u / 0.035)
        if k != 1:
            rgb, al = cv2.resize(rgb, None, fx=k, fy=k), cv2.resize(al, None, fx=k, fy=k)[..., None]
        px, py = x.get("pos", [0.5, 0.68 if st == "caption" else 0.5])
        h, w = al.shape[:2]
        x0, y0 = int(px * W - w / 2), int(py * H - h / 2)
        a, b, c, d = max(0, y0), min(H, y0 + h), max(0, x0), min(W, x0 + w)
        if a >= b or c >= d:
            continue
        al, rgb = al[a - y0:b - y0, c - x0:d - x0] * op, rgb[a - y0:b - y0, c - x0:d - x0]
        under = im[a:b, c:d]
        if blend == "invert":  # letters show the negative of the picture: white on dark, black on light
            al = np.clip((rgb.max(2, keepdims=True) / 255 - 0.5) * 2, 0, 1) * al  # drops the soft shadow
            rgb = 255.0 - under
        im[a:b, c:d] = (under * (1 - al) + rgb * al).astype(np.uint8)
    return im


def gate_level(gates, t):
    """Whole-frame brightness, text included. "strobe": one short dark dip per 1/rate s. "flicker": uneven lamp."""
    k = 1.0
    for g in gates:
        if not g["from"] - 1e-6 <= t < g["to"] - 1e-6:
            continue
        rate, low = g.get("rate", 2.8), g.get("level", 0.33)
        n, u = divmod((t - g["from"]) * rate + 1e-6, 1)
        if g.get("mode", "strobe") == "strobe":
            k *= low if u < g.get("dip", 0.05) * rate else 1
        else:
            k *= np.random.default_rng(int(g["from"] * 1000) * 7919 + int(n)).uniform(low, g.get("high", 1.3))
    return k


# ---------- insets ----------

@lru_cache(4)
def glyph_mask(W, H, text, font, box):
    """0-1 mask of heavy characters, each stretched to fill its cell of box. A new line starts a new row."""
    from PIL import Image, ImageDraw, ImageFont
    out = np.zeros((H, W), np.float32)
    f = ImageFont.truetype(font, 600)
    rows, (bx, by, bw, bh), gap = text.split("\n"), box, 0.02 * W
    for j, row in enumerate(rows):
        ch, cw = (bh * H - gap * (len(rows) - 1)) / len(rows), (bw * W - gap * (len(row) - 1)) / len(row)
        for i, c in enumerate(row):
            x0, y0, x1, y1 = f.getbbox(c)
            im = Image.new("L", (x1 - x0, y1 - y0))
            ImageDraw.Draw(im).text((-x0, -y0), c, font=f, fill=255)
            g = np.asarray(im.resize((int(cw), int(ch)), Image.LANCZOS), np.float32) / 255
            x, y = int(bx * W + i * (cw + gap)), int(by * H + j * (ch + gap))
            out[y:y + g.shape[0], x:x + g.shape[1]] = g
    return out[..., None]


class Inset:
    """A smaller clip on top of the shot: hard on, optional growth, optionally visible only inside the mask."""

    def __init__(self, x, e, t, W, H):
        self.x, self.W, self.H = x, W, H
        big = x.get("box_to", x["box"])
        self.w, self.h = max(2, round(big[2] * W)), max(2, round(big[3] * H))
        last = max(0, probe(x["src"])["duration"] - 0.1)  # a short clip holds its last picture
        self.src = lambda t: min(last, x.get("in", 0) + (t - x["at"]) * x.get("speed", 1))
        self.rd = Reader(x, self.src(t), self.src(t), self.w, self.h)
        self.a = None
        if x.get("matte"):  # grey video, same length and framing as src: white = keep
            self.a = Reader({**x, "src": x["matte"]}, self.src(t), self.src(t), self.w, self.h)
        look = x.get("look", e["look"])
        self.L = look if isinstance(look, dict) else LOOKS[look]
        m = e.get("mask")
        self.m = glyph_mask(W, H, m["text"], m.get("font", "impact.ttf"), tuple(m["box"])) if x.get("masked") else None

    def draw(self, im, t, f):
        x, b = self.x, list(self.x["box"])
        if "grow" in x:
            u = np.clip((t - x["grow"][0]) / max(x["grow"][1] - x["grow"][0], 1e-6), 0, 1)
            b = [p + (q - p) * u * u * (3 - 2 * u) for p, q in zip(b, x["box_to"])]
        i = int((self.src(t) - self.rd.t0) * self.rd.fps + 1e-3)
        c, al = grade(self.rd.get(i), self.L, f), self.a.get(i) if self.a else None
        w, h = max(2, round(b[2] * self.W)), max(2, round(b[3] * self.H))
        if (w, h) != (self.w, self.h):
            c = cv2.resize(c, (w, h), interpolation=cv2.INTER_AREA)
            al = None if al is None else cv2.resize(al, (w, h), interpolation=cv2.INTER_AREA)
        x0, y0 = round(b[0] * self.W), round(b[1] * self.H)
        a0, a1, b0, b1 = max(0, y0), min(self.H, y0 + h), max(0, x0), min(self.W, x0 + w)
        if a0 >= a1 or b0 >= b1:
            return
        c = c[a0 - y0:a1 - y0, b0 - x0:b1 - x0]
        m = None if self.m is None else self.m[a0:a1, b0:b1]
        if al is not None:
            m = (1 if m is None else m) * (al[a0 - y0:a1 - y0, b0 - x0:b1 - x0, :1].astype(np.float32) / 255)
        if m is not None:
            c = (im[a0:a1, b0:b1] * (1 - m) + c * m).astype(np.uint8)
        im[a0:a1, b0:b1] = c

    def close(self):
        self.rd.close()
        if self.a:
            self.a.close()


# ---------- render ----------

def render_shot(job):
    e, s, out, W, H, fps, crf, preset, (r0, r1) = job
    cv2.setNumThreads(2)
    f0, f1 = round(s["at"] * fps), round(s["t1"] * fps)
    st, sv = speed_curve(s, f1 - f0, fps)
    look = s.get("look", e["look"])
    L = {**LOOKS["none"], **look} if isinstance(look, dict) else LOOKS.get(look)
    if L is None:
        die(f"unknown look '{look}'. Use one of {list(LOOKS)}")
    a, b = max(f0, r0), min(f1, r1)
    st, sv = st[a - f0:b - f0], sv[a - f0:b - f0]
    rd = None if s["src"] == "black" else Reader(s, st[0], st[-1], W, H)
    ins, live = [x for x in e.get("insets", []) if round(x["at"] * fps) < b and round(x["end"] * fps) > a], {}
    fxs, texts = fx_list(s), [x for x in e.get("texts", []) if not x.get("behind")]
    behind = [x for x in e.get("texts", []) if x.get("behind")]
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
         "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-threads", "2",
         "-preset", preset, "-crf", str(crf), "-g", str(fps), "-colorspace", "bt709", "-color_primaries", "bt709",
         "-color_trc", "bt709", "-video_track_timescale", "90000", out], stdin=subprocess.PIPE)
    smooth = s.get("smooth", True)
    for k in range(b - a):
        f, t = a + k, (a + k) / fps
        if rd is None:
            i, u, span, im = 0, 0.0, 1.0, np.zeros((H, W, 3), np.uint8)
        else:
            x = (st[k] - rd.t0) * rd.fps
            i = int(np.floor(x + 1e-6))
            u = float(x - i)
            span = sv[k] * rd.fps / fps  # source frames per output frame
            im = rd.get(i)
        if span < 0.97 and smooth and 0.06 < u < 0.94:
            im = between(im, rd.get(i + 1), u, (s["i"], i))
        elif span > 1.6:  # fast footage: average the frames we skip = real motion blur
            m = min(5, int(round(span)))
            acc = im.astype(np.uint16).copy()
            for q in range(1, m):
                acc += rd.get(i + q)
            im = (acc // m).astype(np.uint8)
        im, flash, dark = effects(im, s, fxs, t, f, fps)
        im = grade(im, L, f) if rd else im
        if behind:  # between the shot and its insets, so a cut-out subject stands in front of the words
            im = draw_texts(np.array(im), behind, t)
        for n, x in enumerate(ins):
            if round(x["at"] * fps) <= f < round(x["end"] * fps):  # same rounding as the cuts
                if n not in live:
                    live[n] = Inset(x, e, t, W, H)
                    im = np.array(im)
                elif not im.flags.writeable:
                    im = np.array(im)
                live[n].draw(im, t, f)
            elif n in live:
                live.pop(n).close()
        if flash > 0.01:
            im = cv2.addWeighted(im, 1, np.full_like(im, 255), flash, 0)
        if dark:
            im = cv2.convertScaleAbs(im, alpha=1 - dark)
        if texts:
            im = draw_texts(np.ascontiguousarray(im).copy() if not im.flags.writeable else im, texts, t)
        k = gate_level(e.get("gate", []), t)
        if k != 1:
            im = cv2.convertScaleAbs(im, alpha=k)
        enc.stdin.write(np.ascontiguousarray(im).tobytes())
    enc.stdin.close()
    for x in ([rd] if rd else []) + list(live.values()):
        x.close()
    if enc.wait():
        die(f"encoding shot {s['i']} failed")
    return b - a


# ---------- sound ----------

def _noise(n, seed=0):
    return np.random.default_rng(seed).normal(0, 1, n)


def _band(x, lo, hi):
    from scipy.signal import butter, sosfilt
    return sosfilt(butter(2, [lo, hi], "band", fs=ASR, output="sos"), x)


def sfx_impact():
    t = np.arange(int(1.1 * ASR)) / ASR
    sub = np.sin(2 * np.pi * (42 * t + 60 * 0.05 * (1 - np.exp(-t / 0.05)))) * np.exp(-t / 0.28)
    return (sub + 0.35 * _band(_noise(len(t)), 80, 2500) * np.exp(-t / 0.05)) * 0.8


def sfx_whoosh():
    t = np.arange(int(0.45 * ASR)) / ASR
    env = np.exp(-((t - 0.26) / 0.085) ** 2)
    a, b = _band(_noise(len(t)), 300, 1500), _band(_noise(len(t), 1), 1500, 7000)
    return env * (a * (1 - t / 0.45) + b * t / 0.45) * 0.9


def sfx_riser():
    t = np.arange(int(1.6 * ASR)) / ASR
    p = t / 1.6
    return p ** 2.2 * (0.5 * _band(_noise(len(t)), 600, 9000) + 0.25 * np.sin(2 * np.pi * (180 * t + 240 * t * p)))


SFX = {"impact": (sfx_impact, 0.0), "whoosh": (sfx_whoosh, 0.26), "riser": (sfx_riser, 1.6)}  # fn, peak offset


def pcm(path, start, dur, tempo=1.0):
    af = []
    while tempo > 2:
        af.append("atempo=2")
        tempo /= 2
    while tempo < 0.5:
        af.append("atempo=0.5")
        tempo /= 0.5
    af.append(f"atempo={tempo}")
    raw = run(["ffmpeg", "-v", "error", "-ss", f"{max(0, start):.4f}", "-t", f"{dur:.4f}", "-i", path, "-map", "0:a:0",
               "-af", ",".join(af), "-ac", "2", "-ar", str(ASR), "-f", "f32le", "-"]).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def mix(e, wav):
    from scipy.io import wavfile
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    n = int(round(e["end"] * ASR))
    out = np.zeros((n, 2), np.float32)

    def add(x, at, gain=1.0):
        i = int(round(at * ASR))
        if i < 0:
            x, i = x[-i:], 0
        x = x[: max(0, n - i)]
        out[i:i + len(x)] += x * gain
    db = lambda v: 10 ** (v / 20)
    if e.get("music"):
        m = pcm(e["music"], e.get("music_start", 0), e["end"])
        if len(m) < n - ASR // 10:
            print(f"  warning: music ends {(n - len(m)) / ASR:.1f}s before the edit does")
        g = np.full(len(m), db(e.get("music_gain_db", 0)), np.float32)
        for d in e.get("duck", []):  # lower music under speech: {"from","to","gain_db"}
            a, b = int(d["from"] * ASR), int(d["to"] * ASR)
            g[a:b] *= db(d.get("gain_db", -12))
        add(m * uniform_filter1d(g, ASR // 12)[:, None], 0)
    for s in e["shots"]:
        v = s.get("volume", 0)
        if v and probe(s["src"])["has_audio"]:
            f = round((s["t1"] - s["at"]) * e["fps"])
            st, sv = speed_curve(s, f, e["fps"])
            if np.ptp(sv) > 0.01:
                print(f"  warning: shot {s['i']} has a speed ramp, so its own sound is skipped")
                continue
            x = pcm(s["src"], st[0], (s["t1"] - s["at"]) * sv[0], sv[0])
            k = min(len(x) // 2, ASR // 100)
            x[:k] *= np.linspace(0, 1, k)[:, None]
            x[-k:] *= np.linspace(1, 0, k)[:, None]
            add(x, s["at"], v)
    for x in e.get("sfx", []):
        if x["file"] in SFX:
            fn, peak = SFX[x["file"]]
            y = fn().astype(np.float32)
            y = np.repeat((y / np.abs(y).max() * 0.6)[:, None], 2, 1)
        else:
            y, peak = pcm(x["file"], 0, 30), x.get("peak", 0)
        add(y, x["at"] - peak, db(x.get("gain_db", -6)))
    fi, fo = int(e.get("fade_in", 0.01) * ASR), int(e.get("fade_out", 0.25) * ASR)
    if fi:
        out[:fi] *= np.linspace(0, 1, fi)[:, None]
    if fo:
        out[-fo:] *= np.linspace(1, 0, fo)[:, None]
    # Look-ahead limiter: catches peaks without squashing the drop.
    ceil = db(e.get("peak_db", -1.5))
    pk = maximum_filter1d(np.abs(out).max(1), ASR // 100)
    out *= uniform_filter1d(np.minimum(1, ceil / np.maximum(pk, 1e-6)), ASR // 200)[:, None]
    np.clip(out, -ceil, ceil, out)
    wavfile.write(wav, ASR, out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("edit")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--preview", action="store_true", help="half size, max 30 fps, fast encode")
    ap.add_argument("--range", nargs=2, type=float, metavar=("FROM", "TO"))
    ap.add_argument("-j", type=int, default=max(1, min(4, (os.cpu_count() or 4) // 2 - 1)))
    a = ap.parse_args()
    need("ffmpeg", "ffprobe")
    t = time.time()
    e = load(a.edit)
    (W, H), fps, crf, preset = e["size"], e["fps"], e.get("crf", 17), "fast"
    if a.preview:
        W, H, fps, crf, preset = W // 4 * 2, H // 4 * 2, min(30, fps), 24, "ultrafast"
        e["fps"] = fps
    lo, hi = a.range or (0, e["end"])
    r = round(lo * fps), round(hi * fps)
    with tempfile.TemporaryDirectory() as td:
        jobs = [(e, s, f"{td}/{s['i']:04d}.mp4", W, H, fps, crf, preset, r) for s in e["shots"]
                if min(round(s["t1"] * fps), r[1]) > max(round(s["at"] * fps), r[0])]
        with ProcessPoolExecutor(a.j) as ex:
            snd = ex.submit(mix, e, f"{td}/a.wav")
            n = sum(ex.map(render_shot, jobs))
            snd.result()
        Path(f"{td}/list.txt").write_text("".join(f"file '{Path(j[2]).as_posix()}'\n" for j in jobs), encoding="utf-8")
        run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{td}/list.txt",
             "-ss", str(lo), "-t", str(hi - lo), "-i", f"{td}/a.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
             "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", a.out])
    got = int(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                   "stream=nb_read_packets", "-of", "csv=p=0", a.out]).stdout.decode().strip().strip(","))
    if got != n or n != r[1] - r[0]:
        die(f"frame count mismatch: rendered {n}, expected {r[1] - r[0]}, file has {got}")
    print(f"wrote {a.out}: {W}x{H} {fps}fps {n / fps:.2f}s, {len(jobs)} shots, took {time.time() - t:.0f}s")


if __name__ == "__main__":
    main()
