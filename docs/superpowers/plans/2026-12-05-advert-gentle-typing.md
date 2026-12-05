# Advert Burst Lines and Gentle Typing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add burst lines at the cat's landing, shorten and enlarge the typed line, thin out the key presses and soften the clicks.

**Architecture:** Text and press schedules live in the pure `src/timeline.mjs`; click softening is a pure function in `src/mix.mjs` applied by `scripts/build.mjs` to the recorded sounds; burst lines are an SVG in `src/index.html` tweened by `src/stage.js` from `ARRIVE_BEATS.land`.

**Tech Stack:** Node 26 (`node --test`), HyperFrames 0.9.45, GSAP 3, FFmpeg.

**Spec:** `docs/superpowers/specs/2026-12-05-advert-gentle-typing-design.md`

## Global Constraints

- Typed line, exactly: `Type with a friend.` at 110 px. Word cards unchanged.
- Still 27 s, 1920 × 1080, 60 fps; scene times unchanged; typing starts at 2.3 s.
- No frame depends on anything but its time; GSAP never tweens what `applyFrame` sets; `timeline.mjs` and `mix.mjs` stay free of randomness and clocks.
- Branch `advert-pop-out`; stage by exact path; HyperFrames with `DO_NOT_TRACK=1`.

## Review Focus

1. **Burst lines visible outside their moment** (before 1.18 s or after they fade). Pinned by the 1.15 s and 1.6 s stills in Task 3.
2. **The typed line overflowing at 110 px.** Pinned by the 6.9 s still in Task 3 (at least 120 px clear each side).
3. **Softening that changes timing** (a click moved or lengthened so it no longer lands on its paw). Pinned by `soften keeps length and start` (Task 2) and the check-sync step in Task 4.
4. **The cat's excited face firing on typing bursts.** Pinned by `gentle typing never makes a fast run` (Task 1).
5. **Out-of-order frames during the burst.** Pinned by the out-of-order still comparison in Task 3.

---

### Task 1: Fewer words, gentler rhythm, quieter keys

**Files:** Modify `advert/src/timeline.mjs` (`TYPED_TEXT`, `UNLOCK_KEYS.step` → 0.17, `TRACK_KEYS.step` → 0.25, `KEY_GAIN` → `{ type: 0.55, unlock: 0.35, track: 0.22 }`), `advert/src/advert.css` (`#typed-line` font-size 110px), `advert/tests/timeline.test.mjs`, `advert/README.md` (typed-sentence row).

- [ ] **Step 1: Tests.** In `timeline.test.mjs`: the typed-sentence test expects `TYPED_TEXT.length` (19) presses, first at 2.3 and last at 6.4, still speeding up; the typedChars test expects `TYPED_TEXT.length` at 6.9; replace the `frameState(6.38)` and `frameState(16.01)` "fast typing is excited" assertions with a new test:

```js
test("gentle typing never makes a fast run", () => {
  const all = presses();
  for (let i = 4; i < all.length; i++) {
    const sameScene = all.slice(i - 4, i + 1).every((p) => p.scene === all[i].scene);
    if (sameScene) assert.ok(all[i].t - all[i - 4].t >= 0.34, `fast run ending at ${all[i].t}`);
  }
});

test("the typed line is the short one", () => {
  assert.equal(TYPED_TEXT, "Type with a friend.");
});

test("key clicks are quieter than the scene sounds", () => {
  const keys = soundCues().filter((c) => /^(key-\d|space)$/.test(c.sound));
  assert.ok(keys.every((c) => c.gain <= 0.55), "a key click is too loud");
});
```

- [ ] **Step 2:** `npm test` → the new tests fail (current text, steps, gains).
- [ ] **Step 3:** Change the constants and the CSS size; update the README row (sentence, 110 px).
- [ ] **Step 4:** `npm test` → all pass. **Commit:** `feat: type fewer words, more gently, in the advert`.

### Task 2: Soften the clicks

**Files:** Modify `advert/src/mix.mjs` (add `soften`), `advert/scripts/build.mjs` (apply to `RECORDED_SOUNDS`), `advert/tests/mix.test.mjs`, `advert/SOUNDS.md`, `advert/README.md` (sounds row).

**Interfaces:** `export function soften(samples: Float32Array, { sampleRate: number, cutoffHz: number, attackMs: number }): Float32Array` — returns a new array of the same length: a one-pole low-pass at `cutoffHz`, then a linear fade-in over `attackMs`. Build uses `{ sampleRate: 48000, cutoffHz: 2500, attackMs: 4 }` as named constants.

- [ ] **Step 1: Tests** in `mix.test.mjs`: `soften keeps length and start` (same length; output is 0 before any input and its first non-trivial sample is within `attackMs`); `soften takes the edge off` (a click made of alternating ±0.8 samples has much less sample-to-sample change after softening — sum of squared differences at most a quarter of before); `soften is repeatable` (same input → equal output); `soften never makes it louder` (peak not above the input's).
- [ ] **Step 2:** `npm test` → fail (no export).
- [ ] **Step 3:** Implement `soften`; in `build.mjs` apply it to each recorded sound before mixing. Update `SOUNDS.md` (the files are unchanged; softening happens at build) and the README sounds row.
- [ ] **Step 4:** `npm test` → all pass. **Commit:** `feat: soften the advert's key clicks`.

### Task 3: Burst lines at the landing

**Files:** Modify `advert/src/index.html` (an `<svg id="burst">` with 8 `<line class="burst-line">` inside `#cat-spot`, after `#cat-rig`), `advert/src/advert.css`, `advert/src/stage.js` (`catArrives`).

Lines: ink `#302a33`, round caps, about 10 px thick and 50 px long, evenly spaced around the cat's head and body, starting just outside its outline. From `ARRIVE_BEATS.land` over `BURST = 0.33` s each line moves about 60 px outward along its own angle while shrinking and fading to 0. Hidden (opacity 0) before `land` and after the fade. GSAP only; explicit values; `immediateRender: false` after the first set.

- [ ] **Step 1:** Implement.
- [ ] **Step 2:** `npm test`; banned-feature grep (`transition|animation|@keyframes|setTimeout|requestAnimationFrame|Math\.random|Date\.`) on `src/stage.js src/advert.css` → no output; `npm run build`; lint and check → 0 errors, accepted warnings only.
- [ ] **Step 3:** `npm run snap -- 1.15,1.2,1.3,1.45,1.6,2.6,4.5,6.9,16.0,21.0 -o renders/gentle` and look at each: no lines at 1.15; lines bursting at 1.2; spread and fading at 1.3; nearly gone at 1.45; none at 1.6; the typed line "Type with a friend." part-typed at 2.6 and 4.5, whole at 6.9 on one line with at least 120 px clear each side; later scenes unchanged.
- [ ] **Step 4:** Out-of-order: snap `20,1.3` and compare with the in-order 1.3 s still (same picture; sub-visible edge differences are the accepted kind).
- [ ] **Step 5: Commit** `feat: burst lines when the cat lands`.

### Task 4: Render and hand over

- [ ] `npm run render`; ffprobe 27.0 s, 1920×1080, 60/1, audio; `check-sync` after 0.5 → 1.16–1.22, after 1.5 → 2.28–2.34, after 23.0 → 23.08–23.14; loudness max between −6 and −0.5 dB; view MP4 frames at 1.2, 1.3, 6.9, 16.0; send the MP4.
