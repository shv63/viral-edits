"""Find popular reference edits on YouTube, measure them, and make contact sheets to study.

  python fetch_refs.py "gojo edit 4k" "jjk edit" -n 6 -d refs
  python fetch_refs.py https://www.youtube.com/shorts/XXXX -d refs        # a specific edit (any yt-dlp site)

Low resolution copies for study only: never put this footage in the user's edit. Delete the folder afterwards.
"""
import argparse
import json
import re
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote_plus

from analyze_edit import sheet
from common import die, need

HERE = Path(__file__).resolve().parent
NOT_EDITS = re.compile(r"review|teaser|trailer|tutorial|how to|clips for|audio edit|cover|reaction|speech", re.I)


def ytdlp(*args):
    return subprocess.run(["yt-dlp", "--no-warnings", "--socket-timeout", "20", *args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def search(q):
    r = ytdlp("--flat-playlist", "-I", "1:25", "--print", "%(id)s\t%(view_count)s\t%(duration)s\t%(title)s",
              f"https://www.youtube.com/results?search_query={quote_plus(q)}&sp=CAMSBBABGAE%3D")
    out = []
    for line in r.stdout.splitlines():
        i, v, d, t = line.split("\t", 3)
        if v.isdigit() and re.fullmatch(r"[\d.]+", d) and 8 <= float(d) <= 90 and not NOT_EDITS.search(t):
            out.append((int(v), i, t))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="+", help="search phrases or links")
    ap.add_argument("-n", type=int, default=6, help="how many of the most viewed to study")
    ap.add_argument("-d", "--dir", default="refs")
    a = ap.parse_args()
    need("yt-dlp", "ffmpeg", "ffprobe")
    d = Path(a.dir)
    d.mkdir(parents=True, exist_ok=True)
    links = [w for w in a.what if w.startswith("http")]
    with ThreadPoolExecutor(5) as ex:
        found = {i: (v, t) for r in ex.map(search, [w for w in a.what if not w.startswith("http")]) for v, i, t in r}
        top = sorted(found, key=lambda i: -found[i][0])[: a.n]
        for i in top:
            print(f"{found[i][0]:>12,} views  {i}  {found[i][1][:80]}".encode("ascii", "replace").decode())
        get = links + [f"https://www.youtube.com/watch?v={i}" for i in top]
        rs = list(ex.map(lambda u: ytdlp("-q", "--no-playlist", "--max-filesize", "80M", "-S", "res:360,vcodec:h264,acodec:aac",
                                         "--merge-output-format", "mp4", "--restrict-filenames",
                                         "-o", str(d / "%(id)s.%(ext)s"), "--print", "after_move:filepath", u), get))
    files = [r.stdout.strip().splitlines()[-1] for r in rs if r.stdout.strip()]
    for u, r in zip(get, rs):
        if not r.stdout.strip():
            print("could not get", u, "-", r.stderr.strip()[-160:])
    if not files:
        die("nothing downloaded")
    subprocess.run([sys.executable, str(HERE / "analyze_edit.py"), *files, "-o", str(d / "report.json")], check=True)
    with ProcessPoolExecutor(3) as ex:
        list(ex.map(sheet, files, [str(Path(f).with_suffix(".jpg")) for f in files]))
    rep = json.loads((d / "report.json").read_text(encoding="utf-8"))
    for r in rep if isinstance(rep, list) else [rep]:
        print({k: r.get(k) for k in ("file", "duration", "cuts_per_s", "shot_median", "drop", "cut_rate_before_drop",
                                     "cut_rate_after_drop", "hit_lift", "flashes_per_10s", "error") if r.get(k) is not None})
    print(f"\nLook at the .jpg sheets in {d}: they show subject, text and colour, which the numbers cannot.")
