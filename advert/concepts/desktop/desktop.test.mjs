// Checks for the desktop concept's pure timeline (desktop.mjs) and music (music.mjs).
// Run from advert/: node --test concepts/desktop/desktop.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  CAMERA, CAPTIONS, DURATION, END, FULL_TEXT, HAT_REVEAL, HIDE_AFTER, LOOKS, RUNS, TOAST, UNLOCK,
  cameraAt, caretGlide, catPresence, excitedAt, lookAt, pawForKey, pawsAt, presses, soundCues, typedAt,
} from "./desktop.mjs";
import { assertAccessories } from "./build.mjs";
import { music } from "./music.mjs";

const keys = presses();

test("the first key, and the cat, arrive within the first second", () => {
  assert.ok(keys[0].t < 1);
  assert.equal(catPresence(keys[0].t - 0.01).opacity, 0);
  assert.ok(catPresence(keys[0].t + 0.1).opacity > 0.9);
});

test("every character of the text is typed once, in time order, before the end card", () => {
  assert.equal(keys.length, FULL_TEXT.length);
  assert.equal(keys.map((key) => key.char).join(""), FULL_TEXT);
  for (let i = 1; i < keys.length; i++) assert.ok(keys[i].t > keys[i - 1].t, `key ${i} is not after key ${i - 1}`);
  assert.ok(keys.at(-1).t + HIDE_AFTER < END.at, "the cat should have faded before the end card");
  assert.equal(typedAt(DURATION), FULL_TEXT.length);
});

test("paws follow the keyboard side; space and Enter tap both", () => {
  assert.equal(pawForKey("q"), "left");
  assert.equal(pawForKey("p"), "right");
  assert.equal(pawForKey(" "), "both");
  assert.equal(pawForKey("\n"), "both");
  for (const key of keys) assert.ok(["left", "right", "both"].includes(key.paw), `"${key.char}" got ${key.paw}`);
  const w = keys.find((key) => key.char === "W");
  assert.equal(w.paw, "left");
  assert.equal(pawsAt(w.t + 0.02).left, 1);
  assert.equal(pawsAt(w.t + 0.02).right, 0);
  const lastBeforePause = keys.filter((key) => key.run === 1).at(-1);
  assert.deepEqual(pawsAt(lastBeforePause.t + 0.3), { left: 0, right: 0, beansLeft: true, beansRight: true });
});

test("the cat fades away in the pause and pops back when typing starts again", () => {
  const pauseStart = keys.filter((key) => key.run === 1).at(-1).t;
  const back = RUNS[2].at;
  assert.ok(back - pauseStart > HIDE_AFTER + 1, "the pause should leave the cat gone for over a second");
  assert.equal(catPresence(pauseStart + 0.3).opacity, 1);
  const fading = catPresence(pauseStart + HIDE_AFTER - 0.15).opacity;
  assert.ok(fading > 0 && fading < 1);
  assert.equal(catPresence(pauseStart + HIDE_AFTER + 0.05).opacity, 0);
  assert.equal(catPresence(back + 0.5).opacity, 1);
  assert.equal(catPresence(back + 0.02).appeared, back);
});

test("the excited face shows during the fast burst and never during normal typing", () => {
  const burst = keys.filter((key) => key.run === 3);
  const mid = burst[Math.floor(burst.length / 2)].t + 0.01;
  assert.ok(excitedAt(mid));
  for (const key of keys.filter((key) => key.run !== 3)) {
    assert.equal(excitedAt(key.t + 0.01), false, `excited at "${key.char}" (${key.t.toFixed(2)} s)`);
  }
  assert.equal(excitedAt(burst.at(-1).t + 0.5), false);
});

test("the cat glides along the caret while showing, and starts at its new caret when it pops back", () => {
  const second = keys[1];
  assert.deepEqual(caretGlide(second.t), { from: 1, to: 2, k: 0 });
  assert.equal(caretGlide(keys[2].t - 0.001).k, 1);
  const back = keys.find((key) => key.t === RUNS[2].at);
  const glide = caretGlide(back.t + 0.01);
  assert.equal(glide.from, glide.to);
});

test("the hat goes on while the cat is away, after the toast, and it reappears wearing it", () => {
  assert.ok(TOAST.in < HAT_REVEAL);
  assert.equal(catPresence(HAT_REVEAL - 0.05).opacity, 0);
  assert.equal(lookAt(HAT_REVEAL), "party");
  assert.equal(lookAt(TOAST.in), "plain");
  assert.equal(LOOKS.party.outfit.hat, UNLOCK.id);
});

test("captions are in order, never overlap, and leave room before the end card", () => {
  assert.ok(CAPTIONS[0].from < 1);
  for (let i = 0; i < CAPTIONS.length; i++) {
    assert.ok(CAPTIONS[i].to - CAPTIONS[i].from >= 1.2, `"${CAPTIONS[i].text}" is too short to read`);
    if (i) assert.ok(CAPTIONS[i].from >= CAPTIONS[i - 1].to, `"${CAPTIONS[i].text}" overlaps the one before`);
  }
  assert.ok(CAPTIONS.at(-1).to <= END.at);
});

test("the camera keys are in time order and the camera holds after the last", () => {
  for (let i = 1; i < CAMERA.length; i++) assert.ok(CAMERA[i].t > CAMERA[i - 1].t);
  assert.deepEqual(cameraAt(DURATION), { x: CAMERA.at(-1).x, y: CAMERA.at(-1).y, s: CAMERA.at(-1).s });
  const mid = cameraAt((CAMERA[0].t + CAMERA[1].t) / 2);
  assert.ok(mid.s > CAMERA[0].s && mid.s < CAMERA[1].s);
});

test("sound cues: one click per key, a pop for each appearance, all inside the video", () => {
  const cues = soundCues();
  const clicks = cues.filter((cue) => cue.sound.startsWith("key-") || cue.sound === "space");
  assert.equal(clicks.length, keys.length);
  assert.equal(cues.filter((cue) => cue.sound === "pop").length, 4);
  assert.equal(cues.filter((cue) => cue.sound === "chime").length, 1);
  for (const cue of cues) assert.ok(cue.t >= 0 && cue.t < DURATION);
});

test("the accessories shown are public and in their own slots", () => {
  const catalog = readFileSync(new URL("../../../cat_accessories.py", import.meta.url), "utf8");
  assert.doesNotThrow(() => assertAccessories(catalog, LOOKS, [UNLOCK.id]));
  assert.throws(() => assertAccessories(catalog, { x: { cat: "gray", outfit: { hat: "angel-wings" } } }, []), /secret|not hat/);
});

test("the music fills the video, stays quiet under the effects and is identical each time", () => {
  const a = music();
  assert.equal(a.length, DURATION * 48000);
  const peak = a.reduce((max, value) => Math.max(max, Math.abs(value)), 0);
  assert.ok(peak > 0.05 && peak < 0.5, `music peak ${peak}`);
  const b = music();
  assert.equal(a[123456], b[123456]);
});
