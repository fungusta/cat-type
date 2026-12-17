import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { NAMES, NAMES_BEATS, NAMES_DURATION, NAMES_LINE, namesFrame, namesSoundCues } from "../src/names.mjs";

const repoRoot = fileURLToPath(new URL("../../", import.meta.url));

test("the six cats appear in the order asked for", () => {
  assert.deepEqual(NAMES.map((entry) => entry.name), ["Donut", "Mushroom", "Peanut", "Allie", "Leo", "Maru"]);
});

test("each name wears its own coat, as the app's cat picker pairs them", () => {
  const picker = readFileSync(new URL("settings_window.py", `file:///${repoRoot.replace(/\\/g, "/")}`), "utf8");
  for (const { name, cat } of NAMES) {
    assert.match(picker, new RegExp(`"${name}": "${cat}"`), `${name} should be ${cat}`);
  }
});

test("the line reads 'Type with <name>.' and the name and the cat always change together", () => {
  assert.equal(NAMES_LINE, "Type with");
  for (let frame = 0; frame < NAMES_BEATS.end * 60; frame++) {
    const state = namesFrame(frame / 60);
    if (state.index === null) continue;
    assert.equal(state.name, NAMES[state.index].name, `frame ${frame}`);
    assert.equal(state.cat, NAMES[state.index].cat, `frame ${frame}`);
  }
});

test("nothing is typed: each name is shown whole from its first frame", () => {
  for (const [i, at] of NAMES_BEATS.swaps.entries()) {
    assert.equal(namesFrame(at - 1 / 120).index, i === 0 ? null : i - 1);
    assert.equal(namesFrame(at).name, NAMES[i].name);
  }
});

test("the swaps land on the music's beats, one a second, and every cat gets a turn", () => {
  const { swaps } = NAMES_BEATS;
  assert.equal(swaps.length, NAMES.length);
  // Beats fall 0.16 s after each half second (music.mjs ORIGIN); swaps go on every other beat.
  swaps.forEach((at, i) => {
    assert.ok(Math.abs(at - (1.16 + i)) < 1e-9, `swap ${i} at ${at}`);
  });
});

test("the end card follows the last cat after a full turn and the video ends after it settles", () => {
  const { swaps, end, hop } = NAMES_BEATS;
  assert.ok(Math.abs(end - (swaps.at(-1) + 1)) < 1e-9);
  assert.equal(namesFrame(end - 0.01).endCard, false);
  assert.equal(namesFrame(end).endCard, true);
  assert.equal(namesFrame(end).index, null, "the big cat leaves for the end card");
  assert.ok(hop > end && hop + 1.2 < NAMES_DURATION);
});

test("sounds: a pop as Donut lands, a climbing swap note per later cat, a pop for the end card", () => {
  const cues = namesSoundCues();
  const at = (sound) => cues.filter((cue) => cue.sound === sound).map((cue) => cue.t);
  assert.deepEqual(at("pop"), [NAMES_BEATS.swaps[0], NAMES_BEATS.end]);
  assert.deepEqual(at("swap"), NAMES_BEATS.swaps.slice(1));
  assert.ok(cues.every((cue) => cue.t >= 0 && cue.t <= NAMES_DURATION - 0.7 && cue.gain > 0 && cue.gain <= 1));
});
