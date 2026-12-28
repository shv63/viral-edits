"""Check every tool this skill uses and print the install command for whatever is missing. Changes nothing."""
import importlib.util
import platform
import shutil
import sys

win = platform.system() == "Windows"
mac = platform.system() == "Darwin"
pkg = lambda w, b, l: w if win else b if mac else l
TOOLS = [
    ("ffmpeg", True, "decode, encode, audio", pkg("winget install Gyan.FFmpeg", "brew install ffmpeg", "sudo apt install ffmpeg")),
    ("ffprobe", True, "comes with ffmpeg", "same as ffmpeg"),
    ("yt-dlp", False, "fetch reference edits to study", pkg("winget install yt-dlp.yt-dlp", "brew install yt-dlp", "pipx install yt-dlp")),
]
MODS = [("numpy", "numpy", True, "everything"), ("cv2", "opencv-python-headless", True, "picture"),
        ("scipy", "scipy", True, "sound"), ("librosa", "librosa", True, "beats and drops"),
        ("PIL", "pillow", True, "text"), ("faster_whisper", "faster-whisper", False, "word timed captions"),
        ("rembg", "rembg[cpu]", False, "finds the subject for vertical crops")]

bad = 0
for name, req, why, how in TOOLS:
    ok = shutil.which(name)
    bad += req and not ok
    print(f"{'ok     ' if ok else 'MISSING' if req else 'missing'} {name:15s} {why}" + ("" if ok else f"  ->  {how}"))
for mod, pip, req, why in MODS:
    ok = importlib.util.find_spec(mod)
    bad += req and not ok
    print(f"{'ok     ' if ok else 'MISSING' if req else 'missing'} {pip:15s} {why}"
          + ("" if ok else f"  ->  {sys.executable} -m pip install {pip}"))
print("\nReady." if not bad else f"\n{bad} required item(s) missing.")
sys.exit(1 if bad else 0)
