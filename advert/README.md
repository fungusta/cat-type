# Cat Type advert

This folder renders the Cat Type advert (1920x1080, 60 fps MP4 with lofi music and sound effects) in two cuts: the full 27-second advert, and a 22-second short cut without the "Track your productivity." card and stats scene. It uses the [HyperFrames](https://hyperframes.heygen.com) CLI: an HTML page with a GSAP timeline is seeked frame by frame in headless Chrome and encoded with FFmpeg. It is separate from the desktop app and from `site/`.

Run every command from this folder. You need Node and FFmpeg (`brew install ffmpeg`); HyperFrames uses the installed Google Chrome.

## Commands

| Command | What it does |
| --- | --- |
| `npm test` | Runs the unit tests in `tests/` (`node --test tests/`). |
| `npm run build` | Builds both cuts into `build/full/` and `build/short/` (`node scripts/build.mjs`). |
| `npm run snap -- 0.5,1.5` | Captures still PNGs of the full cut at the given seconds (`npm run snap:short -- …` for the short cut, in its own seconds). |
| `npm run render` | Renders both cuts at 60 fps, high quality: `out/cat-type-advert.mp4` (full) and `out/cat-type-advert-short.mp4` (short). `npm run render:full` or `render:short` renders one. |

`build/`, `out/`, `renders/` and `node_modules/` are generated and never committed.

## Changing the advert

Almost everything you might want to change is a constant near the top of `src/timeline.mjs`. Times are in seconds from the start of the full advert (0 to 27), and the short cut follows automatically. After any change, rebuild and look at stills before re-rendering (see "Rebuild, preview and re-render" below).

| To change | Edit | Notes |
| --- | --- | --- |
| The words on the three butter-yellow cards | `CARDS` (`text`) | Each card has a `start` and `duration`. If you move a card, also change the matching `<section class="clip card">` `data-start` / `data-duration` in `src/index.html`; the page stops with an error naming the card if they disagree. |
| The sentence the cat types (2.3–4.3 s, then holds until 7 s) | `TYPED_TEXT` | Kept short on purpose ("Type with a friend.") so each word lands. It is always typed over the same 2 s (`TYPE_SPAN`) and speeds up like a person finding their rhythm: `TYPE_PACE` sets the first, hesitant gap between letters and the `ratio` each gap closes in on a steady pace by, so most of the speed-up lands in the first word. It then stays on screen until the first card; a longer sentence types faster and busier (the gentle-typing test fails if any five keys come in under 0.34 s). It is one line at 110 px with no width check, so take stills at 6.5 s to see it fits. Spaces make both paws tap. The cat's face only opens for its hello smile (`ARRIVE_BEATS.smile`) and its proud smile after pressing Enter (`ENTER_BEATS.smile`), never while typing. About half a second after the last key it presses Enter (`ENTER_BEATS`): a two-paw stomp, a squash, the landing's burst lines and a soft pop, then the smile and one blink, so the line never just sits there before the first card. |
| The end card | `END` (`title`, `line`, `url`) | |
| The outfits | `LOOKS` | Each look is a cat colour (`gray`, `ginger`, `black-white`, `brown-tabby`, `charcoal` or `white`: files in `assets/vector-cats/`) and an outfit of `hat`, `glasses`, `neck`, `back` or `ears` slots. Accessory ids are the first column of `cat_accessories.py` (files in `assets/accessories/`). The build stops if an id is unknown, is a secret (`hidden=True`) one, or is worn in the wrong slot. |
| Which outfit is worn when, and in what order | `CUSTOMISE_LOOKS`, `CUSTOMISE_PACE`, `LOOK_CHANGES` | The "Customise it." scene (8–13 s) runs through `CUSTOMISE_LOOKS` in order: add, remove or reorder looks there (no two cats in a row may share a colour, and no outfit may repeat). `CUSTOMISE_PACE` sets the first and last change and the `ratio` each gap shrinks by (below 1 = slow to fast). Every change gets a squash and a swap sound automatically. Outside that scene, `LOOK_CHANGES` lists `{ t, look }` in time order. |
| The three unlocks (14–18 s) | `UNLOCKS` | `t`, accessory `id`, the name shown, and the keystroke `target`. The keystroke counter climbs from 0 at the start of the unlock scene through each `target` at its `t` (`COUNTER_POINTS` follows automatically), and each unlock gets a chime. |
| The stats (19–23 s) | `STATS` | The seven daily bars (`week`, `labels`) and the all-time total; `today` (the last bar) and `last7` (the sum of the bars) follow from `week` automatically. The page stops with an error if a total is too wide for its box. |
| The cuts | `CUTS` | Each cut keeps stretches of the full advert (`keep`, `[from, to)` in full-advert seconds) and plays them back to back; `short` keeps `[0, 18]` and `[23, 27]`. The build makes one project per cut, setting the page's lengths and dropping the word cards the cut leaves out, and the page plays the kept stretches in turn. A new cut also needs an arrangement in `ARRANGEMENTS` in `src/music.mjs`, so its music ends on its own final chord. |
| Scene timing | `SCENES` | Start and end of each scene. Typing, bar and beat timings sit below it (`TYPE_START`, `TYPE_SPAN`, `TYPE_PACE`, `UNLOCK_KEYS`, `TRACK_KEYS`, `STATS_FROM`, `STATS_TO`, `BAR_START`, `BAR_STAGGER`, `BAR_GROW`, `ARRIVE_BEATS`, `ENTER_BEATS`, `END_BEATS`). Changing the total length (`DURATION`, 27) also needs `CUTS` and the three `data-duration="27"` values in `src/index.html` (the build sets them for each cut from there); the page stops with an error naming the element if one disagrees. |

### Word card text size

The three word cards share one text size (150 px, `.card-text` in `src/advert.css`), so they look alike. When the page loads, it measures each card line and each end-card line; if one is wider than the frame less 120 px a side, the snapshot or render stops with an error such as `#card-track "..." is <width> px wide; cards must fit in 1680 px` (a render exits with code 1 and writes no video). Shorten the words (or lower the shared size for all cards) rather than squeezing one card.

### Sounds

Each cut's soundtrack is mixed by `npm run build` into `build/<cut>/sfx/soundtrack.wav`: the sound effects, placed from the cue lists in `src/timeline.mjs`, with the music under them. Every effect is placed from the same constant the picture uses, so moving a beat moves its sound too.

**Music** (`src/music.mjs`): a lofi tune made in code (electric piano, soft bass, half-time drums, a little record crackle), original and licence-free. It is 120 BPM in C major with 2 s bars whose downbeats land just after the cards at 7 and 13 s and the end card. `MELODY` is the tune (one bar per line, in eighths), `ARRANGEMENTS` the chords and bars per cut (the short cut's bar 17 is a half bar that resolves as its end card arrives), and `music()` shapes the level: it dips to `TYPING_DIP` while the cat types and fades out over the last 1.4 s. `MUSIC_GAIN` sets how loud it sits under the effects.

**Sound effects** (`src/effects.mjs`): soft instruments tuned to the music, all put through one small warm room (`room`) so they sound recorded in the same place.

| Sound | Made from | Where its timing and volume live |
| --- | --- | --- |
| Key clicks (one per paw tap) | `sfx/key-1.wav` … `sfx/key-6.wav`, taken in turn | Follows the paw taps automatically. Volume per scene: `KEY_GAIN` (`type`, `unlock`, `track`). Muffled at build time by `KEY_SOFTENING` in `scripts/build.mjs` (lower `cutoffHz` for a duller click, longer `attackMs` for a softer start). How busy the typing is: the `step` in `UNLOCK_KEYS` and `TRACK_KEYS` (seconds between clicks). |
| Space bar (both paws) | `sfx/space.wav` | Every space in `TYPED_TEXT`; volume `KEY_GAIN.type`. |
| Pop (cat arrives, end card): a soft bloop sliding down onto C | `bloop` | Follows `ARRIVE_BEATS.land` and `END_BEATS.cat` automatically (the same constants the cat's tweens use). |
| Swell (each word card): the card's chord played backwards, peaking on the beat | `swell`, `SWELL_CHORDS` | Follows each card's `CARDS` `start` automatically; starts `SWELL_LEAD` early. |
| Swap (outfit changes): kalimba notes climbing a scale | `kalimba`, `SWAP_NOTES` | Follows the `LOOK_CHANGES` inside the customise scene automatically; quietens as it climbs (`SWAP_TAPER`). |
| Chime (each unlock): a rolled vibraphone chord that lifts each time | `vibes`, `CHIME_CHORDS` | Follows `UNLOCKS` automatically. |
| Tick (each stats bar): a rising kalimba run | `kalimba`, `TICK_NOTES` | Follows `BAR_START` and `BAR_STAGGER` automatically. |

When a scene moves, these still have to move by hand: `SCENES`, `CARDS` plus the matching clip attributes in `src/index.html`, `LOOK_CHANGES`, `UNLOCKS`, the key schedules (`TYPE_START`, `UNLOCK_KEYS`, `TRACK_KEYS`), `END_BEATS`, `CUTS`, `CAT_SPOTS` in `src/stage.js` if a layout changes, and the music in `src/music.mjs` if the cards move off its downbeats; then check stills.

Each `SCENE_CUES` row has a `gain` (1 is the sound's own level), and `LEVEL` in `src/effects.mjs` scales each kind of sound. To swap a key click, replace the file with a 48000 Hz mono 16-bit WAV (the build refuses anything else) and note its source in `SOUNDS.md`. If the mix gets too loud it is scaled down as a whole, so nothing clips.

### Rebuild, preview and re-render

1. `npm test` — the timeline checks.
2. `npm run build` — rebuilds `build/full/` and `build/short/` (page, artwork, soundtrack). Stops with a message if an outfit uses an unknown or secret accessory.
3. `npm run snap -- 6.5,7.5,13.5 -o renders/check` — stills at the seconds you name, plus `contact-sheet.jpg`, in `renders/check/`. Open them to check the change before a full render.
   For the short cut, `npm run snap:short -- 17.9,18.2 -o renders/check-short` (its seconds: the end card starts at 18).
4. `npm run render` — writes `out/cat-type-advert.mp4` and `out/cat-type-advert-short.mp4` (about 1–1.5 minutes each on an 8 GB Mac; see the low-memory note below).

### Not done yet

- An upright, phone-shaped (9:16) version. The advert is 1920x1080 only.

## Screen-recorded ads

`recorded/` turns screen recordings of the real app into ads. Both need `out/cat-type-names.mp4` (`npm run render:names`) for their end card, plus ffmpeg, Python with Pillow, and node.

- **Recorded:** `python recorded/make_ad.py recorded/edit.json` cuts one take (`record_take.py`) into `out/cat-type-recorded.mp4`.
- **Workday:** `python recorded/make_workday.py recorded/workday-edit.json` turns the four-app recording (`record_scenes.py`, `recorded/scenes.json`) into `out/cat-type-workday.mp4`, about 45 s. The camera eases between the views in `workday-edit.json`. The private details in `blur` (Windows path, Google avatar, Gmail address) are pixelated in every source frame. Add `--at 6,20` to get stills in `out/recorded/work/` before a full render, and check any new recording for private details first. Its music is `workdayMusic` in `src/music.mjs`, which loops the tune until the end card.

## Snapshots

`hyperframes snapshot` writes to `<project>/.hyperframes/artifacts/snapshots/<unique dir>/` by default, so `npm run snap` puts stills under `build/.hyperframes/artifacts/snapshots/`. Choose the folder with `-o <dir>` (also `--output=<dir>`), e.g. `npm run snap -- 0.5,1.5 -o renders/snaps`. Stills are named `frame-NN-at-<seconds>s.png`, plus a `contact-sheet.jpg`. On its own, `hyperframes snapshot` also adds an end-of-timeline frame; `npm run snap` passes `--no-end`, so it captures only the `--at` times.

## Rendering on a machine with little free memory

`npm run render` uses several Chrome workers. If the render fails or the machine runs out of memory, render with one worker: `npm run render -- --workers 1`.

## Driving the frame from the timeline

The **setter** pattern works: the renderer seeks the paused timeline to each frame, and a tween on an object with an accessor property re-runs the setter with the value for that time.

```js
const clock = {
  get t() { return current; },
  set t(value) { current = value; draw(value); },
};
tl.to(clock, { t: duration, duration, ease: "none" }, 0);
```

HyperFrames also waits for asynchronous setup: the script may `await` loads before it builds the timeline and sets `window.__timelines["<composition id>"]`. An `<audio data-start data-duration>` clip is mixed into the MP4 at its start time.

## Telemetry

HyperFrames telemetry must stay off. On a fresh clone, before the first HyperFrames command, run `npx hyperframes telemetry disable` (it writes `"telemetryEnabled": false` to `~/.hyperframes/config.json`); check with `npx hyperframes telemetry status`. The npm scripts also set `DO_NOT_TRACK=1`, and any HyperFrames command run by hand should too (`HYPERFRAMES_NO_TELEMETRY=1` also works). Do not run `hyperframes publish`, `auth`, `cloud`, `lambda` or `feedback`.
