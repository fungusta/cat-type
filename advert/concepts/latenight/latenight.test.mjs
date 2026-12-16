// Checks for the "Late-night shift" timeline. Run from advert/:
//   node --test concepts/latenight/latenight.test.mjs

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { assertAccessory } from "./build.mjs";
import {
  ACHIEVEMENT, CAPTIONS, CLOSE, CLOSING, DURATION, END, END_BEATS, FPS, LINES, MIDNIGHT, TURN, BAR,
  caretLineAt, catAt, clockAt, presses, soundCues, typedAt, warmthAt,
} from "./latenight.mjs";

const frames = Array.from({ length: DURATION * FPS }, (_, f) => f / FPS);
const mean = (values) => values.reduce((sum, v) => sum + v, 0) / values.length;
const gaps = (keys) => keys.slice(1).map((key, i) => key.t - keys[i].t);

test("the story beats come in order and land on the music's bars", () => {
  assert.ok(TURN > 4 && TURN < 5, "the turn comes around 4-5 s");
  assert.ok(Math.abs(MIDNIGHT - TURN - 3 * BAR) < 1e-9);
  assert.ok(TURN < MIDNIGHT && MIDNIGHT < CLOSE && CLOSE < END && END < DURATION);
  assert.ok(DURATION - END >= 2.5, "the end card stays up long enough to read");
  assert.ok(END_BEATS.url < DURATION - 1.5);
});

test("presses are in time order, inside the advert, and each typed character is pressed once", () => {
  const keys = presses();
  for (let i = 1; i < keys.length; i++) assert.ok(keys[i].t > keys[i - 1].t, `keys ${i - 1} and ${i} out of order`);
  assert.ok(keys[0].t > 0 && keys.at(-1).t < END);
  LINES.forEach((line, i) => {
    if (line.kind !== "typed") return;
    assert.equal(keys.filter((key) => key.line === i && key.char !== "\n").length, line.text.length);
  });
  assert.deepEqual(typedAt(END), LINES.map((line) => line.text.length));
});

test("paws follow the keyboard side: spaces and Enter use both paws", () => {
  for (const key of presses()) {
    if (key.char === " " || key.char === "\n") assert.equal(key.paw, "both");
    if ("qwertasdfgzxcvb".includes(key.char.toLowerCase()) && key.char !== " ") assert.equal(key.paw, "left", key.char);
    if ("yuiophjklnm,.".includes(key.char.toLowerCase())) assert.equal(key.paw, "right", key.char);
  }
});

test("before the turn the typing is slow; after it the typing picks up", () => {
  const keys = presses();
  const before = keys.filter((key) => !key.warm);
  const after = keys.filter((key) => key.warm && key.t < MIDNIGHT);
  assert.ok(before.length > 5 && after.length > 20);
  assert.ok(before.at(-1).t < TURN - 0.3, "a quiet beat before the turn");
  assert.ok(mean(gaps(before)) > 1.6 * mean(gaps(after)), "the warm typing is much faster");
  assert.equal(keys.find((key) => key.warm).t, TURN, "the cat arrives on a keystroke");
});

test("the cat is only there from the turn, and the scene only warms from the turn", () => {
  for (const t of frames) {
    const cat = catAt(t);
    assert.equal(cat.shown, t >= TURN);
    if (t < TURN) {
      assert.equal(warmthAt(t), 0);
      assert.equal(cat.excited, false);
    }
  }
  assert.equal(warmthAt(TURN + 2), 1);
});

test("the excited face comes with fast typing and never flickers", () => {
  let changes = [];
  let previous = false;
  for (const t of frames) {
    const excited = catAt(t).excited;
    if (excited !== previous) changes.push(t);
    previous = excited;
  }
  for (let i = 1; i < changes.length; i++) assert.ok(changes[i] - changes[i - 1] >= 0.3, `face changes twice within 0.3 s at ${changes[i].toFixed(2)} s`);
  // Fast typing (line 4) excites it.
  const fastKey = presses().find((key) => key.line === 4 && key.index === 12);
  assert.equal(catAt(fastKey.t + 0.01).excited, true);
});

test("the clock reads 11:48 PM in the night, passes midnight at the achievement", () => {
  assert.equal(clockAt(0), "11:48 PM");
  assert.equal(clockAt(TURN - 0.01), "11:48 PM");
  assert.equal(clockAt(MIDNIGHT - 0.02), "11:59 PM");
  assert.equal(clockAt(MIDNIGHT), "12:00 AM");
  let previous = clockAt(0);
  const order = (text) => { const [, h, m, p] = /(\d+):(\d+) (AM|PM)/.exec(text); return (p === "AM" ? 24 : 0) * 60 + (Number(h) % 12) * 60 + Number(m); };
  for (const t of frames) {
    assert.ok(order(clockAt(t)) >= order(previous), `the clock goes backwards at ${t}`);
    previous = clockAt(t);
  }
});

test("the achievement is a real, public accessory worn in its own slot, and the cat gets it at midnight", () => {
  const catalog = readFileSync(fileURLToPath(new URL("../../../cat_accessories.py", import.meta.url)), "utf8");
  assert.doesNotThrow(() => assertAccessory(catalog, ACHIEVEMENT.id, ACHIEVEMENT.slot));
  assert.throws(() => assertAccessory(catalog, "moon-pendant", "neck"), /secret/);
  assert.equal(catAt(MIDNIGHT - 0.01).headphones, false);
  assert.equal(catAt(MIDNIGHT).headphones, true);
  const keys = presses();
  assert.ok(!keys.some((key) => key.t > MIDNIGHT - 0.05 && key.t < MIDNIGHT + 0.9), "typing pauses for the moment");
});

test("captions are short, never overlap, and the closing line follows them", () => {
  const timed = [...CAPTIONS, CLOSING];
  for (const caption of timed) {
    assert.ok(caption.to - caption.from >= 2.4, `"${caption.text}" is up long enough to read`);
    assert.ok(caption.text.split(" ").length <= 10, `"${caption.text}" is short`);
  }
  for (let i = 1; i < timed.length; i++) assert.ok(timed[i].from >= timed[i - 1].to, "captions overlap");
  assert.ok(CAPTIONS[0].from < 0.5, "the situation is set in the first half second");
  assert.ok(CLOSING.to <= END);
});

test("sound cues match the picture: one click per key, the pop on the turn, the chime at midnight", () => {
  const cues = soundCues();
  const clicks = cues.filter((cue) => /key|space/.test(cue.sound));
  assert.equal(clicks.length, presses().length);
  assert.ok(clicks.every((cue, i) => cue.t === presses()[i].t));
  assert.ok(cues.some((cue) => cue.sound === "pop" && cue.t === TURN));
  assert.ok(cues.some((cue) => cue.sound === "chime" && cue.t === MIDNIGHT));
  assert.ok(cues.filter((cue) => cue.sound.startsWith("night-")).every((cue) => cue.t < TURN));
  assert.ok(caretLineAt(0) === 2 && caretLineAt(END) === LINES.length - 1);
});
