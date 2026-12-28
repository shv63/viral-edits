"""Install the viral-edits skill and everything it needs. Installs only what is missing.

Normally started by install.ps1 (Windows) or install.sh (macOS, Linux), which make sure Python is there first.
"""
import argparse
import filecmp
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parent
PARTS = ["SKILL.md", "README.md", "references", "scripts", "install.py", "install.ps1", "install.sh", ".gitignore", ".gitattributes"]
REQUIRED = ["numpy", "opencv-python-headless", "scipy", "librosa", "pillow"]
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc")
SYSTEM = platform.system()


def say(text):
    print(f"\n== {text}", flush=True)


def run(cmd, dry):
    print("   " + " ".join(map(str, cmd)), flush=True)
    return dry or subprocess.run(list(map(str, cmd))).returncode == 0


def tool_commands(name):
    """Commands to try, in order, for a system tool."""
    if SYSTEM == "Windows":
        ident = {"ffmpeg": "Gyan.FFmpeg", "yt-dlp": "yt-dlp.yt-dlp"}[name]
        return [["winget", "install", "--id", ident, "-e", "--source", "winget",
                 "--accept-package-agreements", "--accept-source-agreements"]]
    if SYSTEM == "Darwin":
        return [["brew", "install", name]]
    if name == "yt-dlp" and shutil.which("pipx"):
        return [["pipx", "install", "yt-dlp"]]
    sudo = [] if os.geteuid() == 0 else ["sudo"]
    return [sudo + c for c in (["apt-get", "install", "-y", name], ["dnf", "install", "-y", name],
                               ["pacman", "-S", "--noconfirm", name])]


def add_new_paths():
    """A tool installed a moment ago is not on this process's PATH yet."""
    extra = [Path.home() / ".local/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    if SYSTEM == "Windows":
        base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet"
        extra = [base / "Links", *base.glob("Packages/Gyan.FFmpeg*/*/bin"), *base.glob("Packages/yt-dlp.yt-dlp*")]
    os.environ["PATH"] = os.pathsep.join([os.environ.get("PATH", ""), *(str(p) for p in extra if p.is_dir())])


def ensure_tool(name, dry):
    if shutil.which(name):
        print(f"   {name}: already installed")
        return True
    for cmd in tool_commands(name):
        manager = cmd[1] if cmd[0] == "sudo" else cmd[0]
        if not shutil.which(manager):
            continue
        if run(cmd, dry):
            add_new_paths()
            if dry or shutil.which(name):
                return True
        break
    print(f"   {name}: could not be installed automatically. Install it by hand, then run this again.")
    return False


def same(a, b):
    if a.is_file():
        return b.is_file() and filecmp.cmp(a, b, shallow=False)
    files = [p.relative_to(a) for p in a.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    return all((b / f).is_file() and filecmp.cmp(a / f, b / f, shallow=False) for f in files)


def copy_skill(dest, dry):
    if SRC == dest:
        print("   running from the skill folder itself, nothing to copy")
        return
    parts = [p for p in PARTS if (SRC / p).exists()]
    if all(same(SRC / p, dest / p) for p in parts):
        print(f"   up to date: {dest}")
        return
    if dest.exists():
        # Outside the skills folder, otherwise the backup would load as a second skill.
        backup = dest.parent.parent / "skill-backups" / f"{dest.name}-{time.strftime('%Y%m%d-%H%M%S')}"
        print(f"   existing version saved to {backup}")
        if not dry:
            shutil.copytree(dest, backup, ignore=shutil.ignore_patterns(".venv", "__pycache__", ".git"))
    print(f"   copy to {dest}")
    if dry:
        return
    dest.mkdir(parents=True, exist_ok=True)
    for p in parts:
        if (SRC / p).is_dir():
            shutil.copytree(SRC / p, dest / p, dirs_exist_ok=True, ignore=SKIP)
        else:
            shutil.copy2(SRC / p, dest / p)


def wanted(flag, question, interactive):
    if flag or not interactive:
        return flag
    return input(f"   {question} [y/N] ").strip().lower() in ("y", "yes", "j", "ja")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="also install every optional part")
    ap.add_argument("--captions", action="store_true", help="optional: faster-whisper, word timed captions")
    ap.add_argument("--cutout", action="store_true", help="optional: rembg, finds and cuts out the subject")
    ap.add_argument("--refs", action="store_true", help="optional: yt-dlp, fetches reference edits to study")
    ap.add_argument("--no-input", action="store_true", help="ask nothing; optional parts only when named")
    ap.add_argument("--dest", type=Path, default=Path.home() / ".claude/skills/viral-edits", help="skill folder")
    ap.add_argument("--dry-run", action="store_true", help="show what would happen, change nothing")
    a = ap.parse_args()
    if sys.version_info < (3, 10):
        sys.exit(f"Python 3.10 or newer is needed, this is {platform.python_version()}.")
    dest, dry = a.dest.expanduser().resolve(), a.dry_run
    ask = sys.stdin.isatty() and not (a.no_input or a.all or dry)
    add_new_paths()

    say("Skill files")
    copy_skill(dest, dry)

    say("Optional parts")
    captions = wanted(a.captions or a.all, "Captions from speech (faster-whisper)?", ask)
    cutout = wanted(a.cutout or a.all, "Find and cut out the subject (rembg, large)?", ask)
    refs = wanted(a.refs or a.all, "Fetch reference edits (yt-dlp)?", ask)
    chosen = [n for n, on in (("captions", captions), ("cutout", cutout), ("refs", refs)) if on]
    print("   chosen: " + (", ".join(chosen) or "none (add later with --captions, --cutout, --refs or --all)"))

    say("Programs")
    ok = ensure_tool("ffmpeg", dry)
    if refs:
        ok = ensure_tool("yt-dlp", dry) and ok

    say("Python packages, in the skill's own environment")
    venv = dest / ".venv"
    py = venv / ("Scripts/python.exe" if SYSTEM == "Windows" else "bin/python")
    if not py.exists() and not run([sys.executable, "-m", "venv", venv], dry):
        sys.exit("Could not create the Python environment.")
    packages = REQUIRED + ["faster-whisper"] * captions + ["rembg[cpu]"] * cutout
    if not run([py, "-m", "pip", "install", "--disable-pip-version-check", "-q", *packages], dry):
        sys.exit("Installing the Python packages failed, see the message above.")
    if dry:
        print("\nDry run: nothing was changed.")
        return

    say("Check")
    ok = subprocess.run([str(py), str(dest / "scripts/check_env.py")]).returncode == 0 and ok
    if not ok:
        sys.exit("\nNot finished: see the missing items above.")
    print("\nDone. Start a new Claude Code session and ask for an edit.")


if __name__ == "__main__":
    main()
