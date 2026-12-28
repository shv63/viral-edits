# What was measured, and how far to trust it

December 2026. 162 edits of 8-75 s found through YouTube search: 108 popular (195 thousand to 30.7 million views) and 54
low-view controls (under 8 thousand). Genres: anime, football, basketball, F1, cars, gaming, films, series, k-pop, velocity,
travel (one edit). Each was measured with `analyze_edit.py`; the popular ones were also looked at as frame strips.

## Popular against low-view

Medians. The p value says how easily chance alone gives such a gap; with 37 comparisons only values below about 0.001 count.

| measure | popular | low-view | p |
|---|---|---|---|
| **cuts on strong hits, times chance** | **1.35** | **1.00** | **0.0005** |
| cuts on any beat or half beat, times chance | 1.15 | 1.05 | 0.11 |
| cut time relative to the hit | -0.05 s | 0.00 s | 0.02 |
| cuts per second | 0.69 | 0.66 | 0.33 |
| median shot | 0.79 s | 0.90 s | 0.41 |
| first cut | 2.7 s | 3.6 s | 0.64 |
| flashes per 10 s | 1.3 | 0.7 | 0.07 |
| shake, zoom, ramps | same | same | 0.6+ |
| saturation | 117 | 113 | 0.10 |
| loudness | -9.9 LUFS | -11.9 LUFS | 0.08 |
| length | 33 s | 29 s | 0.22 |
| drop position | 34% | 37% | 0.54 |
| cut rate after / before the drop | 0.87 / 0.30 | 0.89 / 0.25 | 0.6 / 0.17 |

The strong-hit result was checked again inside each genre (shuffling labels within genre: p = 0.00025; higher in 8 of 9
genres, F1 the exception) and on edits with 12 or more cuts only (1.40 against 1.07, p = 0.001).

**Reading it:** the usual advice of faster cuts, more flashes and more shake describes *all* edits, good and bad. It is the
style, not the advantage. Do not add effects to make an edit "more viral".

## Added later: two edits supplied by the user

Night-car lyric edits, 15.7 s, measured the same way; see `invert-lyric` in `structures.md`. They are not part of the 162
and change none of the numbers above. Their cuts always fall on the half-beat grid (1.3x chance).

Later still: three "2026" year reels and a tutorial, see `year-reel`. Also outside the 162. Cuts on strong hits 1.13-1.31x
chance; 1.6-2.3 cuts per second, about three times the popular median, because the format is a rapid recap.

Then three Instagram posts the user picked (24, 194 and 450 thousand likes), see `cutout-swap`, `place-and-race`, `night-portrait`. All are
12-15 s, half the YouTube median, with no flash effect or shake. Two of three hold one shot for 3 s. Cuts on strong hits: 1.7x, 0.6x and
too few to measure, so the hit rule is not needed when one strong visual idea carries the edit. Three posts prove nothing by themselves.

## Limits

- Correlation. Careful editors may sync better *and* have better taste, footage, songs and followings.
- Not measured, and probably larger: who or what the edit is about, the song, timing with a trend, channel size.
- YouTube only, mostly landscape, several years of uploads. TikTok and Reels may differ. No retention data.
- The two groups were found with partly different searches, so they are not perfectly matched.
- "Strong hit" = an onset above 30% of the song's strongest. "On" = within 0.05 s, allowing one constant offset per edit.
- Cut detection was checked on rendered timelines with known cuts: 21 of 21 found (many clips), 15 of 16 (dialogue then
  drop), but only 8 of 13 when every shot came from one clip. So cut counts for velocity edits are too low, and
  "planned cuts not visible" from `check_edit.py` is normal for that structure.

`benchmarks.json` holds the 25th, 50th and 75th percentiles per structure; `check_edit.py` compares against it.

## Study more

`fetch_refs.py` finds, measures and makes sheets for any niche or link. Prefer what it shows for the user's own niche over
the general numbers here. TikTok and Reels links work when yt-dlp can reach them.
