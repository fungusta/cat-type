// The "Late-night shift" soundtrack's music: made in code, original and identical on every render
// (noise from seeded generators, never Math.random). Adapted from the ideas in advert/src/music.mjs.
//
// Before the turn it is nearly silent: a faint room hum, a quiet clock ticking, and one lonely,
// cold piano dyad. A reversed swell then rises into the turn, where a warm lofi band comes in on the
// downbeat (90 BPM, F major-ish colours over C): electric-piano seventh chords whose low-pass filter
// opens over the first bar (the sound "warms up" with the picture), soft bass, swung drums from the
// second bar, a little tune, and vinyl crackle. It resolves to a ringing C major 9 on the end card.

import { env, hz, noise, TAU } from "../../src/synth.mjs";
import { BAR, BEAT, DURATION, END, END_BEATS, SAMPLE_RATE, TURN, bar } from "./latenight.mjs";

const EIGHTH = BEAT / 2;
const SWING = 0.06;

// Bars after the turn: [bass root, chord tones].
const CHORDS = {
  Fmaj9: ["F2", ["A3", "E4", "G4", "C5"]],
  Em7: ["E2", ["G3", "D4", "E4", "B4"]],
  Dm9: ["D2", ["F3", "C4", "E4", "A4"]],
  Cmaj9: ["C2", ["E3", "B3", "D4", "G4"]],
  Cend: ["C2", ["E4", "G4", "B4", "D5"]],
};
const PROGRESSION = ["Fmaj9", "Em7", "Dm9", "Cmaj9", "Fmaj9"];

// The tune, one bar per line in eighths ("-" holds, "." rests), from bar 1 to bar 4.
const MELODY = [
  ". . . . . . A4 C5",
  "E5 - D5 B4 - G4 - E4",
  "F4 - A4 C5 - E5 - D5",
  "E5 - G5 - E5 D5 - C5",
  "A4 - C5 - E5 - D5 B4",
];

const render = (seconds, voice) => Float32Array.from({ length: Math.round(seconds * SAMPLE_RATE) }, (_, i) => voice(i / SAMPLE_RATE));

function place(out, at, samples, gain) {
  const start = Math.round(at * SAMPLE_RATE);
  for (let i = Math.max(0, -start); i < samples.length && start + i < out.length; i++) out[start + i] += gain * samples[i];
}

function levelAt(points, t) {
  if (t <= points[0][0]) return points[0][1];
  for (let i = 1; i < points.length; i++) {
    const [t1, v1] = points[i];
    const [t0, v0] = points[i - 1];
    if (t <= t1) return v0 + ((v1 - v0) * (t - t0)) / (t1 - t0);
  }
  return points.at(-1)[1];
}

/** One-pole low-pass whose cutoff follows cutoff(t), in place. */
function sweep(samples, cutoff) {
  let level = 0;
  for (let i = 0; i < samples.length; i++) {
    const alpha = 1 - Math.exp((-TAU * cutoff(i / SAMPLE_RATE)) / SAMPLE_RATE);
    samples[i] = level += alpha * (samples[i] - level);
  }
  return samples;
}

// ---------------------------------------------------------------- instruments

/** Electric piano: a soft sine with a bell overtone and a slow tremolo. */
const epiano = (freq, seconds, decay = 1.4) => render(seconds, (t) =>
  (Math.sin(TAU * freq * t) * env(t, 0.005, decay) +
    0.2 * Math.sin(TAU * 2 * freq * t) * env(t, 0.002, 0.3) +
    0.05 * Math.sin(TAU * 7 * freq * t) * env(t, 0.001, 0.03)) *
  (1 + 0.1 * Math.sin(TAU * 4 * t)));

/** A cold, thin piano note for the lonely opening: mostly fundamental, long ring. */
const coldNote = (freq) => render(3.2, (t) => (Math.sin(TAU * freq * t) + 0.3 * Math.sin(TAU * 3 * freq * t) * Math.exp(-t / 0.4)) * env(t, 0.003, 1.3));

const softBass = (freq, length) => render(length + 0.08, (t) =>
  (Math.sin(TAU * freq * t) + 0.3 * Math.sin(TAU * 2 * freq * t)) * env(t, 0.01, 0.9) * (t < length ? 1 : Math.exp(-(t - length) / 0.03)));

function kick() {
  const FROM = 140, TO = 46, GLIDE = 0.1;
  const ratio = Math.log(TO / FROM) / GLIDE;
  return render(0.3, (t) => {
    const phase = t < GLIDE ? (TAU * FROM * (Math.exp(ratio * t) - 1)) / ratio : (TAU * FROM * (TO / FROM - 1)) / ratio + TAU * TO * (t - GLIDE);
    return Math.sin(phase) * env(t, 0.002, 0.14);
  });
}

function noiseHit(seed, seconds, decay, highpass, body = 0) {
  const next = noise(seed);
  let last = 0;
  return render(seconds, (t) => {
    const raw = next();
    const high = raw - highpass * last;
    last = raw;
    return (high * env(t, 0.001, decay) + body * Math.sin(TAU * 180 * t) * env(t, 0.001, 0.06)) * 0.6;
  });
}
const snare = (seed) => sweep(noiseHit(seed, 0.25, 0.08, 0.8, 0.5), () => 3500);
const hat = (seed) => noiseHit(seed, 0.07, 0.02, 0.97);

/** The clock's tick: a tiny woody click, `pitch` Hz. */
const tick = (pitch, seed) => {
  const next = noise(seed);
  return render(0.06, (t) => (0.6 * Math.sin(TAU * pitch * t) + 0.4 * next()) * env(t, 0.0005, 0.008));
};

/** Soft filtered noise for the room or the vinyl. */
function hiss(seconds, seed, smooth, pops = 0) {
  const next = noise(seed);
  const popNoise = noise(seed + 1);
  let level = 0;
  return render(seconds, () => {
    level += smooth * (next() - level);
    return level + (pops && popNoise() > 1 - pops ? next() * 3 : 0);
  });
}

/** A reversed-tape swell of a chord that peaks exactly `lead` seconds after it starts. */
function reverseSwell(notes, lead, seed) {
  const next = noise(seed);
  let air = 0;
  const freqs = notes.map(hz);
  return sweep(render(lead + 0.25, (t) => {
    const rise = t < lead ? (t / lead) ** 2.2 : Math.exp(-(t - lead) / 0.06);
    const tone = freqs.reduce((sum, f) => sum + Math.sin(TAU * f * t), 0) / freqs.length;
    air += 0.06 * (next() - air);
    return rise * (tone + 1.4 * air);
  }), () => 2600);
}

// ---------------------------------------------------------------- parts

/** The lonely night before the turn: room hum, a quiet clock, one cold dyad, and a swell into the turn. */
function night(out) {
  const room = hiss(TURN + 0.6, 5, 0.02);
  for (let i = 0; i < room.length; i++) room[i] *= Math.min(1, i / SAMPLE_RATE / 0.4) * Math.min(1, Math.max(0, (TURN + 0.6 - i / SAMPLE_RATE) / 0.6));
  place(out, 0, room, 0.5);
  // The clock: tick, tock, once a second, fading as the turn nears.
  for (let s = 0, n = 0; s < TURN - 0.4; s += 1, n++) place(out, 0.35 + s, tick(n % 2 ? 1900 : 2500, 300 + n), 0.07);
  // One cold, open dyad (A and E), like a sigh.
  place(out, 1.6, coldNote(hz("A3")), 0.1);
  place(out, 1.66, coldNote(hz("E4")), 0.07);
  // The reversed swell into the first warm chord.
  const lead = 0.9;
  place(out, TURN - lead, reverseSwell(["F3", "A3", "E4", "C5"], lead, 41), 0.24);
}

/** Electric-piano chords: a long chord on each downbeat and a light swung stab on the "and" of 2 and 4. */
function chords() {
  const keys = new Float32Array(Math.round(DURATION * SAMPLE_RATE));
  PROGRESSION.forEach((name, n) => {
    const [, tones] = CHORDS[name];
    tones.forEach((note, i) => place(keys, bar(n) + i * 0.014, epiano(hz(note), 3.2, 1.6), 0.13));
    for (const beat of [1.5, 3.5]) {
      const at = bar(n) + beat * BEAT + SWING;
      tones.slice(1).forEach((note, i) => place(keys, at + i * 0.01, epiano(hz(note), 0.9, 0.25), 0.07));
    }
  });
  // The ending: a rolled C major 9 that rings out.
  CHORDS.Cend[1].forEach((note, i) => place(keys, END_BEATS.cat + i * 0.03, epiano(hz(note), 3.4, 2.0), 0.15));
  return keys;
}

function tune() {
  const lead = new Float32Array(Math.round(DURATION * SAMPLE_RATE));
  MELODY.forEach((line, n) => {
    const tokens = line.split(/\s+/);
    tokens.forEach((token, i) => {
      if (token === "-" || token === ".") return;
      let length = 1;
      while (tokens[i + length] === "-") length++;
      const at = bar(n) + i * EIGHTH + (i % 2 ? SWING : 0);
      place(lead, at, epiano(hz(token), length * EIGHTH + 0.9, 0.6), 0.2);
    });
  });
  // A last high note over the end card, on the cat's hop.
  place(lead, END_BEATS.hop, epiano(hz("G5"), 2, 1.2), 0.14);
  return lead;
}

function bass(out) {
  PROGRESSION.forEach((name, n) => {
    const root = hz(CHORDS[name][0]);
    place(out, bar(n), softBass(root, 1.4 * BEAT), 0.36);
    place(out, bar(n) + 2.5 * BEAT + SWING, softBass(root * 2, 0.4 * BEAT), 0.22);
    place(out, bar(n) + 3 * BEAT, softBass(root * 1.5, 0.8 * BEAT), 0.26);
  });
  place(out, END_BEATS.cat, softBass(hz("C2"), 2.4), 0.36);
}

/** The kick on the turn's downbeat, then a swung boom-bap pattern from bar 1 until the end card. */
function drums(out) {
  const thump = kick();
  place(out, TURN, thump, 0.62);
  let seed = 500;
  for (let n = 1; bar(n) < END - 1e-6; n++) {
    for (let e = 0; e < 8; e++) {
      const at = bar(n) + e * EIGHTH + (e % 2 ? SWING : 0);
      if (e === 0 || e === 5) place(out, at, thump, e === 0 ? 0.6 : 0.42);
      if (e === 2 || e === 6) place(out, at, snare(seed++), 0.2);
      place(out, at, hat(seed++), e % 2 ? 0.05 : 0.08);
    }
  }
  // Bar 0: just hats coming in on its second half, so the band builds.
  for (let e = 4; e < 8; e++) place(out, bar(0) + e * EIGHTH + (e % 2 ? SWING : 0), hat(900 + e), 0.04 + 0.01 * e);
}

/** The music, as samples at SAMPLE_RATE over DURATION. */
export function music() {
  const out = new Float32Array(Math.round(DURATION * SAMPLE_RATE));
  night(out);
  // The warm band: its keys and tune open from a muffled 380 Hz to bright over the first bar.
  const open = (t) => (t < TURN ? 380 : 380 + 7600 * Math.min(1, (t - TURN) / (0.9 * BAR)) ** 2);
  const keys = sweep(chords(), open);
  const lead = sweep(tune(), open);
  place(out, 0, keys, 1);
  place(out, 0, lead, 1);
  bass(out);
  drums(out);
  // Vinyl crackle only once it is warm.
  const vinyl = hiss(DURATION - TURN, 9, 0.08, 0.0006);
  for (let i = 0; i < vinyl.length; i++) vinyl[i] *= Math.min(1, i / SAMPLE_RATE / 1.2);
  place(out, TURN, vinyl, 0.035);
  // Gain shape: full, then fades over the last 1.3 s.
  const level = [[0, 1], [DURATION - 1.3, 1], [DURATION - 0.05, 0]];
  for (let i = 0; i < out.length; i++) out[i] *= levelAt(level, i / SAMPLE_RATE);
  return out;
}
