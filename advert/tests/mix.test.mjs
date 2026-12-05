import test from "node:test";
import assert from "node:assert/strict";
import { mixCues, parseWav, encodeWav, soften, peakTo } from "../src/mix.mjs";

const sound = Float32Array.from([0.5, 0.25, 0.125]);

test("places a sound at round(t * sampleRate)", () => {
  const out = mixCues([{ t: 10 / 48000, sound: "a", gain: 1 }], { a: sound }, { sampleRate: 48000, duration: 1 });
  assert.equal(out.length, 48000);
  assert.deepEqual([...out.slice(9, 14)], [0, 0.5, 0.25, 0.125, 0]);
});

test("applies gain and sums overlaps", () => {
  const out = mixCues([{ t: 0, sound: "a", gain: 0.5 }, { t: 1 / 48000, sound: "a", gain: 0.5 }], { a: sound }, { sampleRate: 48000, duration: 1 });
  assert.deepEqual([...out.slice(0, 3)], [0.25, 0.375, 0.1875]);
});

test("keeps the peak at or under 0.89", () => {
  const loud = Float32Array.from([1]);
  const out = mixCues([{ t: 0, sound: "a", gain: 1 }, { t: 0, sound: "a", gain: 1 }], { a: loud }, { sampleRate: 48000, duration: 1 });
  assert.ok(Math.abs(out[0] - 0.89) < 1e-6);
});

test("drops samples that would run past the end", () => {
  const out = mixCues([{ t: 1 - 1 / 48000, sound: "a", gain: 1 }], { a: sound }, { sampleRate: 48000, duration: 1 });
  assert.equal(out.length, 48000);
  assert.equal(out[47999], 0.5);
});

test("names an unknown sound", () => {
  assert.throws(() => mixCues([{ t: 0, sound: "nope", gain: 1 }], {}, { sampleRate: 48000, duration: 1 }), /nope/);
});

test("a missing or NaN t or gain stops the mix, naming the sound", () => {
  const options = { sampleRate: 48000, duration: 1 };
  for (const cue of [{ t: Number.NaN, gain: 1 }, { t: 0, gain: Number.NaN }, { t: 0 }, { gain: 1 }, { t: 0, gain: Infinity }]) {
    assert.throws(() => mixCues([{ sound: "a", ...cue }], { a: sound }, options), /sound "a"/, JSON.stringify(cue));
  }
});

test("a WAV survives encode then parse", () => {
  const back = parseWav(encodeWav(sound, 48000), "round-trip");
  assert.ok([...back].every((value, i) => Math.abs(value - sound[i]) < 1 / 32000));
});

test("rejects a file that is not 48000 Hz mono", () => {
  assert.throws(() => parseWav(encodeWav(sound, 44100), "old.wav"), /old\.wav.*expected 48000 Hz mono/);
});

test("skips chunks it does not need", () => {
  const plain = encodeWav(sound, 48000);
  const junk = Buffer.from("LIST\x04\x00\x00\x00abcd", "latin1");
  const withJunk = Buffer.concat([plain.subarray(0, 36), junk, plain.subarray(36)]);
  withJunk.writeUInt32LE(withJunk.length - 8, 4);
  assert.equal(parseWav(withJunk, "junk").length, 3);
});

const RATE = 48000;
const SOFT = { sampleRate: RATE, cutoffHz: 2500, attackMs: 4 };
// A harsh click: full-scale alternating samples that decay over 600 samples.
const harsh = () => Float32Array.from({ length: 600 }, (_, i) => (i % 2 ? -0.8 : 0.8) * (1 - i / 600));
const edge = (samples) => samples.slice(1).reduce((sum, v, i) => sum + (v - samples[i]) ** 2, 0);

test("soften keeps length and start", () => {
  const input = new Float32Array(1000);
  input.set(harsh(), 200);
  const out = soften(input, SOFT);
  assert.equal(out.length, input.length);
  assert.ok(out.slice(0, 200).every((v) => v === 0));
  const onset = out.findIndex((v) => Math.abs(v) > 0.01);
  assert.ok(onset >= 200 && onset <= 200 + (SOFT.attackMs / 1000) * RATE, `onset ${onset}`);
});

test("soften takes the edge off", () => {
  const input = harsh();
  assert.ok(edge(soften(input, SOFT)) <= edge(input) / 4);
});

test("soften fades in a click that starts at once", () => {
  const out = soften(harsh(), SOFT);
  assert.equal(out[0], 0);
  const attack = (SOFT.attackMs / 1000) * RATE;
  assert.ok(Math.abs(out[Math.floor(attack / 4)]) < Math.abs(out[Math.floor(attack)]) + 1e-9);
});

test("soften is repeatable and never louder", () => {
  const input = harsh();
  const out = soften(input, SOFT);
  assert.deepEqual(soften(input, SOFT), out);
  const peak = (a) => a.reduce((m, v) => Math.max(m, Math.abs(v)), 0);
  assert.ok(peak(out) <= peak(input));
});

test("peakTo brings a sound to one peak, keeping its shape", () => {
  const input = Float32Array.from([0, 0.1, -0.4, 0.2]);
  const out = peakTo(input, 0.8);
  assert.ok(Math.abs(Math.max(...out.map(Math.abs)) - 0.8) < 1e-6);
  assert.ok(Math.abs(out[1] / out[2] - input[1] / input[2]) < 1e-6);
  assert.deepEqual([...peakTo(new Float32Array(3), 0.8)], [0, 0, 0]);
});
