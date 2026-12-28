# viral-edits

A [Claude Code](https://claude.com/claude-code) skill that turns clips and a song into a short, beat-synced fan-style
edit, and measures what popular edits have in common.

## Install

```bash
git clone https://github.com/shv63/viral-edits.git ~/.claude/skills/viral-edits
python ~/.claude/skills/viral-edits/scripts/check_env.py
```

`check_env.py` reports which required tools are missing. Start a new Claude Code session, then ask for an edit,
for example "make a night city edit from these clips".

## Contents

- `SKILL.md`: the workflow Claude follows
- `scripts/`: beat map, clip scan, draft, render, captions and checks (each has `--help`)
- `references/`: the edit.json format, edit structures and the measurements behind the rules

No clips or music are included. Use material you have the rights to.
