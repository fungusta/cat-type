// Music for the desktop concept: a short lofi tune made in code (electric piano, soft bass, brushed
// half-time drums, a little vinyl crackle). Instruments adapted from src/music.mjs; the tune, chords
// and arrangement are this concept's own. Deterministic: noise comes from seeded generators.
//
// 96 BPM in C major, so the sound effects from src/effects.mjs (tuned to C) sit in it. Bars are
// 2.5 s long from 0, so the cat's return (7.5 s), the hat reveal (12.5 s area) and the end card
// (15 s) fall on downbeats. The drums drop out while the cat is away (5-7.5 s) and come back with it.

import { env, hz, noise, TAU } from "../../src/synth.mjs";
import { DURATION, END, SAMPLE_RATE } from "./desktop.mjs";

const BEAT = 0.625;
const BAR = 4 * BEAT;
const EIGHTH = BEAT / 2;
const SWING = 0.05;

// Chords as [bass, tones...]: soft seventh voicings.
const CHORDS = {
  Fmaj7: ["F2", "A3", "C4", "E4"],
  Em7: ["E2", "G3", "B3", "D4"],
  Dm7: ["D2", "F3", "A3", "C4"],
  G7: ["G2", "B3", "D4", "F4"],
  Cmaj7: ["C3", "E4", "G4", "B4"],
};

// [start (s), chord], each lasting until the next; the last runs to the end card.
const PROGRESSION = [[0, "Fmaj7"], [2.5, "Em7"], [5, "Dm7"], [7.5, "G7"], [10, "Fmaj7"], [12.5, "Dm7"], [13.75, "G7"], [15, null]];

// The tune, one bar per line in eighths ("-" holds, "." rests), keyed by bar number.
const MELODY = {
  0: ". . . . . . C5 D5",
  1: "E5 - - D5 B4 - G4 -",
  2: "A4 - - - . . . .",
  3: ". . B4 D5 F5 - E5 D5",
  4: "E5 - C5 - A4 - C5 E5",
  5: "F5 - E5 D5 - - B4 D5",
};

// Drums play from DRUMS_FROM to the end card, except while the cat is away.
const DRUMS_FROM = 2.5;
const DRUMS_REST = [5, 7.5];

const MUSIC_GAIN = 0.2;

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

// ---------------------------------------------------------------- instruments (after src/music.mjs)

const epiano = (freq, decay = 1.1) => (t) =>
  (Math.sin(TAU * freq * t) * env(t, 0.005, decay) +
    0.2 * Math.sin(TAU * 2 * freq * t) * env(t, 0.002, 0.22) +
    0.05 * Math.sin(TAU * 7 * freq * t) * env(t, 0.001, 0.03)) *
  (1 + 0.1 * Math.sin(TAU * 4 * t));

const softBass = (freq, length) => (t) =>
  (Math.sin(TAU * freq * t) + 0.3 * Math.sin(TAU * 2 * freq * t)) * env(t, 0.01, 0.7) * (t < length ? 1 : Math.exp(-(t - length) / 0.05));

function kick() {
  const SECONDS = 0.25, FROM = 140, TO = 46, GLIDE = 0.09;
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
    return (high * env(t, 0.002, decay) + body * Math.sin(TAU * 180 * t) * env(t, 0.001, 0.05)) * 0.6;
  });
}
const snare = (seed) => noiseHit(seed, 0.22, 0.08, { highpass: 0.8, body: 0.5 });
const hat = (seed) => noiseHit(seed, 0.08, 0.02, { highpass: 0.97 });

function crackle(seconds, seed) {
  const next = noise(seed);
  const pops = noise(seed + 1);
  let hiss = 0;
  return Float32Array.from({ length: Math.round(seconds * SAMPLE_RATE) }, () => {
    hiss += 0.07 * (next() - hiss);
    const pop = pops() > 0.9993 ? next() * 3.5 : 0;
    return hiss * 0.5 + pop;
  });
}

// ---------------------------------------------------------------- parts

function chordSpans() {
  return PROGRESSION.slice(0, -1).map(([from, chord], i) => ({ from, to: PROGRESSION[i + 1][0], chord }));
}

/** Electric-piano chords on beat 1 and the swung "and" of beat 2 (and beat 3 for a full bar). */
function chords(out, spans) {
  for (const { from, to, chord } of spans) {
    for (const offset of [0, 1.5 * BEAT + SWING, 2 * BEAT, 3.5 * BEAT + SWING]) {
      const at = from + offset;
      if (at >= to - 1e-9) continue;
      const strong = offset === 0 || offset === 2 * BEAT;
      CHORDS[chord].slice(1).forEach((note, i) => place(out, at + i * 0.014, 1.8, strong ? 0.15 : 0.09, epiano(hz(note))));
    }
  }
}

function bass(out, spans) {
  for (const { from, to, chord } of spans) {
    for (let at = from; at < to - 1e-9; at += 2 * BEAT) {
      place(out, at, 1.6 * BEAT, 0.3, softBass(hz(CHORDS[chord][0]), 1.4 * BEAT));
    }
  }
}

function tune(out) {
  for (const [bar, line] of Object.entries(MELODY)) {
    const tokens = line.split(/\s+/);
    tokens.forEach((token, i) => {
      if (token === "-" || token === ".") return;
      let length = 1;
      while (tokens[i + length] === "-") length++;
      const at = Number(bar) * BAR + i * EIGHTH + (i % 2 ? SWING : 0);
      place(out, at, length * EIGHTH + 0.9, 0.22, epiano(hz(up(token, -1)), 0.8));
    });
  }
}

function drums(out) {
  const thump = kick();
  let seed = 300;
  for (let index = 0; DRUMS_FROM + index * EIGHTH < END.at - 1e-9; index++) {
    const at = DRUMS_FROM + index * EIGHTH + (index % 2 ? SWING : 0);
    if (at >= DRUMS_REST[0] && at < DRUMS_REST[1]) continue;
    const beat = (index / 2) % 4;
    if (index % 2 === 0 && (beat === 0 || beat === 2.5)) placeSamples(out, at, thump, 0.5);
    if (beat === 2.5 && index % 2 === 1) placeSamples(out, at, thump, 0.3);
    if (index % 2 === 0 && beat === 2) placeSamples(out, at, snare(seed++), 0.2);
    placeSamples(out, at, hat(seed++), index % 2 ? 0.05 : 0.08);
  }
}

/** The end: a Cmaj7 as the end card arrives, a two-note tag, and a last C chord ringing on the hop. */
function ending(out) {
  const { cat, hop } = END.beats;
  const voice = (note, decay) => epiano(hz(note), decay);
  ["C3", "E4", "G4", "B4", "D5"].forEach((note, i) => place(out, END.at + i * 0.02, 2.6, i ? 0.15 : 0.22, voice(note, 1.4)));
  place(out, END.at, 2.4, 0.3, softBass(hz("C2"), 2));
  place(out, cat + 0.9, 0.6, 0.18, voice("G4", 0.5));
  place(out, hop - 0.3, 0.6, 0.18, voice("A4", 0.5));
  ["C3", "G3", "C4", "E4", "G4", "C5"].forEach((note, i) => place(out, hop + i * 0.025, 2.4, 0.13, voice(note, 1.6)));
  place(out, hop, 2.4, 0.26, softBass(hz("C2"), 2));
}

/** The music, as samples at SAMPLE_RATE over DURATION. */
export function music() {
  const out = new Float32Array(Math.round(DURATION * SAMPLE_RATE));
  const spans = chordSpans();
  chords(out, spans);
  bass(out, spans);
  tune(out);
  drums(out);
  ending(out);
  placeSamples(out, 0, crackle(DURATION, 21), 0.05);
  // Fades in, dips while the cat is away, and fades out at the very end.
  const level = [[0, 0.5], [0.8, 1], [5, 1], [5.6, 0.6], [7.3, 0.6], [7.5, 1], [DURATION - 1.2, 1], [DURATION - 0.05, 0]];
  for (let i = 0; i < out.length; i++) out[i] *= MUSIC_GAIN * levelAt(level, i / SAMPLE_RATE);
  return out;
}
