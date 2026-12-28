# viral-edits

A [Claude Code](https://claude.com/claude-code) skill that turns clips and a song into a short, beat-synced fan-style
edit, and measures what popular edits have in common.

## Install

Windows (PowerShell):

```powershell
git clone https://github.com/shv63/viral-edits.git
cd viral-edits
powershell -ExecutionPolicy Bypass -File install.ps1
```

macOS and Linux:

```bash
git clone https://github.com/shv63/viral-edits.git
cd viral-edits
sh install.sh
```

The installer copies the skill to `~/.claude/skills/viral-edits` and installs only what is missing: Python, ffmpeg and
the Python packages. The packages go into the skill's own `.venv`, so they do not touch other projects. An older version
of the skill is saved in `~/.claude/skill-backups` first. It uses winget on Windows, Homebrew on macOS, and apt, dnf or
pacman on Linux (which may ask for your password).

| Option | Meaning |
|---|---|
| `--captions` | also install faster-whisper, for captions from speech |
| `--cutout` | also install rembg, to find and cut out the subject (large) |
| `--refs` | also install yt-dlp, to fetch reference edits |
| `--all` | all three |
| `--no-input` | ask no questions |
| `--dry-run` | show what would happen, change nothing |

Then start a new Claude Code session and ask for an edit, for example "make a night city edit from these clips".
To update, run `git pull` and the installer again.

## Contents

- `SKILL.md`: the workflow Claude follows
- `scripts/`: beat map, clip scan, draft, render, captions and checks (each has `--help`)
- `references/`: the edit.json format, edit structures and the measurements behind the rules

No clips or music are included. Use material you have the rights to.
