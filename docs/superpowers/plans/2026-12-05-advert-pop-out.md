# Advert Pop-Out Opening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the cat's grow-in at 0.9 s with a spring-up, squash, wobble, blink and smile, move the pop sound to the landing, fix the stale accessory-count test, and re-render with the app's current cat art.

**Architecture:** Beat times go in the pure `src/timeline.mjs` (one exported `ARRIVE_BEATS` object used by both the sound cue and the tweens); the smile is a window in `frameState().excited`; the motion is GSAP tweens in `src/stage.js` on properties `applyFrame` never sets.

**Tech Stack:** Node 26 (`node --test`), HyperFrames 0.9.45, GSAP 3, FFmpeg.

**Spec:** `docs/superpowers/specs/2026-12-05-advert-pop-out-design.md` (builds on `docs/superpowers/specs/2026-11-14-advert-video-design.md`)

## Global Constraints

- Typing still starts at 2.3 s; the video stays 27 s, 1920 × 1080, 60 fps.
- No new sounds and no new artwork; `assets/shirt-cats/` is not used and stays untracked.
- Nothing after 2.3 s changes.
- Nothing in a frame depends on the wall clock, `Math.random()`, `requestAnimationFrame`, `setTimeout`, CSS transitions or keyframe animations. `applyFrame` sets every property it owns from `frameState(t)`; GSAP tweens only properties `applyFrame` never sets, with explicit start and end values at explicit positions.
- `timeline.mjs` stays pure: no imports, no DOM, no state.
- Change only files under `advert/` and this plan's two docs. Branch `advert-pop-out`. Stage by exact path. Run HyperFrames with `DO_NOT_TRACK=1`; never `publish`, `auth`, `cloud`, `lambda`, `feedback`.

## Review Focus

1. **Frames asked for out of order during the arrival.** Frame 1.3 after frame 20 must equal frame 1.3 asked first. Pinned by the out-of-order snapshot comparison in Task 2 Step 5.
2. **The cat visible before 0.9 s** (a tween's start state leaking to frame 0). Pinned by the 0.85 s snapshot in Task 2 Step 4.
3. **The pop sound off the landing.** Pinned by `the arrival pop lands with the cat` (Task 1) and the check-sync step in Task 3.
4. **The cat still moving when typing starts.** Pinned by `ARRIVE_BEATS.rest <= TYPE_START` in Task 1 and the 2.2 s snapshot in Task 2.
5. **The smile window colliding with the typing excitement rules.** Pinned by the existing `slow typing is calm…` test (2.35 s calm) staying green.

---

### Task 1: Arrival beats, smile window, accessory-count test

**Files:**
- Modify: `advert/src/timeline.mjs` (`ARRIVE_POP` → `ARRIVE_BEATS`; `SCENE_CUES` pop; `frameState` excited)
- Modify: `advert/tests/timeline.test.mjs`, `advert/tests/build.test.mjs:18`
- Modify: `advert/README.md` (rows that name `ARRIVE_POP`)

**Interfaces:**
- Produces: `export const ARRIVE_BEATS = { rise: 0.9, peak: 1.08, land: 1.18, rest: 1.5, blink: 1.55, smile: 1.65, smileEnd: 2.05 }` (seconds). `ARRIVE_POP` is removed everywhere.
- `frameState(t).excited` is also true for `ARRIVE_BEATS.smile <= t < ARRIVE_BEATS.smileEnd`.
- The pop cue times become `[ARRIVE_BEATS.land, END_BEATS.cat]`.

- [ ] **Step 1: Write the failing tests** in `advert/tests/timeline.test.mjs` (update the import from `ARRIVE_POP` to `ARRIVE_BEATS`; change the existing pop assertion to `[ARRIVE_BEATS.land, END_BEATS.cat]`) and add:

```js
test("the arrival beats run in order and finish before typing", () => {
  const b = ARRIVE_BEATS;
  const order = [b.rise, b.peak, b.land, b.rest, b.blink, b.smile, b.smileEnd];
  assert.ok(order.every((t, i) => i === 0 || t > order[i - 1]), order.join(","));
  const firstKey = presses().find((p) => p.scene === "type").t;
  assert.ok(b.rest <= firstKey && b.smileEnd <= firstKey);
  assert.equal(b.rise, 0.9);
});

test("the arrival pop lands with the cat", () => {
  const pops = soundCues().filter((cue) => cue.sound === "pop").map((cue) => cue.t);
  assert.ok(pops.includes(ARRIVE_BEATS.land));
  assert.ok(!pops.some((t) => t < ARRIVE_BEATS.land));
});

test("the cat smiles hello before typing", () => {
  assert.equal(frameState(ARRIVE_BEATS.smile - 0.01).excited, false);
  assert.equal(frameState(ARRIVE_BEATS.smile).excited, true);
  assert.equal(frameState((ARRIVE_BEATS.smile + ARRIVE_BEATS.smileEnd) / 2).excited, true);
  assert.equal(frameState(ARRIVE_BEATS.smileEnd).excited, false);
});
```

In `advert/tests/build.test.mjs` replace `assert.equal(catalog.size, 30);` with a count taken from the file itself:

```js
const source = readFileSync(join(repoRoot, "cat_accessories.py"), "utf8");
assert.equal(catalog.size, (source.match(/\bAccessory\(\s*"/g) ?? []).length);
assert.ok(catalog.size >= 30);
```

(import `readFileSync` from `node:fs`; `join` is already imported.)

- [ ] **Step 2:** `npm test` from `advert/`. Expected: FAIL — `ARRIVE_BEATS` is not exported; the build test passes already.
- [ ] **Step 3:** Implement in `timeline.mjs`: replace `ARRIVE_POP` with `ARRIVE_BEATS` (values above, with a comment per beat), use `ARRIVE_BEATS.land` in the pop cue, add the smile window to `excited`. In `stage.js` change the import from `ARRIVE_POP` to `ARRIVE_BEATS` and the existing `#cat-rig` tween's position to `ARRIVE_BEATS.rise` so the bundle still builds (Task 2 replaces that tween). Update the two README rows that name `ARRIVE_POP` to name `ARRIVE_BEATS` and say the pop follows `ARRIVE_BEATS.land`.
- [ ] **Step 4:** `npm test`. Expected: all pass (39 tests). `grep -rn ARRIVE_POP advert/src advert/tests advert/README.md` prints nothing.
- [ ] **Step 5: Commit** `advert/src/timeline.mjs advert/src/stage.js advert/tests/timeline.test.mjs advert/tests/build.test.mjs advert/README.md` with `feat: add the advert's arrival beats and hello smile`.

---

### Task 2: The pop-out motion

**Files:**
- Modify: `advert/src/stage.js` (`arriveScene`), `advert/src/advert.css` (eyes pivot)

**Interfaces:**
- Consumes: `ARRIVE_BEATS` (Task 1).
- GSAP owns, on `#cat-rig`: `y`, `scaleX`, `scaleY`, `opacity`; on `.look[data-look="plain"] .cat-eyes`: `scaleY`. `applyFrame` touches neither.

Motion (distances and easing are the builder's call within these beats):
- Before `rise`: `#cat-rig` opacity 0 (set at time 0 so frame 0 shows no cat).
- `rise` → `peak`: opacity 1; from about 140 px below its spot to about 30 px above, stretched (`scaleX` ≈ 0.6 → 0.85, `scaleY` ≈ 1.3 → 1.15), easing out.
- `peak` → `land`: back to `y: 0`, squashed (`scaleX` ≈ 1.18, `scaleY` ≈ 0.82), easing in.
- `land` → `rest`: to `scaleX: 1, scaleY: 1` with a small elastic wobble; exactly at rest at `rest`.
- `blink` → `blink + 0.16`: eyes `scaleY` 1 → 0.12 → 1.
- Every tween after the first uses `fromTo` with explicit values and `immediateRender: false`; the customise squashes (8.6–11.9 s) on `#cat-rig` must still start and end at scale 1.
- `advert.css`: add `.cat .cat-eyes { transform-box: fill-box; transform-origin: 50% 50%; }` beside the paw rule.

- [ ] **Step 1:** Implement `arriveScene` and the CSS rule. Keep the caret blink and camera push lines as they are.
- [ ] **Step 2:** `npm test` (all pass), `grep -nE "transition|animation|@keyframes|setTimeout|requestAnimationFrame|Math\.random|Date\." src/stage.js src/advert.css` (no output), `npm run build`, `DO_NOT_TRACK=1 npx hyperframes lint build` and `check build` (0 errors; accepted warnings only: 4 × `nested_structure_needs_subcomposition`, `first_frame_empty`, 2 × `line_unread`, `#heart` contrast).
- [ ] **Step 3:** `npm run snap -- 0.85,0.95,1.05,1.12,1.18,1.3,1.5,1.6,1.8,2.2,2.3 -o renders/pop-out`. Open each PNG. Expected in order: no cat, only the caret; cat low and stretched; cat rising, stretched; cat above its spot; cat landed, squashed wide; cat mid-wobble; cat at rest; eyes mid-blink; open-mouth smile; calm mouth, camera nearly in; first letter `B` typed. The cat has the pink nose throughout.
- [ ] **Step 4:** Confirm frame 0.85 shows no cat at all (no faint outline).
- [ ] **Step 5:** Out-of-order: `npm run snap -- 20,1.3,9.0 -o renders/pop-out-ooo`; `cmp` the 1.3 s frame with `renders/pop-out`'s. Expected identical. Also snap `8.7,10.5` and confirm the customise squash still starts and ends at normal size (compare with the same times in a fresh in-order snap).
- [ ] **Step 6: Commit** `advert/src/stage.js advert/src/advert.css` with `feat: pop the cat out with a squash, wobble, blink and smile`.

---

### Task 3: Render and hand over

- [ ] **Step 1:** `npm test && npm run build`, then `npm run render` (background; retry once with `-- --workers 1` if it fails).
- [ ] **Step 2:** `ffprobe` shows 27.0 s, 1920×1080, 60/1, an audio stream.
- [ ] **Step 3:** `ffmpeg -y -i out/cat-type-advert.mp4 -ar 48000 -ac 1 -c:a pcm_s16le out/audio.wav`; `node scripts/check-sync.mjs out/audio.wav 0.5` prints 1.16–1.22 (the landing pop); `… 1.5` prints 2.28–2.34 (first key, unchanged); `… 23.0` prints 23.08–23.14 (unchanged).
- [ ] **Step 4:** Extract frames at 1.12, 1.18, 1.8, 10.5, 22.5, 26.5 s from the MP4 and open them; they match the snapshots, and the cats have noses.
- [ ] **Step 5:** Send `advert/out/cat-type-advert.mp4` to Peter.
