# edit.json: the timeline format

Read this before writing or changing a timeline by hand. All times are seconds on the edit timeline unless stated.
Relative paths are relative to the edit.json file.

```json
{
  "size": [1080, 1920], "fps": 60, "end": 18.4,
  "music": "song.m4a", "music_start": 61.52,
  "look": "phonk",
  "shots": [
    {"at": 0,    "src": "a.mp4", "in": 12.0, "speed": 0.6, "focus": 0.4, "fx": ["zoom_in"]},
    {"at": 6.38, "src": "b.mp4", "hit": 33.2, "hit_at": 6.41, "speed": "in",
     "fx": [{"type": "punch", "at": 6.41}, {"type": "flash", "at": 6.41}]}
  ],
  "texts": [{"at": 0.3, "end": 2.6, "text": "he was never\nthe same", "style": "clean"}],
  "sfx": [{"at": 6.41, "file": "impact", "gain_db": -8}]
}
```

## Top level

| key | default | meaning |
|---|---|---|
| `size` | `[1080,1920]` | output size. `[1920,1080]` for landscape, `[1080,1350]` for feed |
| `fps` | 60 | 60 makes slow motion and shake smooth; 30 renders about twice as fast |
| `end` | required | total length |
| `music`, `music_start`, `music_gain_db` | - | song, where in the song the edit begins, level |
| `duck` | - | `[{"from":0,"to":3,"gain_db":-12}]` lowers music under dialogue |
| `fade_in`, `fade_out` | 0.01, 0.25 | audio fades. `0` for both on a loop |
| `look` | `clean` | `none clean vivid phonk film dream bw`, or an object with `contrast sat gamma lift warmth bloom vignette grain sharpen` |
| `peak_db` | -1.5 | limiter ceiling |
| `crf` | 17 | lower is better quality and a bigger file |

`drop` and each shot's `clip` are notes from the drafter: the checker reads `drop`, the renderer ignores both.

## Shots

A shot lasts until the next shot's `at`.

| key | meaning |
|---|---|
| `src` | video file |
| `in` | source time of the first frame |
| `hit` + `hit_at` | instead of `in`: this source moment lands at this timeline time (default the shot start), whatever the speed does. This is how a kick, landing or head turn is put on the beat |
| `speed` | number, a ramp name, or points `[[0,3],[0.4,0.4],[1,2.5]]` = [position in shot 0-1, speed] |
| `focus` | crop position 0 left to 1 right, or `[x, y]` |
| `fit` | `crop` (fill), `bars` (whole picture on black), `blur` (whole picture on a blurred copy) |
| `trim_bars` | `[x,y,w,h]` fractions: the picture inside baked-in black bars. `scan_clips.py` fills this in |
| `zoom` | constant zoom, e.g. 1.15 |
| `look` | override for this shot, e.g. `bw` until the drop |
| `volume` | the clip's own sound, 0-1. Constant speed only |
| `smooth` | `false` turns off optical flow in slow motion, if fast limbs look melted |

Ramps: `in` arrives fast and settles into slow motion, `out` hangs then rushes to the cut, `slow-hit` rushes, hangs in
the middle, rushes out (the classic velocity move; put `hit_at` at the middle of the shot).

A shot uses average speed x duration of source: about 1.2x for `in` and `out`, 1.5x for `slow-hit`. The renderer warns
when a shot runs off the end of its file, but not when it runs past a cut *inside* the file: the preview sheet shows that.

## Effects

A name, or `{"type":"shake","at":7.2,"amp":0.03,"decay":0.2}`. `at` defaults to the shot start; give it to hit a beat
inside a shot. All decay on their own.

| fx | does | default amp |
|---|---|---|
| `punch` | zoom jumps in, settles back | 0.14 |
| `shake` | camera shake that dies out | 0.022 (of width) |
| `flash` | white flash | 0.75 |
| `rgb` | colour split | 0.012 |
| `whip` | enters with a blurred slide; `"dir"` left/right/up/down | 0.45 |
| `blur` | snaps into focus | 26 px |
| `spin` | enters slightly rotated | 9 degrees |
| `zoom_in`, `zoom_out` | slow push over the whole shot | 0.10 |
| `dark` | black for `decay` seconds *before* its `at`. Always give `at` | 1.0 |

## Text

`text`, `at`, `end`, `style`, optional `pos` `[x,y]` 0-1 (centre of the text), `size` (fraction of width), `color`,
`font` (path), `anim`, `align` (`center` or `left`), `leading` (line height, 1.12), `blend`.

`"blend": "invert"` makes the letters the negative of the picture behind them (no colour, no shadow). Dark shots only.

`"words": [[5.0, "TITLE"], [7.8, "\nLINE"], [8.4, "TWO"]]` instead of `text` and `at`: each word appears at its time and
stays until `end`. The layout is fixed from the start, so nothing jumps. `\n` starts a new line. Both default to `anim` `none`.

Styles: `clean` small spaced letters, `caption` heavy with outline, `bold` very large, `serif` italic.
Animations: `fade`, `pop`, `type` (typewriter, `cps` letters per second), `none`.

On vertical video keep text inside about x 0.10-0.85 and y 0.12-0.78: app buttons and captions cover the rest. Published
safe zones disagree and apps change them, so treat this as a cautious middle, not a spec.

## Gate: brightness of the whole frame, text included

`"gate": [{"from": 3.33, "to": 4.63, "rate": 10, "dip": 0.033, "level": 0.33}]`

| key | default | meaning |
|---|---|---|
| `mode` | `strobe` | `strobe`: one dark dip of `dip` seconds per 1/`rate` s. `flicker`: a new random level each 1/`rate` s |
| `rate` | 2.8 | dips or changes per second. Above 3, `check_edit.py` must still report strobe 3 or less |
| `level`, `high` | 0.33, 1.3 | darkest level; brightest level (`flicker` only) |
| `dip` | 0.05 | length of a dip; use 1/fps for a single frame |

Two more text keys: `"behind": true` draws the words between the shot and the insets, so a cut-out inset (`matte`) stands in front of
them. `"box": [x,y,w,h]` with a `font` stretches one word to fill exactly that area (tall poster letters from any font).

## Insets and masks

A shot may use `"src": "black"`. `"insets"` puts smaller clips on top of the shots, hard on, no border; later ones cover earlier ones:

`{"at": 10.43, "end": 11.40, "src": "a.mp4", "in": 3, "speed": 0.6, "box": [0.46, 0.14, 0.5, 0.21]}`

| key | meaning |
|---|---|
| `box` | x, y, w, h as fractions of the frame; the clip is cropped to fill it (`focus`, `trim_bars`, `look` work as in shots) |
| `end` | default: the end of the shot it starts in. May span several shots |
| `box_to` + `grow` | grows from `box` to `box_to` between the two times in `grow`; keep the same proportions |
| `matte` | a grey video with the same length and framing as `src`: white is kept, black is cut away. For cut-out subjects |
| `masked` | true: visible only inside the characters of the top-level `mask` |

`"mask": {"text": "20\n26", "font": "impact.ttf", "box": [0.08, 0.13, 0.84, 0.67]}`: each character is stretched to fill its cell.
A clip that is too short holds its last frame. Cut many-inset clips to small files first: every inset is its own decoder.

## Sound effects

`file` is a path, or a built-in made by the script: `impact`, `whoosh`, `riser`. Built-ins are aligned by their loudest
point, so `at` is the moment you want to feel, and a riser ends at `at`.
