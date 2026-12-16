// Checks for the vertical advert's pure timeline (vertical.mjs) and music (music.mjs).
// Run from advert/: node --test concepts/vertical/vertical.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  BEAT, CAPTIONS, CATS, DURATION, EXCITED, LOOK_CHANGES, LOOKS, SAFE, SCENES, TYPED_TEXT, TYPING, UNLOCKS, WIDTH, HEIGHT,
  changeTimes, counterAt, followX, frameState, pawFor, presses, sceneAt, soundCues,
} from "./vertical.mjs";
import { chordSpans, melodyNotes, music } from "./music.mjs";
import { assertPublishable, parseCatalog } from "./build.mjs";

const onGrid = (t, grid) => Math.abs(t / grid - Math.round(t / grid)) < 1e-9;

test("scenes run back to back from 0 to the end, each starting on a half beat", () => {
  assert.equal(SCENES[0].start, 0);
  assert.equal(SCENES.at(-1).end, DURATION);
  SCENES.forEach((scene, i) => {
    if (i > 0) assert.equal(scene.start, SCENES[i - 1].end, scene.id);
    assert.ok(onGrid(scene.start, BEAT / 2), `${scene.id} starts off the grid`);
  });
  assert.ok(DURATION >= 12 && DURATION <= 15.5);
});

test("the hook is on screen from the very first frame and the cat lands within 2 s", () => {
  assert.equal(sceneAt(0), "hook");
  const lands = presses()[0].t;
  assert.ok(frameState(0.6).catVisible);
  assert.ok(lands < 2);
});

test("something on screen changes at least every 1.5 s until the end card", () => {
  const times = changeTimes().filter((t) => t <= SCENES.at(-1).start);
  for (let i = 1; i < times.length; i++) assert.ok(times[i] - times[i - 1] <= 1.5, `gap ${times[i - 1]}-${times[i]}`);
});

test("every scene but the hook and end card has a caption", () => {
  for (const scene of SCENES) {
    if (scene.id === "hook" || scene.id === "end") assert.equal(CAPTIONS[scene.id], undefined);
    else assert.ok(CAPTIONS[scene.id], scene.id);
  }
});

test("paws follow the keyboard side and space taps both", () => {
  assert.equal(pawFor("s"), "left");
  assert.equal(pawFor("p"), "right");
  assert.equal(pawFor(" "), "both");
  // The left-keys caption types only left keys, the right-keys caption only right keys.
  const sideOf = (run) => new Set([...run.text].map(pawFor));
  assert.deepEqual([...sideOf(TYPING[0])], ["left"]);
  assert.deepEqual([...sideOf(TYPING[1])], ["both"]);
  assert.deepEqual([...sideOf(TYPING[2])], ["right"]);
  for (const [i, scene] of [[0, "left"], [1, "space"], [2, "right"]]) {
    const run = TYPING[i];
    const last = run.start + run.step * (run.text.length - 1);
    assert.equal(sceneAt(run.start), scene);
    assert.equal(sceneAt(last), scene);
  }
});

test("a pressed paw is down only on its own side", () => {
  const s = presses().find((press) => press.char === "s");
  const p = presses().find((press) => press.char === "p");
  const space = presses().find((press) => press.char === " ");
  const at = (press) => frameState(press.t + 0.01);
  assert.ok(at(s).pawLeft === 1 && at(s).pawRight === 0);
  assert.ok(at(p).pawRight === 1 && at(p).pawLeft === 0);
  assert.ok(at(space).pawLeft === 1 && at(space).pawRight === 1);
});

test("all the typed text is typed, in order, and shown by the end of the fast run", () => {
  const keys = presses().filter((press) => press.char !== null);
  assert.equal(keys.map((press) => press.char).join(""), TYPED_TEXT);
  assert.equal(frameState(4.95).typedChars, TYPED_TEXT.length);
  assert.equal(sceneAt(keys.at(-1).t), "fast");
});

test("the face is excited only while typing fast, after unlocks and on the end card", () => {
  assert.equal(frameState(1.5).excited, false);
  assert.equal(frameState(4.5).excited, true);
  assert.equal(frameState(6).excited, false);
  for (const [from] of EXCITED) assert.ok(["fast", "unlock", "end"].includes(sceneAt(from)));
});

test("the six cats each get a turn, named as in the app", () => {
  assert.deepEqual(CATS.map((c) => `${c.name}:${LOOKS[c.look].cat}`).sort(), ["Allie:black-white", "Donut:ginger", "Leo:brown-tabby", "Maru:white", "Mushroom:gray", "Peanut:charcoal"]);
  for (const cat of CATS) assert.equal(frameState(cat.t + 0.1).catName, cat.name);
});

test("looks change in time order and only to known looks", () => {
  LOOK_CHANGES.forEach((change, i) => {
    assert.ok(LOOKS[change.look], change.look);
    if (i > 0) assert.ok(change.t > LOOK_CHANGES[i - 1].t);
  });
});

test("the keystroke counter climbs through each unlock's target at its time and never goes down", () => {
  for (const unlock of UNLOCKS) assert.equal(counterAt(unlock.t), unlock.target);
  let last = -1;
  for (let t = 7.9; t <= 10; t += 1 / 60) {
    assert.ok(counterAt(t) >= last);
    last = counterAt(t);
  }
});

test("followX glides to each target and is continuous", () => {
  const steps = [{ t: 1, x: 300 }, { t: 1.05, x: 340 }, { t: 2, x: 500 }];
  assert.equal(followX(0.5, 250, steps), 250);
  assert.equal(followX(1.9, 250, steps), 340);
  assert.equal(followX(3, 250, steps), 500);
  for (let t = 0; t < 3; t += 1 / 600) assert.ok(Math.abs(followX(t + 1 / 600, 250, steps) - followX(t, 250, steps)) < 20);
});

test("sound cues sit inside the video, one click per typed or busy key", () => {
  const cues = soundCues();
  for (const cue of cues) assert.ok(cue.t >= 0 && cue.t < DURATION, `${cue.sound} at ${cue.t}`);
  const clicks = cues.filter((cue) => /^key-|^space$/.test(cue.sound)).length;
  assert.equal(clicks, presses().filter((press) => press.scene !== "stomp").length);
  assert.equal(cues.filter((cue) => cue.sound === "space").length, [...TYPED_TEXT].filter((c) => c === " ").length);
});

test("the safe zone is the phone feed's: clear of the top 160, bottom 420 and right 140 px", () => {
  assert.deepEqual(SAFE, { left: 60, right: WIDTH - 140, top: 160, bottom: HEIGHT - 420 });
});

test("the music's notes and chords sit inside the video and the mix is finite and quiet enough", () => {
  for (const note of melodyNotes()) assert.ok(note.at >= 0 && note.at < DURATION);
  for (const span of chordSpans()) assert.ok(span.to > span.from);
  const samples = music();
  const peak = samples.reduce((max, v) => Math.max(max, Math.abs(v)), 0);
  assert.ok(Number.isFinite(peak) && peak > 0.05 && peak < 0.89, `music peak ${peak}`);
  // Deterministic: the same samples every time.
  assert.equal(music()[123456], samples[123456]);
});

test("every accessory shown is in the catalog, not secret, and worn in its own slot", () => {
  const catalog = parseCatalog(readFileSync(new URL("../../../cat_accessories.py", import.meta.url), "utf8"));
  assert.doesNotThrow(() => assertPublishable(catalog));
  assert.throws(() => assertPublishable(new Map([...catalog].map(([id, entry]) => [id, { ...entry, hidden: id === "crown" }]))), /secret/);
});
