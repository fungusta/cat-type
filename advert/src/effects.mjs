// The advert's sound effects, made to sit inside the lofi music (src/music.mjs): every pitched sound
// is in C major and follows the music's chords, and scripts/build.mjs puts all of them, key clicks
// included, through one small warm room (room, below) so they sound recorded in the same place as
// the music. Everything is made from sines and seeded noise, so every render is identical.
//
// effectSounds(cues, keys) turns the timeline's sound cues into cues and sounds for mixCues. Cues of
// the same sound get notes in order, so the outfit swaps climb a scale as they speed up, the unlock
// chimes lift, and the stat bars rise.

import { env, hz, noise, TAU } from "./synth.mjs";
import { SAMPLE_RATE } from "./timeline.mjs";

// Notes for each pitched cue, in the order the cues happen.
// Outfit swaps: up the C major pentatonic, which fits every chord under them (C, G, Am).
const SWAP_NOTES = ["C4", "D4", "E4", "G4", "A4", "C5", "D5", "E5", "G5", "A5", "C6", "D6", "E6", "G6", "A6", "C7"];
// Unlock chimes: rolled three-note chords whose top note lifts each time (over F, C and G).
const CHIME_CHORDS = [["C5", "E5", "G5"], ["E5", "G5", "C6"], ["G5", "B5", "D6"]];
// Stat bars: a soft rising run over Am, landing on C as the chord turns to F.
const TICK_NOTES = ["A4", "C5", "D5", "E5", "G5", "A5", "C6"];
// Card swells: the chord each card's downbeat lands on (7 s: C, 13 s: F, 18 s: mid Am lead-in).
const SWELL_CHORDS = [["C4", "E4", "G4", "C5"], ["F3", "A3", "C4", "F4"], ["A3", "C4", "E4", "A4"]];

/** Renders `seconds` of `voice(t)` into a new array. */
const render = (seconds, voice) => Float32Array.from({ length: Math.round(seconds * SAMPLE_RATE) }, (_, i) => voice(i / SAMPLE_RATE));

/** One-pole low-pass, in place. */
function lowPass(samples, cutoffHz) {
  const alpha = 1 - Math.exp((-TAU * cutoffHz) / SAMPLE_RATE);
  let level = 0;
  for (let i = 0; i < samples.length; i++) samples[i] = level += alpha * (samples[i] - level);
  return samples;
}

// ---------------------------------------------------------------- voices

/** Kalimba: a round sine with a quick metallic overtone and a tiny thumb tap. */
const kalimba = (freq, decay) => {
  const tap = noise(Math.round(freq));
  return lowPass(render(decay * 3, (t) =>
    Math.sin(TAU * freq * t) * env(t, 0.002, decay) +
    0.25 * Math.sin(TAU * 5.95 * freq * t) * env(t, 0.001, 0.025) +
    (t < 0.004 ? 0.15 * tap() : 0)), 5000);
};

/** Vibraphone: a sine bar with a soft fourth partial and its motor tremolo. */
const vibes = (freq) => render(1.6, (t) =>
  (Math.sin(TAU * freq * t) * env(t, 0.003, 0.7) + 0.18 * Math.sin(TAU * 4 * freq * t) * env(t, 0.002, 0.12)) *
  (1 - 0.25 * (0.5 + 0.5 * Math.sin(TAU * 5.5 * t))));

/** The cat's pop: a soft, low "bloop" that slides down onto C, with a little body thump. */
function bloop() {
  const SECONDS = 0.35, FROM = hz("G5"), TO = hz("C4"), GLIDE = 0.07;
  const ratio = Math.log(TO / FROM) / GLIDE;
  const phase = (t) => (t < GLIDE ? (TAU * FROM * (Math.exp(ratio * t) - 1)) / ratio : (TAU * FROM * (TO / FROM - 1)) / ratio + TAU * TO * (t - GLIDE));
  return lowPass(render(SECONDS, (t) => Math.sin(phase(t)) * env(t, 0.004, 0.09) + 0.5 * Math.sin(TAU * 90 * t) * env(t, 0.002, 0.05)), 3000);
}

/** A card swell: the coming chord, played backwards like reversed tape, under a soft breath of noise.
 *  Starts LEAD seconds before its cue and peaks just after it, on the music's downbeat. */
const SWELL_LEAD = 0.45;
function swell(chord, seed) {
  const SECONDS = SWELL_LEAD + 0.3, PEAK = SWELL_LEAD + 0.16;
  const next = noise(seed);
  let air = 0;
  const notes = chord.map(hz);
  const out = render(SECONDS, (t) => {
    const rise = t < PEAK ? (t / PEAK) ** 2.5 : Math.exp(-(t - PEAK) / 0.05);
    const backwards = Math.max(0, PEAK - t);
    const tone = notes.reduce((sum, f) => sum + Math.sin(TAU * f * t) * (0.6 + 0.4 * Math.exp(-backwards / 0.3)), 0) / notes.length;
    air += 0.05 * (next() - air);
    return rise * (tone + 1.2 * air);
  });
  return lowPass(out, 2400);
}

/** A small warm room: four damped comb filters into two all-passes (a cut-down Freeverb). */
export function room(dry, { wet = 0.2, size = 0.8, damping = 0.35 } = {}) {
  const combs = [1557, 1617, 1491, 1422].map((n) => ({ buffer: new Float32Array(Math.round(n * 1.09)), index: 0, store: 0 }));
  const passes = [556, 441].map((n) => ({ buffer: new Float32Array(Math.round(n * 1.09)), index: 0 }));
  const out = new Float32Array(dry.length);
  for (let i = 0; i < dry.length; i++) {
    const input = dry[i] * 0.25;
    let sum = 0;
    for (const comb of combs) {
      const value = comb.buffer[comb.index];
      comb.store = value * (1 - damping) + comb.store * damping;
      comb.buffer[comb.index] = input + comb.store * size;
      comb.index = (comb.index + 1) % comb.buffer.length;
      sum += value;
    }
    for (const pass of passes) {
      const value = pass.buffer[pass.index];
      pass.buffer[pass.index] = sum + value * 0.5;
      pass.index = (pass.index + 1) % pass.buffer.length;
      sum = value - sum;
    }
    out[i] = dry[i] + wet * sum;
  }
  return out;
}

// ---------------------------------------------------------------- cues

/** Gain of each sound relative to its cue's gain, set so each is about as loud as the old sound it replaced. */
const LEVEL = { key: 0.85, pop: 0.52, whoosh: 0.55, swap: 0.45, chime: 0.2, tick: 0.34 };
// The swaps quieten as they climb, so the fast high notes stay gentle.
const SWAP_TAPER = 0.7;
// The unlock chords roll upward, one note this long after the last (s).
const CHIME_ROLL = 0.045;

/** A rolled chord on the vibraphone. */
function rolledChord(notes) {
  const voices = notes.map((note) => vibes(hz(note)));
  const roll = Math.round(CHIME_ROLL * SAMPLE_RATE);
  const out = new Float32Array(voices[0].length + roll * (voices.length - 1));
  voices.forEach((voice, i) => voice.forEach((value, j) => (out[i * roll + j] += value)));
  return out;
}

/**
 * Turns the timeline's cues ({ t, sound, gain }, sound being pop, whoosh, swap, chime, tick or a key
 * in `keys`) into { cues, sounds } for mixCues: each pitched cue gets its own note, card swells start
 * SWELL_LEAD early so they peak on the beat, and every gain is scaled by LEVEL.
 */
export function effectSounds(cues, keys) {
  const sounds = { ...keys, pop: bloop() };
  const count = {};
  const placed = cues.map(({ t, sound, gain }) => {
    const n = (count[sound] = (count[sound] ?? -1) + 1);
    if (keys[sound]) return { t, sound, gain: gain * LEVEL.key };
    if (sound === "pop") return { t, sound, gain: gain * LEVEL.pop };
    const name = `${sound}-${n}`;
    if (sound === "whoosh") {
      sounds[name] = swell(SWELL_CHORDS[n % SWELL_CHORDS.length], 40 + n);
      return { t: t - SWELL_LEAD, sound: name, gain: gain * LEVEL.whoosh };
    }
    if (sound === "swap") {
      const step = Math.min(n, SWAP_NOTES.length - 1);
      sounds[name] = kalimba(hz(SWAP_NOTES[step]), 0.35);
      return { t, sound: name, gain: gain * LEVEL.swap * (1 - (SWAP_TAPER * step) / (SWAP_NOTES.length - 1)) };
    }
    if (sound === "chime") {
      sounds[name] = rolledChord(CHIME_CHORDS[n % CHIME_CHORDS.length]);
      return { t, sound: name, gain: gain * LEVEL.chime };
    }
    if (sound === "tick") {
      sounds[name] = kalimba(hz(TICK_NOTES[Math.min(n, TICK_NOTES.length - 1)]), 0.25);
      return { t, sound: name, gain: gain * LEVEL.tick };
    }
    throw new Error(`no sound for cue "${sound}"`);
  });
  return { cues: placed, sounds };
}
