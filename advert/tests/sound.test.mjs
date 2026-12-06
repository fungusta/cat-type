import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { parseWav } from "../src/mix.mjs";
import { effectSounds, room } from "../src/effects.mjs";
import { music } from "../src/music.mjs";
import { cutDuration, soundCues } from "../src/timeline.mjs";

const KEYS = ["key-1", "key-2", "key-3", "key-4", "key-5", "key-6", "space"];
const keyStand = Object.fromEntries(KEYS.map((name) => [name, new Float32Array(10).fill(0.5)]));
const peak = (samples) => samples.reduce((max, value) => Math.max(max, Math.abs(value)), 0);

test("the recorded key clicks are 48000 Hz mono and short", async () => {
  for (const name of KEYS) {
    const samples = parseWav(await readFile(new URL(`../sfx/${name}.wav`, import.meta.url)), name);
    assert.ok(samples.length > 0 && samples.length <= 0.25 * 48000, name);
  }
});

test("each recorded click starts on its click and is evenly loud", async () => {
  for (const name of KEYS) {
    const samples = parseWav(await readFile(new URL(`../sfx/${name}.wav`, import.meta.url)), name);
    const loudest = peak(samples);
    const onset = samples.findIndex((value) => Math.abs(value) >= loudest * 0.1);
    assert.ok(onset >= 0 && onset <= 144, `${name} starts at sample ${onset}`);
    assert.ok(loudest >= 0.6 && loudest <= 0.9, `${name} peak ${loudest}`);
  }
});

test("every cue gets a sound, and keys keep theirs", () => {
  const cues = soundCues();
  const { cues: placed, sounds } = effectSounds(cues, keyStand);
  assert.equal(placed.length, cues.length);
  for (const cue of placed) {
    assert.ok(sounds[cue.sound]?.length > 0, cue.sound);
    assert.ok(cue.gain > 0 && cue.gain <= 1, `${cue.sound} gain ${cue.gain}`);
    assert.ok(peak(sounds[cue.sound]) <= 3, `${cue.sound} is far too loud`);
  }
  assert.ok(placed.filter((cue) => KEYS.includes(cue.sound)).length > 0);
});

test("the outfit swaps climb: each one a different, higher note", () => {
  const { cues, sounds } = effectSounds(soundCues(), keyStand);
  const swaps = cues.filter((cue) => cue.sound.startsWith("swap-"));
  assert.equal(swaps.length, 16);
  assert.equal(new Set(swaps.map((cue) => cue.sound)).size, 16);
  // A higher note crosses zero more often (40-80 ms in, once the attack has passed).
  const crossings = (samples) => samples.slice(1920, 3840).reduce((n, value, i, all) => n + (i > 0 && Math.sign(value) !== Math.sign(all[i - 1]) ? 1 : 0), 0);
  const counts = swaps.map((cue) => crossings(sounds[cue.sound]));
  assert.ok(counts.every((n, i) => i === 0 || n > counts[i - 1]), counts.join(","));
});

test("card swells start early so they peak on the card", () => {
  const { cues } = effectSounds(soundCues(), keyStand);
  const swells = cues.filter((cue) => cue.sound.startsWith("whoosh-")).map((cue) => cue.t);
  assert.deepEqual(swells.map((t) => Math.round((t + 0.45) * 1000) / 1000), [7, 13, 18]);
});

test("unknown cues are refused", () => {
  assert.throws(() => effectSounds([{ t: 0, sound: "boing", gain: 1 }], keyStand), /boing/);
});

test("the room keeps length and adds a tail", () => {
  const click = new Float32Array(48000);
  click[0] = 1;
  const wet = room(click);
  assert.equal(wet.length, click.length);
  assert.ok(Math.abs(wet[24000]) + Math.abs(wet[12000]) > 0);
});

test("the music fills each cut, stays under the effects and is repeatable", () => {
  for (const cut of ["full", "short"]) {
    const samples = music(cut);
    assert.equal(samples.length, cutDuration(cut) * 48000, cut);
    assert.ok(peak(samples) > 0.2 && peak(samples) <= 0.4, `${cut} music peak ${peak(samples)}`);
    // No silent half second between the first second and the fade-out.
    for (let t = 1; t < cutDuration(cut) - 1.5; t += 0.25) {
      const window = samples.slice(t * 48000, (t + 0.5) * 48000);
      assert.ok(peak(window) > 0.01, `${cut} music is silent at ${t} s`);
    }
  }
  assert.deepEqual(music("short"), music("short"));
  assert.throws(() => music("long"), /unknown cut "long"/);
});

test("both cuts share the music up to the short cut's end card", () => {
  const full = music("full");
  const short = music("short");
  const upTo = 16 * 48000;
  let difference = 0;
  for (let i = 48000; i < upTo; i++) difference = Math.max(difference, Math.abs(full[i] - short[i]));
  assert.ok(difference < 1e-6, `differs by ${difference}`);
});
