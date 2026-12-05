# Cat and item animations — design

Status: draft for Peter's review, 2026-12-06.

## Intent

Make the typing companion feel more alive, and make the accessories feel more rewarding
to earn by giving them a bit of motion: wings that flap, a dragon that breathes fire, a
party hat that throws confetti. Every cat gets a few small habits of its own (blinking,
a stomp on Enter), and the rarer items get the showier effects.

## Goals

- Every cat style blinks, stomps on Enter, squints after a run of Backspaces, and
  squashes slightly when it pops in.
- The items on the list below each get their own motion or effect.
- Big effects such as fire and confetti can spill past the cat's outline, but the cat stays
  the same size and in the same spot next to the caret as today.
- Animations never fight each other: at most one burst effect plays at a time, and
  every pairing of items still looks right.
- Typing still feels instant. A new picture never makes the cat stutter in a way someone
  would notice.
- One switch in Settings turns all of this off, and the overlay then looks exactly as it
  does today.

## Non-goals

- The settings cat stage, the wardrobe tiles, achievement art, the website and the advert
  keep their still poses for now. Playing the animations in the wardrobe try-on is a
  natural follow-up.
- No sound.
- No idle, yawn or sleep animations: the cat is only on screen while you type.
- No ear flick. The ears are part of each cat's single continuous outline, and ear
  accessories and hats would come loose from a moving ear.
- No head tilt or bob, for the same reason: hats and glasses are not attached to the head.

## Anti-goals

- A cat that is busier than the text you are typing. Effects are short and occasional,
  never a constant swirl.
- Fire, confetti or anything else drawn over the caret or the text being typed.
- Reading or keeping what someone types. Enter and Backspace are recognised as key
  kinds, the same way space already is; no characters are kept.

## Approaches considered

1. **Render each animation moment the first time it's needed, then keep it** (chosen by
   Peter). The existing SVG renderer also takes an animation state, draws the full
   picture and caches it. It keeps a single drawing path and all the existing layer rules.
   The first time a combination appears it costs about 5 ms to render at 100% and about
   20 ms at Retina size, so likely frames are rendered ahead of time in the background.
2. **Stack separate layers** (back item, cat, effects) each frame. Combinations are cheap,
   but the cat and its items are interleaved (the collar sits behind the paws, some item
   parts sit in front of the body), so the layers don't split cleanly, and on macOS every
   stacked frame would have to be re-encoded.
3. **Add a fixed set of extra poses** pre-rendered at launch. Blink, flap and fire can't
   happen together without the pose count multiplying, and launch rendering grows a lot.

## The margin (decided by Peter: option b)

The overlay window gains a transparent margin around the cat so effects can spill past it.

- In the artwork's 120-unit space, the overlay canvas grows from `0 0 120 120` to
  `-36 -30 192 150`: 36 units on each side, 30 on top, none at the bottom (there is
  already empty space under the paws). Exact numbers are the builder's call if a
  particular effect needs a little more.
- The margin applies to the overlay only. `load_frame` callers (settings, wardrobe,
  achievements, notifications) keep their 120 square.
- Placement is still worked out from the cat's own 120-unit box, then the window is
  offset by the margin. The cat lands on exactly the pixel it lands on today. Effects near
  a screen edge are simply clipped by the screen.
- The window stays click-through on every platform. Windows keeps its all-or-nothing
  transparency, so every effect is drawn as solid shapes with no soft glows or
  half-transparent smoke.
- When animations are switched off, the margin stays. Nothing is drawn in it, so the
  result looks the same as today, and there is only one window geometry to maintain.

## What animates

### Every cat

| Animation | When it plays | What you see |
|---|---|---|
| Blink | Every 2.5–5 s (random) while visible | Eyes become short closed arcs for ~120 ms. |
| Enter stomp | On Enter | Both paws down (the excited pose) and the whole cat squashes ~6% toward the baseline, then springs back over ~160 ms. |
| Oops | 4 or more Backspaces within 1.5 s | Eyes become `> <` squints and a small sweat drop appears for ~600 ms. |
| Pop-in | When the cat first appears | A quick squash and stretch over ~180 ms, then settles. |

### Items

Two kinds of item motion:

- **Item motion**: the item itself moves while the cat is on screen. Several can run at
  once because they move only their own item.
- **Bursts**: a short effect that flies off the item, often into the margin. Only one
  plays at a time (see below).

| Item | Item motion | Burst |
|---|---|---|
| Dragon wings | Flap (4-frame loop, faster while typing fast) | **Fire**: during a fast-typing streak (excited pose held for ~1.5 s), the mouth opens and a short flame jet sweeps out to the side away from the caret. Cooldown ~8 s. |
| Angel wings, butterfly wings | Flap | — |
| Golden wings | Flap | Glint on a wing tip every ~5 s |
| Superhero, royal and adventure capes | Flutter while typing fast, rest otherwise | — |
| Party hat | — | Confetti pops out of the top every 100 keystrokes |
| Wizard hat | — | A small sparkle burst on Enter |
| Headphones | — | A music note or two drift up every ~4 s of steady typing |
| Crown, sunglasses, star glasses | — | Glint every ~5 s |
| Heart glasses | — | Two or three small hearts pop up every ~50 keystrokes |
| Chef's hat | — | A small puff of steam every ~6 s |
| Bell collar | The bell swings toward the paw that just tapped, then settles over ~300 ms | — |
| Fishing rod | The bobber dips every few seconds | — |
| Frog hat | The frog blinks a beat after the cat blinks | — |
| Leaf sprout, daisy clip, sunflower clip | Sway toward the paw that just tapped | — |

Timings are starting points. The builder tunes them by watching the result, and they
live in one table so they are easy to change.

## How animations share the stage

- **One burst at a time.** A small scheduler owns bursts. If a burst triggers while
  another is playing, it waits up to 1 s and is then dropped. When two trigger together,
  the rarer item (higher achievement target) goes first. There is a 2.5 s gap between
  any two bursts, so effects stay occasional.
- **No bursts while appearing or fading.** Nothing new starts during the pop-in or once
  the fade-out has begun. A burst already playing finishes during the fade.
- **Item motion always runs.** Flap, flutter, swing and sway run alongside bursts and
  alongside each other. They don't overlap on screen: there is one item per slot.
- **Face changes have a fixed order.** Fire forces the open mouth. Oops replaces the eyes
  and suppresses blinking while it shows. Blinking during a tap is fine. Glasses keep
  drawing over the eyes, so behind dark lenses a blink simply isn't visible (no special
  rule).
- **The squash moves the cat and what it's wearing, not the effects.** Enter stomp and
  pop-in squash the cat together with its items. Confetti and fire that have already left
  the item don't squash.
- **Fire direction.** The flame goes toward the side of the cat away from the caret
  (right for the default above-right placement), so it never covers the text.

## How it is built

- **Animation state.** A small pure object, called the director here (the name is the
  builder's call), turns key events plus time into the state for the current frame:
  pose, eyes (open, blink, oops), mouth, squash step, item-motion frame and burst
  frame. It replaces `AnimationState.frame_name` as the source of what to draw. Visibility
  and fade stay in `AnimationState`. Frames are quantised to fixed steps (item motion
  ~8 fps, bursts ~12 fps), so the set of possible pictures is small and repeats.
- **Key kinds.** Key events gain an optional kind (`enter`, `backspace`) alongside the
  paw. Classification lives with the existing Windows and portable classifiers. Nothing
  else about the key is kept.
- **Rendering.** `posed_svg` gains an animation-state argument and a margin flag.
  Animated items mark their moving parts with ids, and the renderer transforms or swaps
  those parts. Burst artwork is new SVG in `assets/effects/`, added as its own layer
  above the cat. Still poses with no state render exactly as they do today; existing
  tests and callers are unaffected.
- **Caching and warming.** Rendered frames are cached per cat style, size and outfit with
  a size cap, so memory stays bounded. When the outfit or size changes, and when a new cat
  style is chosen for an appearance, the item-motion and blink frames for the four poses
  are rendered in the background (idle callbacks, like today's frame hydration). Burst
  frames are rendered when their trigger becomes likely: fire once a fast streak starts,
  confetti a few keys before the hundredth.
- **Platforms.** Windows and Linux keep using Tk images keyed by the frame state. Linux
  caches its window-shape rectangles per frame instead of recomputing them on every
  change. macOS keeps its native image view, keyed the same way.
- **Setting.** `AppSettings` gains `animations: bool = True`, shown as an "Animations"
  switch on the Behavior shelf. Off means the director always reports today's four
  poses.

## Testing

- The director is pure: tests feed it key events and times and check the state it
  reports, including every row of "How animations share the stage".
- Rendering tests check that each animated item and each burst renders for every cat
  style, every pose and the supported sizes, and stays inside the margin canvas.
  - With animations off, pictures match today's pixel-for-pixel in the cat area.
  - The 120-square `load_frame` output is unchanged.
- Placement tests check that the cat's pixels land where they did before the margin.
- A timing check confirms that a warmed cache serves a frame with no render, and
  that warming runs in idle callbacks rather than inside the 16 ms tick.

## Left to the builder

- Exact artwork for each item motion and burst, within the existing flat style and stroke
  weights.
- Exact timings, frame counts and the cache size cap.
- How animated parts are marked in the accessory SVGs.
- How the list is split into commits. A sensible order: margin and placement, then the
  director and the cat animations, then dragon wings end to end, then the remaining items.
