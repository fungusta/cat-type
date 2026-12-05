# Advert pop-out opening — design

Status: approved by Peter, 2026-12-05. Builds on `2026-11-14-advert-video-design.md`.

## Intent

Make the cat's first appearance in the advert livelier: instead of simply growing in,
it springs up, lands with a squash, wobbles, then says hello with a blink and a smile.
Re-render so the video shows the app's current cat art (which now has a pink nose).

## Goals

- The opening reads as a character arriving, not a shape scaling in.
- Everything after the opening is unchanged: typing still starts at 2.3 s and the video
  stays 27 s.
- The pop sound lands on the frame the cat lands.
- The advert's tests pass on `main` again (one test hard-codes 30 accessories; the app
  now has 42).

## Non-goals

- No meow or any new sound (Peter changed his mind about cat noises).
- No new artwork. The new ginger drawings in `assets/shirt-cats/` are not used.
- No change to any scene after 2.3 s.

## Anti-goals

- A wobble so long it is still moving when typing starts.
- Anything that makes a frame depend on anything other than its time.

## Approaches considered

1. **Animate the existing cat with tweens** (chosen): rise, stretch, squash, wobble on the
   cat's wrapper, a blink on its eyes, and the existing excited mouth for the smile.
   No new art, fits the gap that already exists.
2. Use the new full-body ginger "wave" drawing for the opening, then switch to the usual
   cat. Rejected by Peter: he chose the app's current cat.
3. Add a meow with an open mouth. Dropped by Peter.

## The opening, beat by beat

| Time | What you see | Sound |
|---|---|---|
| 0–0.9 s | Cursor blinks (unchanged). No cat. | — |
| 0.9 s | Cat shoots up from below its resting spot, stretched tall and thin. | — |
| ~1.08 s | Overshoots a little above its spot. | — |
| ~1.18 s | Drops back and lands squashed wide. | Pop (moved here from 0.9 s) |
| 1.18–~1.5 s | Springs back to normal shape with a small wobble; at rest by ~1.5 s. | — |
| ~1.55 s | Quick blink. | — |
| ~1.65–2.05 s | Open-mouth smile (the cat's existing excited mouth). | — |
| 1.4–2.2 s | Camera pushes in (unchanged). | — |
| 2.3 s | Typing starts (unchanged). | Key clicks (unchanged) |

Exact distances, stretch amounts and easing are the builder's call within these beats.

## How it is built

- The arrival beats live in `src/timeline.mjs` as one exported object (replacing
  `ARRIVE_POP`), so the pop sound and the landing tween use the same number.
- The smile is a window in `frameState`'s `excited` (pure, testable); `applyFrame` already
  shows the excited mouth from it.
- The rise, squash, wobble and blink are GSAP tweens on elements `applyFrame` never sets
  (`#cat-rig` position/scale/opacity, the opening look's `.cat-eyes`), built from
  explicit start and end values so any frame can be asked for in any order.
- The accessory-count test checks the catalog against the number of `Accessory(` entries
  in `cat_accessories.py` instead of a fixed 30.
- Work happens on branch `advert-pop-out`; nothing reaches `main` until Peter says so.
