---
name: viral-edits
description: Make short, beat-synced fan-style video edits (phonk, velocity, AMV, sports, car, movie/series character, gaming, "4K edit", aura/sigma, travel) from the user's clips and a song, and study what makes popular edits work. Use whenever the user wants an edit, a TikTok/Reel/Short cut to music, a montage or hype video, clips synced to a beat or drop, a velocity or slow-mo edit, or says "make this go viral", or wants a reference edit analysed or copied in style, even if they never say the word "edit".
---

# Viral edits

You turn raw clips and a song into a finished edit with the scripts here, and use your eyes for what scripts cannot judge.
The rules come from measuring 108 popular edits (200 thousand to 31 million views) against 54 low-view ones.

## What the measurements say

Popular and unpopular edits were **the same** in pace, length, flashes, shake, zoom, colour and loudness. More effects
is not the answer. One thing measurably separated them:

> **Popular edits cut on the song's strongest hits**, 1.35x more than chance; low-view edits 1.00x (p < 0.001, true in 8 of 9
> genres). Landing on any beat did not separate them. Landing on the *loud* moments did.

So spend effort in this order: the subject and idea, the song and its drop, cuts on strong hits, then clean picture.
Effects come last. Other habits of the popular set:

- The drop comes about a third in, and cutting gets about 3x faster after it (0.3 to 0.84 cuts per second).
- Cuts land slightly *before* the sound (median 0.05 s), rarely after. The drafter does this for you.
- Contrast carries the drop: slow, quiet and dark before; fast, bright and loud after.

This is correlation from YouTube, mostly landscape. It cannot promise views, so do not promise them to the user.
Details and limits: `references/findings.md`.

## Workflow

Run scripts with `python <skill>/scripts/<name>.py`; each has `--help`. Work in the user's project folder, not in the skill.
If `<skill>/.venv` exists, use its Python instead of `python`
(`.venv/Scripts/python.exe` on Windows, `.venv/bin/python` elsewhere): the installer puts the packages there.
First time on a machine: `check_env.py`; if something is missing, offer to run `install.py`.

**1. Settle the idea.** You need clips, a song, and one sentence saying what the viewer should feel about whom ("nobody
believed in him, then this"). If clips or song are missing, ask. Otherwise choose sensible defaults, state them, and go:
vertical 1080x1920, 15-35 s, structure from the table below. If the niche is new to you or they name a style, run
`fetch_refs.py "<niche> edit 4k" -n 6 -d refs` and look at the sheets first.

**2. Map the song.** `beatmap.py song.m4a -o beat.json --png beat.png --length 22`. Look at the PNG: the red drop line must sit
where the waveform clearly gets bigger. If not, pick another from the printed list with `--drop`.

**3. Scan the footage.** `scan_clips.py clips/ -o clips.json --sheet clips.jpg`. **Look at the sheet.** Yellow boxes are the
vertical crops; note any that miss the face, and which ids show the subject best.

**4. Draft.** `draft_edit.py beat.json clips.json --style hype --order 13,9,12,... -o edit.json`. Give `--order` yourself:
you know the story, the script only knows motion. The strongest shot goes on the drop, the second strongest opens.

**5. Refine edit.json** (format: `references/edit-json.md`). Fix `focus` on bad crops. Put `hit` on the exact instant of
impact: check with `analyze_edit.py clip.mp4 --strip <t> --sheet s.jpg`, which shows consecutive frames. Add text. For
speech, `captions.py clip --from a --to b --at t --into edit.json`, then proofread it.

**6. Preview and judge.** `render_edit.py edit.json -o draft.mp4 --preview`, then
`check_edit.py draft.mp4 --edit edit.json --style hype --sheet draft.jpg`. Look at the sheet as a stranger scrolling past:
- Is the subject clear in the very first frame, with no black or logo?
- Is each shot readable at a glance, and different from its neighbours?
- Does the drop shot look like the best shot?
- Can the text be read in the time it is up?
Then fix and repeat. Use `--range a b` to redo only one part. Expect two or three rounds.

**7. Deliver.** Render without `--preview` (roughly 9 s of work per second of video at 60 fps on a 4-core PC, so run it in the
background), run `check_edit.py` again, fix every FAIL. Give the user the file, the idea in
one line, and what you would try next.

## Working with downloaded scene packs

- For vertical, get 2160p: a 9:16 crop of 1080p is only 607 px wide. For 4:3, 1080p is enough.
- 4K AV1 seeks take seconds. Cut each chosen shot once to a cropped 1080x1920 H.264 piece (crf 12), then edit with those.
- Take shot times from `find_cuts` on decoded frames. Times burned into an ffmpeg `fps=` contact sheet were about 2 s off.
- Look at the actual crop of each candidate before placing it. Remove channel logos and TV captions with `trim_bars`.
- Never put text over a face: use the text-free gaps for portraits.
- Near-silent gap in the song after the drop: one quiet `bw` close-up, then the next hit in colour with flash.
- Packs often ask for credit; tell the user the channel names.

## Pick a structure

| Structure | Use when | Shape |
|---|---|---|
| `talk-drop` | there is a great line of dialogue or an interview | one calm shot with captions, then the drop answers it. The most common shape in the popular set (27 of 108) |
| `hype` | many action clips of one subject | short build, best shot on the drop, fast cuts |
| `showcase` | gorgeous footage ("this is 4K ...") | 13-20 s, no text, about 1 s per shot, no flashes. Includes the most viewed edit studied |
| `velocity` | one clip with body movement or a dance | speed rushes and hangs on each hit; few real cuts |
| `cinematic` | cars, travel, mood, emotion | slow, dark, details first and the full subject held back until the drop |
| `invert-lyric` | a sung hook plus dark, moody footage (night cars, city, space, fireworks) | 15 s, 4:3, one word at a time in letters that invert the picture, brightness dips on the drop |
| `year-reel` | a recap of a year or season with 65-90 clips or photos | 30 s: "2026" filled with clips, rapid cuts, diagonal insets, white flash, then a clip every 0.46 s |
| `cutout-swap` | one subject, 6-8 good stills or slow clips | 15 s: words behind the subject, then the background flickers while the cut-out stays still |
| `place-and-race` | a sport or event with places, people and action | 15 s: 8 fast shots, one 3 s aerial with a logo in the scene, then action / place / person per beat |
| `night-portrait` | one beautiful object, night footage, few shots | 12 s: 9 nearly still shots of 1.3 s, no effects, one accent colour |

Also seen: **contrast pair** (two opposite worlds, switching at the drop) and **lyric** (one big word per hit). How to build
each, with numbers and examples: `references/structures.md`. Read the section you picked before drafting.

## Taste rules

- One accent per hit. Flash, shake and rgb together only on the drop. If every cut shakes, none of them feels big.
- Slow motion needs something that moves and 50/60 fps footage to look rich.
- Hold a face for at least 0.5 s; bursts of 0.1 s shots work only as a short run between two longer ones.
- One look for the whole edit. A second look only if it means something, such as `bw` until the drop.
- Text: few words, one idea, key word in yellow or red. No text beats weak text.
- More than 3 flashes in a second can trigger seizures; the checker fails it.
  This includes `gate` dips: `check_edit.py` counts them as `strobe`. Fast dips only pass on dark footage.
- Bad source stays bad. Prefer the cleanest, highest resolution clip over the "better" moment in 360p.

## Rights and people

Use clips and music the user supplies. When they contain someone else's film, match or song, mention once that platforms may
mute or claim it, and that adding the song from the app's own library avoids most of it (use `beatmap.py` on the same song so
the sync still fits). References are for studying, not for reusing. Do not make edits that humiliate or sexualise real
people or fake what they said or did.
