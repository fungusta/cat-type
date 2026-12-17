// The vertical advert's music: an upbeat lofi loop made in code (electric piano, round bass, a
// backbeat kit, record crackle), original and deterministic (seeded noise only, never Math.random).
// Adapted from src/music.mjs: same instruments, new tune, a faster-feeling backbeat and its own form.
//
// 120 BPM in C major, so the sound effects (src/effects.mjs) sit in key. Beats fall every 0.5 s from
// 0, so every scene change in vertical.mjs lands on a beat or half beat. A chord stab and kick hit on
// the very first frame with the hook; the band dips while the cat types so the key clicks read, then
// resolves on a C chord as the end card lands and rings out on the hop.

import { env, hz, noise, TAU } from "../../src/synth.mjs";
import { DURATION, END_BEATS, SAMPLE_RATE } from "./vertical.mjs";

const BEAT = 0.5;
const EIGHTH = BEAT / 2;
const SWING = 0.03;

const CHORDS = {
  C: ["C3", "C4", "E4", "G4"],
  Am: ["A2", "A3", "C4", "E4"],
  F: ["F2", "A3", "C4", "F4"],
  G: ["G2", "B3", "D4", "G4"],
  Em: ["E2", "B3", "E4", "G4"],
  Dm: ["D3", "A3", "D4", "F4"],
};

// [time, chord], each lasting until the next; the band stops at BAND_END, where the ending takes over.
const PROGRESSION = [[0, "C"], [1, "Am"], [2, "F"], [3, "G"], [4, "C"], [5, "Am"], [6, "F"], [7, "G"], [8, "C"], [9, "Em"], [9.5, "F"], [10.5, "G"], [11, "Am"], [12, "G"]];
const BAND_END = END_BEATS.cat;

// The tune in eighths from each bar's start (s): a note, "-" to hold, "." for a rest. A two-note
// hook call on the first frames, rests while the cat types, then the tune proper under the cats.
const MELODY = {
  0: "G5 - E5 C6 - . . .",
  2: ". . . . . . . .",
  4: ". . . . . . G5 A5",
  5: "C6 - A5 - E6 - D6 C6",
  7: "B5 - G5 - D6 - . .",
  8: "E6 - C6 G5 E5 - G5 -",
  10: "C6 - A5 - B5 - D6 -",
  12: "B5 - G5 - . . . .",
};

const MUSIC_GAIN = 0.3;
// The band dips under the typing (1-5 s) so each click is heard.
const LEVEL = [[0, 1], [0.95, 1], [1.1, 0.62], [4.9, 0.62], [5.05, 1], [DURATION - 1.2, 1], [DURATION - 0.05, 0]];

const up = (name, octaves) => name.replace(/-?\d$/, (octave) => String(Number(octave) + octaves));

function place(out, at, seconds, gain, voice) {
  const start = Math.round(at * SAMPLE_RATE);
  const length = Math.round(seconds * SAMPLE_RATE);
  for (let i = Math.max(0, -start); i < length && start + i < out.length; i++) out[start + i] += gain * voice(i / SAMPLE_RATE);
}

function placeSamples(out, at, samples, gain) {
  const start = Math.round(at * SAMPLE_RATE);
  for (let i = Math.max(0, -start); i < samples.length && start + i < out.length; i++) out[start + i] += gain * samples[i];
}

/** Piecewise-linear level from [time, value] points. */
export function levelAt(points, t) {
  if (t <= points[0][0]) return points[0][1];
  for (let i = 1; i < points.length; i++) {
    const [t1, v1] = points[i];
    const [t0, v0] = points[i - 1];
    if (t <= t1) return v0 + ((v1 - v0) * (t - t0)) / (t1 - t0);
  }
  return points.at(-1)[1];
}

/** Melody notes as { at, note, length }, swung on the off eighths. */
export function melodyNotes(melody = MELODY) {
  const notes = [];
  for (const [barStart, line] of Object.entries(melody)) {
    const tokens = line.split(/\s+/);
    tokens.forEach((token, i) => {
      if (token === "-" || token === ".") return;
      let length = 1;
      while (tokens[i + length] === "-") length++;
      notes.push({ at: Number(barStart) + i * EIGHTH + (i % 2 ? SWING : 0), note: token, length: length * EIGHTH });
    });
  }
  return notes;
}

/** Chord spans { from, to, chord }. */
export function chordSpans() {
  return PROGRESSION.map(([at, chord], i) => ({ from: at, to: PROGRESSION[i + 1]?.[0] ?? BAND_END, chord }));
}

// ---------------------------------------------------------------- instruments

const epiano = (freq, decay = 1.0) => (t) =>
  (Math.sin(TAU * freq * t) * env(t, 0.004, decay) +
    0.25 * Math.sin(TAU * 2 * freq * t) * env(t, 0.002, 0.22) +
    0.07 * Math.sin(TAU * 7 * freq * t) * env(t, 0.001, 0.03)) *
  (1 + 0.1 * Math.sin(TAU * 5 * t));

const roundBass = (freq, length) => (t) =>
  (Math.sin(TAU * freq * t) + 0.4 * Math.sin(TAU * 2 * freq * t)) * env(t, 0.006, 0.5) * (t < length ? 1 : Math.exp(-(t - length) / 0.03));

function kick() {
  const SECONDS = 0.25, FROM = 160, TO = 50, GLIDE = 0.08;
  const ratio = Math.log(TO / FROM) / GLIDE;
  return Float32Array.from({ length: SECONDS * SAMPLE_RATE }, (_, i) => {
    const t = i / SAMPLE_RATE;
    const phase = t < GLIDE ? (TAU * FROM * (Math.exp(ratio * t) - 1)) / ratio : (TAU * FROM * (TO / FROM - 1)) / ratio + TAU * TO * (t - GLIDE);
    return Math.sin(phase) * env(t, 0.002, 0.11);
  });
}

function noiseHit(seed, seconds, decay, { highpass, body = 0 }) {
  const next = noise(seed);
  let last = 0;
  return Float32Array.from({ length: Math.round(seconds * SAMPLE_RATE) }, (_, i) => {
    const t = i / SAMPLE_RATE;
    const raw = next();
    const high = raw - highpass * last;
    last = raw;
    return (high * env(t, 0.001, decay) + body * Math.sin(TAU * 200 * t) * env(t, 0.001, 0.05)) * 0.6;
  });
}
const snare = (seed) => noiseHit(seed, 0.22, 0.07, { highpass: 0.8, body: 0.7 });
const hat = (seed) => noiseHit(seed, 0.07, 0.018, { highpass: 0.97 });

function crackle(seconds, seed) {
  const next = noise(seed);
  const pops = noise(seed + 1);
  let hiss = 0;
  return Float32Array.from({ length: Math.round(seconds * SAMPLE_RATE) }, () => {
    hiss += 0.08 * (next() - hiss);
    return hiss * 0.5 + (pops() > 0.9993 ? next() * 4 : 0);
  });
}

// ---------------------------------------------------------------- parts

/** Chord on each beat, plus a softer pushed stab on the "and" of every second beat. */
function chords(out) {
  for (const { from, to, chord } of chordSpans()) {
    for (let at = from; at < to - 1e-9; at += EIGHTH) {
      const index = Math.round(at / EIGHTH);
      const onBeat = index % 2 === 0;
      if (!onBeat && index % 4 !== 3) continue;
      CHORDS[chord].slice(1).forEach((note, i) => place(out, at + (onBeat ? 0 : SWING) + i * 0.01, 0.9, onBeat ? 0.12 : 0.08, epiano(hz(note), 0.45)));
    }
  }
}

/** Bass on every beat, octave hop on the off-beat before each chord change. */
function bass(out) {
  for (const { from, to, chord } of chordSpans()) {
    const root = CHORDS[chord][0];
    for (let at = from; at < to - 1e-9; at += BEAT) {
      place(out, at, BEAT, 0.3, roundBass(hz(root), BEAT * 0.75));
      if (at + BEAT >= to - 1e-9 && at + EIGHTH < to - 1e-9) place(out, at + EIGHTH + SWING, EIGHTH + 0.05, 0.2, roundBass(hz(up(root, 1)), EIGHTH * 0.8));
    }
  }
}

function tune(out) {
  for (const { at, note, length } of melodyNotes()) place(out, at, length + 0.6, 0.24, epiano(hz(up(note, -1)), 0.6));
}

/** Kick on beats 1 and 3, snare on 2 and 4, hats on every eighth (swung), from 0 to BAND_END. */
function drums(out) {
  const thump = kick();
  let seed = 300;
  for (let index = 0; index * EIGHTH < BAND_END - 1e-9; index++) {
    const at = index * EIGHTH + (index % 2 ? SWING : 0);
    const beat = (index / 2) % 4;
    if (beat === 0 || beat === 2) placeSamples(out, at, thump, 0.6);
    if (beat === 1 || beat === 3) placeSamples(out, at, snare(seed++), 0.22);
    placeSamples(out, at, hat(seed++), index % 2 ? 0.07 : 0.11);
  }
}

/** The resolving C chord as the end card lands, a two-note tag, and a last ringing chord on the hop. */
function ending(out) {
  const { cat, hop } = END_BEATS;
  const voice = (note, decay = 1.6) => epiano(hz(up(note, -1)), decay);
  const chord = (at, ring, gain) => ["C4", "E4", "G4", "C5"].forEach((note, i) => place(out, at + i * 0.015, ring, gain, voice(note)));
  chord(cat, 1.4, 0.17);
  place(out, cat, 1.2, 0.3, roundBass(hz("C3"), 0.9));
  placeSamples(out, cat, kick(), 0.6);
  for (const [before, note] of [[-0.5, "G5"], [-0.25, "B5"]]) place(out, hop + before, 0.5, 0.2, voice(note));
  chord(hop, 1.0, 0.17);
  place(out, hop, 1.0, 0.3, roundBass(hz("C3"), 0.9));
}

/** The music as samples at SAMPLE_RATE over DURATION. */
export function music() {
  const out = new Float32Array(Math.round(DURATION * SAMPLE_RATE));
  chords(out);
  bass(out);
  tune(out);
  drums(out);
  ending(out);
  placeSamples(out, 0, crackle(DURATION, 21), 0.04);
  for (let i = 0; i < out.length; i++) out[i] *= MUSIC_GAIN * levelAt(LEVEL, i / SAMPLE_RATE);
  return out;
}
