# Structures seen in popular edits

Numbers are medians with the middle half in brackets, measured on the popular set. Example links are for study only.
Contents: talk-drop, hype, showcase, velocity, cinematic, contrast pair, lyric, invert-lyric, year-reel, cutout-swap, place-and-race, night-portrait, openings, endings.

## talk-drop (27 edits)

Length 34 s (28-45), drop at 48% (34-57), cuts/s 0.3 before and **1.3 after**, about 1 flash per 10 s.

1. **Set-up.** One calm shot of someone talking: an interview, a rival's praise, a scene from the film. The line raises a
   question or a claim ("who would be the best?", "you know the business"). Music low or filtered.
2. **Captions** 1-3 words at a time, white, the key word yellow, red or green, close to the speaker and not only at the bottom.
3. **Turn.** The last word lands just before the drop, often with a beat of silence, a look, or a reaction shot.
4. **Answer.** The drop shows the proof: the subject at their best, 0.5-0.8 s shots on strong hits.
5. **Bursts.** Some run 4-6 shots of 0.1 s between two longer ones (12% of all popular edits do this).
6. **End** on a desaturated still or slow shot, sometimes with the maker's name.

Build: `beatmap.py --length 28 --lead 12`, `draft_edit.py --style talk-drop --intro <id>`, then `captions.py --into`.
The intro clip must last as long as the time before the drop. Set `volume` 1 on it; the drafter ducks the music.
Examples: `3jqt7MxifiU` (6.2M), `7fmW9faGDDI` (5.6M), `c9UKnKVCaSU` (4.3M), `Nwr4DAciyDs` (1.9M).

## hype

The general case: many clips, one subject. Shots of 1-1.5 s in the build, 0.5-0.8 s after the drop. Order shots so each
differs from the last in size or direction: face, wide, detail, action. Repeat the subject's face every 3-4 shots so a
stranger never loses who it is about.

## showcase (7 edits)

Length **15 s** (13-18), about 1 s per shot, **no flashes**, brightest of all structures, little or no text. Titles like
"THIS IS 4K ANIME". Works only with excellent source footage: the picture is the whole idea. Slow motion at 0.5-0.7, slow
push in, strong clean colour. Put the most beautiful frame first.
Examples: `KXItezz-BhA` (30.7M), `nTbA7qrEsP0` (28.7M), `ZhxbPLzFmzs` (2.8M).

## velocity (13 edits)

Length 29 s (25-37), drop early at 22%, a real cut only every 2-3 s, 1.6 flashes per 10 s. More than half of the longer shots
contain a speed ramp, against a fifth elsewhere. One person or group moves; time rushes between beats and hangs on them,
with blur, shake or flash on each hit. The first 5-6 s play almost normally so the change is felt.

Build: `--style velocity --use <id>`, then set each `hit` to a pose: arm fully out, foot landing, head turned. The pose
hanging on the beat is the whole effect. Needs a continuous clip of 10 s or more.
Examples: `SKB-jM5UOcY` (28.8M), `kDdC6N4Q8O8` (9.4M), `BaLQdeVR9RI` (4.5M).

## cinematic (9 edits)

Length 34 s, 1.6 s per shot (0.9-3.3), **darkest** of all, no flashes, half the cut rate of the others. Cars: badge,
headlight coming on, wheel, dashboard, then the whole car on the drop. Film or series: hands, back of the head, silhouette,
then the face. Travel: transport, sign, detail, then the view. Cool or neutral colour, deep blacks, one light source.
Examples: `HU7h0fUPeFQ` (3.9M), `Yi0qYw3YqC8` (2.8M), `gvRt6Xo206s` (1.0M).

## contrast pair

Two opposite worlds joined at the drop: pink and sunny, then grey and grave (three Barbie/Oppenheimer edits, 1.1M-2.0M).
Also before/after, child/champion, calm/fight. Give each half its own `look`; the switch is the punchline.

## lyric (8 edits)

One large word per hit, set in the picture rather than under it, a single typeface throughout. Two colours at most.
The picture stays simple so the word can be read. Examples: `r0eVHvEfR6I` (13.9M), `mpHmEwDQd7I` (1.1M).

## invert-lyric (2 edits the user supplied)

Night-car edits by one maker, measured frame by frame. Both use identical audio, word times and dip frames, and nearly the
same cuts: a **template** refilled with new clips. Views are unknown, so this describes a style, not proof that it works.

- **Format:** 1440x1080 (4:3), 30 fps, 15.7 s, the hook of one song, no fades. No flash, shake or punch at all.
- **Cuts:** hard, on a fixed grid of 0.53 s (one beat at 112 BPM) or 1.07 s (two beats); 12 and 16 cuts. Slower intro
  (0.8 s, then one 1.6 s shot), then an optional burst of 0.53 s shots at the drop, then 1.07 s to the end.
- **Drop** at 3.3 s, about 20% in. The cut comes 0.15 s early and the *dips* start exactly on the drop.
- **Words:** one at a time, hard on and hard off, exactly when sung. A word stays through cuts and leaves only when the next
  comes. For the title phrase the words **stack up** into 2-3 centred lines that do not move as they fill in.
  Leave 1-2 s with no text between phrases.
- **Letters:** heavy geometric capitals, cap height 11% of the frame, centred, colour = 255 minus the picture. So white
  over black, orange over blue, cyan over red. This is the signature. No outline or shadow.
- **Dips:** the whole frame *including text* falls to 1/3 brightness for one frame, about 10 times a second, for 1.3 s; three
  passages (drop, middle, last line). Elsewhere, and at the end, an uneven lamp flicker (35% to 140%) for about 1.4 s.
- **Picture:** dark (mean 40-54 of 255), saturated, teal or blue with one orange or red light, oversharpened. Constant slow
  motion or a slow pan; also still photos. Vary the shots: whole car, wheel, tail light, city, a face.
- **Loop:** in one of the two, the last shot is the first shot again.

Build: write edit.json by hand (the drafter does not know this structure), `"size": [1440,1080], "fps": 30`, shots with
`"speed": 0.6`, and:

```json
"look": {"contrast": 1.1, "sat": 0.95, "gamma": 1.25, "warmth": -10, "sharpen": 0.5, "vignette": 0.15},
"gate": [{"from": 3.33, "to": 4.63, "rate": 10, "dip": 0.033, "level": 0.33},
         {"from": 6.13, "to": 7.5, "mode": "flicker", "rate": 15, "level": 0.45, "high": 1.4}],
"texts": [{"at": 0, "end": 0.6, "text": "ONE", "style": "bold", "font": "seguibl.ttf", "size": 0.113, "leading": 0.94, "blend": "invert"},
          {"words": [[5.0, "TITLE"], [7.8, "\nWORDS"], [8.4, "STACK"]], "end": 10.27, "style": "bold", "font": "seguibl.ttf",
           "size": 0.113, "leading": 0.94, "blend": "invert"}]
```

Learned by building one:

- **Invert needs a dark picture.** Over mid-grey (about 90-165) the letters turn grey too and vanish. Lower that shot's
  `gamma` with its own `look`, or swap the shot. Tune `gamma` per source: very dark footage needs above 1, bright below 1.
- **Dips need dark footage too.** The originals measure 3 and 4 strobe flashes a second (limit 3) only because they are so
  dark; one bright photo under the dips took our version from 0 to 3. If the checker fails, darken the shot, or use
  `rate` 2.8 with `dip` 0.05. Tell the user that this look flickers.
- **Word times by hand.** `captions.py` misheard most words over music. Take the times from `beatmap.py` hits, or from frames
  of a reference, and confirm by ear with the user.
- Keep a build script with the cut grid and word times apart from the clip list: the next edit is only a new clip list.
- Segoe UI Black is close; a geometric heavy font the user supplies (`font` takes a path) is closer.

## year-reel (3 edits and a tutorial the user supplied)

A "2026" recap: many clips of one subject (cars, tractors, a footballer). All use the same song excerpt and the same cut
times to within a frame or two, so it is a **template**. Views unknown: a style, not proof that it works.

- **Format:** 30 s, 16:9 picture, 30 or 60 fps. One edit stores the 16:9 picture turned sideways in a 9:16 file, so the phone
  is rotated to watch. Needs about 80-90 clips or photos (about 65 for the simple opening). Stills work: one edit is nearly all photos.
- **Song:** 103 BPM but played as bursts of 4-6 quick hits, then about 1 s of rest. Cuts follow the *hits*, not the beat grid.

| time | what happens |
|---|---|
| 0-7.7 | black screen, "2026" is built one digit per burst (two versions below) |
| 7.7-10.1 | first drop: full-screen clips every 0.23 s, a few 0.35-0.45 s |
| 10.13 | background clip stays; 4 insets step in diagonally at 10.43, 10.67, 10.90, 11.13, top right to bottom left |
| 11.40 | 5 full-screen clips: 11.40, 11.63, 11.80, 11.97, 12.13; the last becomes the next background |
| 12.13 | 4 insets again, bottom left to top right: 12.30, 12.53, 12.77, 12.97 |
| 13.37 | 4 full-screen clips: 13.37, 13.60, 13.80, 13.93; the last becomes the background |
| 14.13 | centred inset at 50% of the width, 60% at 14.37, 80% at 14.60 (new clip each step), then grows to full 14.93-15.07 |
| 15.10 | **white flash**, about 0.2 s in all. The footballer edit uses about 0.35 s of black instead, next clip at 15.47 |
| 15.1-29.9 | full-screen clip every 0.46 s (0.40-0.53), no effects, best moments; black at the end |

Two ways to do 0-7.7:

- **Mosaic** (tutorial, footballer): tall condensed heavy digits as big as the frame. Each digit is filled by 6 cropped clips,
  one piece per hit, following the pen stroke; finished digits stay. Pieces at 0.37 .50 .73 .83 .97 1.13 | 2.17 2.37 2.53 2.73
  2.80 2.93 | 4.00 4.23 4.40 4.57 4.63 4.77 | 5.87 6.07 6.27 6.37 6.50 6.57. Hard cut to full screen at 7.70.
- **Flash and zoom** (cars, tractors): each burst is 4-5 full-screen clips (0.27 .43 .63 .90 | 2.17 2.33 2.50 | 3.97 4.13 4.33
  4.57 | 5.83 6.00 6.20 6.43), then black with one more small digit until the next burst: 2, 20, 202, 2026 (from 1.07, 2.90,
  4.73, 6.57). One clip fills all digits. From 7.67 the clip inside changes every 0.2 s while the camera flies *through*
  the digits, slow then fast, until the picture is full at about 9.4.

Insets: 16:9, about a third of the frame wide, no border or shadow, hard on, each overlapping the last at a corner. They stay
until the next full-screen clip.

Tutorial steps (CapCut): black background, song, Beats auto generate; type 2026 heavy and frame-size; overlay a clip and mask it
with the text; crop it to one piece, next piece on the next beat; about 6 per digit; on the drop split full-screen clips on
every beat; diagonal overlays; small centred clip scaled up with a white flash; end on the best nights.

Build: `insets` and `mask` in `edit-json.md`; worked example `edits1/max2026` (`plan.py` = clip list, `build.py` = template). Learned there:
for 9:16 stack the digits "20" over "26" so they fill the frame, six 2x3 pieces each; keep dark clips out of the digits or the
shape breaks; show the first piece from frame 0. `check_edit.py` still fails the opening as black and frozen: that is the style.

## cutout-swap (1 edit, 450 thousand likes, `DgO-sVwNKOJ`)

One purple BMW, 7 autumn photos or slow clips, 15 s, 16:9 stored sideways in 9:16. The subject is cut out and stands still while
the world behind it changes. Very little footage is needed.

- **0-3.13, one shot, no cuts.** One lyric word at a time *behind* the car, in front of the landscape: TELL 0, ME .30, ALL .73, THE 1.20,
  WAYS 1.50, TO 1.90, STAY 2.20 (held 0.9 s), then the drop. White, tall condensed high-contrast serif, about half the frame high, the car
  hides the lower part. Hard on and off. Slow push in.
- **Drop 3.13:** the cut-out car stays exactly in place, the background changes **every 2 frames** (0.067 s) through the 7 other
  pictures in a loop (0.47 s per round). The word WAY stays behind the car, in a different typeface per background.
- **Land:** after 1.2-1.9 s the flicker stops on one full picture, held 1.2-1.4 s. That picture's subject becomes the next cut-out.
  Swaps 3.13-4.83, 6.27-8.17, 9.33-11.27, 12.43-13.93; holds between. Heroes: front of car, wheel with wing, car with the road in
  front of it, three-quarter view. No text after the first swap.
- **End:** three plain shots, 13.93, 14.33, 14.80.
- Why it can work: a still subject gives the eye a rest inside the fastest cutting, and the holds make each burst feel new.
- **Flicker, do not copy as is:** the original reaches 7 light/dark flashes a second, over the limit of 3 (seizure risk). Grade all backgrounds
  to the same brightness, or hold each picture longer, until `check_edit.py` passes strobe.

Build: worked example `edits1/max_swap` (`heroes.py`, `mattes.py`, `backs.py`, `build.py`; new edit = new hero list and background list).

- Cut-outs: `rembg` with `birefnet-general-lite`, about 12 s a frame on this PC, so only every 3rd-6th frame, the rest by optical flow.
  `isnet-general-use` is 5x faster but lost the car, the hand and the trophy. Run it in the background.
- Pick heroes that stay inside the frame for the whole swap. Something half outside (trophy, hand) pops in and out of the matte.
  Look at every key matte on green; mask out strangers who walk in.
- `backs.py` evens out brightness per picture and per region: 2 frames per background then measured 2 flashes a second, against 7
  in the original.
- Vertical: hero's head at about 28% of the height, words at 10-37%, so hair covers only the lower part of the letters.

## place-and-race (1 edit, 24 thousand likes, `DhAxfDwzA-H`)

F1 as a travel film. 14.7 s, 82 BPM, 16:9 sideways, no text, no flash, no shake. Cuts sit on the beat grid (95% on a half beat, 2.1x
chance; 1.7x on strong hits).

- **0-2.9:** 8 shots of half a beat (0.37 s): car, driver, crowd, car, driver, coast, car, skyline.
- **2.9-5.9:** one 3 s aerial of the city. A glowing F1 logo fades up lying *in* the scene, tracked to the ground, with red-orange light
  spilling around it, slowly growing. This is the only effect, placed in the longest shot.
- **5.9-14.7:** one shot per beat (0.74 s), strictly alternating **action / place / person**: car, track at night, mechanic, circuit from
  above, race, side pan, winner, grandstand at sunset, drivers talking, fireworks, landscape, car.
- Look: teal and amber, lifted soft highlights, heavy local contrast. Fast start, calm middle, steady end: the reverse of build-and-drop.

## night-portrait (1 edit, 194 thousand likes, `Dec0R8BgPKB`)

One white car at night. 12.5 s, true vertical, **9 shots, no effects, no text**. Proof that photography alone can carry an edit.

- One shot per 4 beats (1.3 s), all cuts on the beat, last shot 2.1 s. No build: the pace never changes.
- Order: whole back, whole front, front corner, tail, side, rear corner, headlight, wheel, then **head-on and symmetrical** to finish.
  Wide, then details, then the strongest view last.
- Almost still: camera drift 0-4% of the width per second, slow slide or handheld. Never a zoom effect.
- One colour idea: cold blue-grey night plus the car's own **amber lights switched on** in nearly every shot, and their glow on the asphalt.
  Mean brightness 63 of 255. Lamp or bokeh in the upper third, empty ground below.
- With supplied footage: pick shots with one light colour, use speed 0.5-0.6, `look` cool with contrast, and leave everything else out.

## Openings

- First cut at 2.7 s (1.4-6.0): the popular set does not rush. The first *picture* does the work, so it must show the
  subject or a question at once.
- Many of these edits open on a fade from black or a name card. They were made for YouTube, where a viewer has already clicked.
  In a swipe feed the viewer has not, so start on a full-brightness frame. This is judgement, not a measurement.
- Text in the first second is common when the picture alone does not explain itself.

## Endings

- Common: the last strong hit, then one slower shot, desaturated, 1-2 s. Cut there; do not let the song trail off.
- For looping apps, end on a frame that leads into the first one and set both audio fades to 0. The measured edits rarely
  loop, so this is a platform idea and not a finding.
