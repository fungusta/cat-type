// The advert's background music: a lofi tune composed and synthesised in code, so it is original,
// licence-free and identical on every render (noise comes from seeded generators, never Math.random).
//
// It runs at 120 BPM in C major, the key the sound effects (src/effects.mjs) are tuned to. Bars are
// 2 s long and their downbeats fall ORIGIN after each odd second, so the cards at 7 and 13 s and the
// end card land on a downbeat as each card's swell peaks. Times in ARRANGEMENTS are "music seconds":
// add ORIGIN to get advert time. Each cut (CUTS in timeline.mjs) has its own arrangement, so the
// short cut's tune still ends on its final chord instead of being chopped.

import { env, hz, noise, TAU } from "./synth.mjs";
import { ARRIVE_BEATS, END_BEATS, SAMPLE_RATE, cutDuration, cutTime, presses } from "./timeline.mjs";

const ORIGIN = 0.16;
const BEAT = 0.5;
const EIGHTH = BEAT / 2;
// Off-beat eighths land this late, for the lofi lilt.
const SWING = 0.045;

// Chords as [bass root, three chord tones].
const CHORDS = {
  C: ["C3", "C4", "E4", "G4"],
  G: ["G2", "B3", "D4", "G4"],
  Am: ["A2", "A3", "C4", "E4"],
  F: ["F2", "A3", "C4", "F4"],
};

// The tune, one bar per line in eighths: a note, "-" to hold the one before, "." for a rest. A
// three-note pickup rises with the cat before it lands (bar -1); the tune proper enters with a
// pickup after typing stops (bar 5) and is silent while the cat types.
const MELODY = {
  "-1": ". . . . . G4 A4 B4",
  5: ". . . . G4 A4 B4 D5",
  7: "E5 - G5 - C6 - B5 G5",
  9: "D5 - G5 - B5 - A5 G5",
  11: "C5 - E5 - A5 - G5 E5",
  13: "F5 - A5 - C6 - A5 F5",
  15: "E5 - G5 - C6 - D6 E6",
  17: "D6 - B5 - G5 - - .",
  19: "C6 - B5 A5 - E5 - .",
  21: "A5 - C6 - B5 - D6 -",
};

// Per cut: the chords ([music time, chord], each lasting until the next) and the tune's bars, up to
// `end`, where the ending (below) takes over. The short cut turns bar 17 into a half bar of G that
// resolves to C as its end card arrives.
const ARRANGEMENTS = {
  full: {
    progression: [[1, "C"], [3, "Am"], [5, "F"], [6, "G"], [7, "C"], [9, "G"], [11, "Am"], [13, "F"], [15, "C"], [17, "G"], [19, "Am"], [21, "F"], [22, "G"]],
    melody: MELODY,
    end: 23,
  },
  short: {
    progression: [[1, "C"], [3, "Am"], [5, "F"], [6, "G"], [7, "C"], [9, "G"], [11, "Am"], [13, "F"], [15, "C"], [17, "G"]],
    melody: { ...pick(MELODY, ["-1", 5, 7, 9, 11, 13, 15]), 17: "D6 - B5 - . . . ." },
    end: 18,
  },
};

// The ending, relative to the end card: a final chord as the logo pops in (END_BEATS.cat), a
// two-note tag leading to the cat's hop, and a last ringing chord on the hop (END_BEATS.hop).
const TAG = [[-0.5, "G5"], [-0.25, "B5"]];

// The music sits under the sound effects: it dips while the cat types and fades out over the last
// seconds. MUSIC_GAIN brings the full cut's loudest moment to about 0.32 (a third of full scale).
const MUSIC_GAIN = 0.32 / 1.72;
const TYPING_DIP = 0.6;

/** The object with only the given keys. */
function pick(object, keys) {
  return Object.fromEntries(keys.map((key) => [key, object[key]]));
}

const up = (name, octaves) => name.replace(/-?\d$/, (octave) => String(Number(octave) + octaves));


/** Adds `seconds` of `voice(time)` into `out` from advert time `at`, scaled by `gain`. */
function place(out, at, seconds, gain, voice) {
  const start = Math.round(at * SAMPLE_RATE);
  const length = Math.round(seconds * SAMPLE_RATE);
  for (let i = Math.max(0, -start); i < length && start + i < out.length; i++) out[start + i] += gain * voice(i / SAMPLE_RATE);
}

/** Adds a rendered array into `out` at advert time `at`. */
function placeSamples(out, at, samples, gain) {
  const start = Math.round(at * SAMPLE_RATE);
  for (let i = Math.max(0, -start); i < samples.length && start + i < out.length; i++) out[start + i] += gain * samples[i];
}

/** Piecewise-linear level from [time, value] points. */
function levelAt(points, t) {
  if (t <= points[0][0]) return points[0][1];
  for (let i = 1; i < points.length; i++) {
    const [t1, v1] = points[i];
    const [t0, v0] = points[i - 1];
    if (t <= t1) return v0 + ((v1 - v0) * (t - t0)) / (t1 - t0);
  }
  return points.at(-1)[1];
}

/** Melody notes as { at (advert time), note, length (s) }. */
function melodyNotes(melody) {
  const notes = [];
  for (const [barStart, line] of Object.entries(melody)) {
    const tokens = line.split(/\s+/);
    tokens.forEach((token, i) => {
      if (token === "-" || token === ".") return;
      let length = 1;
      while (tokens[i + length] === "-") length++;
      notes.push({ at: ORIGIN + Number(barStart) + i * EIGHTH, note: token, length: length * EIGHTH });
    });
  }
  return notes;
}

/** Chord spans as { from, to (advert time), chord }. */
function chordSpans({ progression, end }) {
  return progression.map(([at, chord], i) => ({ from: ORIGIN + at, to: ORIGIN + (progression[i + 1]?.[0] ?? end), chord }));
}

// ---------------------------------------------------------------- instruments

/** Electric piano: a soft sine with a quick bell-like overtone and a gentle tremolo. */
const epiano = (freq, decay = 1.1) => (t) =>
  (Math.sin(TAU * freq * t) * env(t, 0.004, decay) +
    0.22 * Math.sin(TAU * 2 * freq * t) * env(t, 0.002, 0.25) +
    0.06 * Math.sin(TAU * 7 * freq * t) * env(t, 0.001, 0.03)) *
  (1 + 0.12 * Math.sin(TAU * 4.5 * t));

/** Soft sine bass with a little second harmonic so it carries on small speakers. */
const softBass = (freq, length) => (t) =>
  (Math.sin(TAU * freq * t) + 0.35 * Math.sin(TAU * 2 * freq * t)) * env(t, 0.008, 0.6) * (t < length ? 1 : Math.exp(-(t - length) / 0.04));

/** A kick: a sine that drops from 150 to 48 Hz. */
function kick() {
  const SECONDS = 0.25, FROM = 150, TO = 48, GLIDE = 0.09;
  const ratio = Math.log(TO / FROM) / GLIDE;
  return Float32Array.from({ length: SECONDS * SAMPLE_RATE }, (_, i) => {
    const t = i / SAMPLE_RATE;
    const phase = t < GLIDE ? (TAU * FROM * (Math.exp(ratio * t) - 1)) / ratio : (TAU * FROM * (TO / FROM - 1)) / ratio + TAU * TO * (t - GLIDE);
    return Math.sin(phase) * env(t, 0.002, 0.12);
  });
}

/** A burst of high-passed seeded noise, with an optional low tone under it. */
function noiseHit(seed, seconds, decay, { highpass, body = 0 }) {
  const next = noise(seed);
  let last = 0;
  return Float32Array.from({ length: Math.round(seconds * SAMPLE_RATE) }, (_, i) => {
    const t = i / SAMPLE_RATE;
    const raw = next();
    const high = raw - highpass * last;
    last = raw;
    return (high * env(t, 0.001, decay) + body * Math.sin(TAU * 190 * t) * env(t, 0.001, 0.05)) * 0.6;
  });
}
const snare = (seed) => noiseHit(seed, 0.2, 0.06, { highpass: 0.85, body: 0.6 });
const shaker = (seed) => noiseHit(seed, 0.09, 0.025, { highpass: 0.97 });

/** Quiet vinyl crackle: soft hiss with sparse seeded pops. */
function crackle(seconds, seed) {
  const next = noise(seed);
  const pops = noise(seed + 1);
  let hiss = 0;
  return Float32Array.from({ length: Math.round(seconds * SAMPLE_RATE) }, () => {
    hiss += 0.08 * (next() - hiss);
    const pop = pops() > 0.9993 ? next() * 4 : 0;
    return hiss * 0.5 + pop;
  });
}

// ---------------------------------------------------------------- parts

/** Electric-piano chords on the downbeat, the swung "and" of beat 2, beat 3 and the "and" of 4. */
function chords(out, spans) {
  for (const { from, to, chord } of spans) {
    for (const offset of [0, 1.5 * BEAT + SWING, 2 * BEAT, 3.5 * BEAT + SWING]) {
      const at = from + offset;
      if (at >= to - 1e-9) continue;
      const onBeat = offset % (2 * BEAT) === 0;
      CHORDS[chord].slice(1).forEach((note, i) => place(out, at + i * 0.012, 1.6, onBeat ? 0.16 : 0.11, epiano(hz(note))));
    }
  }
}

/** Bass on beats 1 and 3 of each chord, with an eighth pickup an octave up before beat 3. */
function bass(out, spans) {
  const GAIN = 0.32;
  for (const { from, to, chord } of spans) {
    for (let at = from; at < to - 1e-9; at += 2 * BEAT) {
      const root = CHORDS[chord][0];
      place(out, at, 1.5 * BEAT + 0.1, GAIN, softBass(hz(root), 1.5 * BEAT));
      if (at + 1.5 * BEAT < to - 1e-9) place(out, at + 1.5 * BEAT, 0.5 * BEAT + 0.1, GAIN * 0.7, softBass(hz(up(root, 1)), 0.5 * BEAT));
    }
  }
}

/** The tune on electric piano, an octave down, swung. */
function tune(out, melody) {
  for (const { at, note, length } of melodyNotes(melody)) {
    const swung = Math.round((at - ORIGIN) / EIGHTH) % 2 ? at + SWING : at;
    place(out, swung, length + 0.8, 0.26, epiano(hz(up(note, -1)), 0.7));
  }
}

/** Half-time drums from bar 1 to `end` (music time): kick on 1 and the "and" of 3, snare on 3, swung shaker eighths. */
function drums(out, end) {
  const KICK = 0.55, SNARE = 0.22, SHAKER = 0.1;
  const thump = kick();
  let seed = 100;
  for (let index = 0; ORIGIN + 1 + index * EIGHTH < ORIGIN + end - 1e-9; index++) {
    const at = ORIGIN + 1 + index * EIGHTH + (index % 2 ? SWING : 0);
    const beat = (index / 2) % 4;
    if (index % 2 === 0 && (beat === 0 || beat === 2.5)) placeSamples(out, at, thump, KICK);
    if (index % 2 === 0 && beat === 2) placeSamples(out, at, snare(seed++), SNARE);
    placeSamples(out, at, shaker(seed++), SHAKER * (index % 2 ? 0.6 : 1));
  }
}

/** A soft rising swell of filtered noise from the start into the first downbeat, as the cat springs up. */
function introSwell(out) {
  const GAIN = 0.35, FROM = 0.2, TO = ORIGIN + 1;
  const next = noise(77);
  let low = 0;
  place(out, FROM, TO - FROM, GAIN, (t) => {
    const x = t / (TO - FROM);
    low += (1 - Math.exp((-TAU * (400 + 5000 * x * x)) / SAMPLE_RATE)) * (next() - low);
    return low * x * x;
  });
}

/** The final chord as the logo pops in, the two-note tag, and the last ringing chord on the hop. */
function ending(out, { cat, hop }) {
  const GAIN = 0.18;
  const voice = (note, decay = 1.6) => epiano(hz(up(note, -1)), decay);
  const chord = (at, ring) => ["C4", "E4", "G4", "C5"].forEach((note, i) => place(out, at + i * 0.015, ring, GAIN, voice(note)));
  chord(cat, 1.45);
  place(out, cat, 1.2, GAIN * 1.6, softBass(hz("C3"), 0.9));
  for (const [before, note] of TAG) place(out, hop + before, 0.5, GAIN * 1.2, voice(note));
  chord(hop, 2.0);
  place(out, hop, 2.0, GAIN * 1.6, softBass(hz("C3"), 1.6));
}

/** The music for a cut, as samples at SAMPLE_RATE over the cut's length. */
export function music(cut = "full") {
  const arrangement = ARRANGEMENTS[cut];
  if (!arrangement) throw new Error(`unknown cut "${cut}"`);
  const duration = cutDuration(cut);
  const out = new Float32Array(Math.round(duration * SAMPLE_RATE));
  const spans = chordSpans(arrangement);
  chords(out, spans);
  bass(out, spans);
  tune(out, arrangement.melody);
  drums(out, arrangement.end);
  introSwell(out);
  ending(out, { cat: cutTime(cut, END_BEATS.cat), hop: cutTime(cut, END_BEATS.hop) });
  placeSamples(out, 0, crackle(duration, 9), 0.05);

  const typing = [ARRIVE_BEATS.smileEnd + 0.15, presses().filter((press) => press.scene === "type").at(-1).t + 0.1];
  const level = [[0, 0.6], [1.1, 1], [typing[0], 1], [typing[0] + 0.2, TYPING_DIP], [typing[1], TYPING_DIP], [typing[1] + 0.4, 1], [duration - 1.4, 1], [duration - 0.1, 0]];
  for (let i = 0; i < out.length; i++) out[i] *= MUSIC_GAIN * levelAt(level, i / SAMPLE_RATE);
  return out;
}

// ---------------------------------------------------------------- the names video

// The names video (src/names.mjs): the same band and key, one chord per two cats, with the tune
// from its first downbeat so each swap sits in it. It resolves to the ending chord as the end card
// arrives, and rings again as the row of cats hops.
const NAMES_ARRANGEMENT = {
  progression: [[1, "C"], [3, "Am"], [5, "F"], [6, "G"]],
  melody: {
    "-1": MELODY["-1"],
    1: MELODY[7],
    3: MELODY[11],
    5: "F5 - A5 - D6 - B5 G5",
  },
  end: 7,
};

/** The names video's music, as samples at SAMPLE_RATE over `duration` seconds. */
export function namesMusic({ duration, end, hop }) {
  const out = new Float32Array(Math.round(duration * SAMPLE_RATE));
  const spans = chordSpans(NAMES_ARRANGEMENT);
  chords(out, spans);
  bass(out, spans);
  tune(out, NAMES_ARRANGEMENT.melody);
  drums(out, NAMES_ARRANGEMENT.end);
  introSwell(out);
  ending(out, { cat: end, hop });
  placeSamples(out, 0, crackle(duration, 9), 0.05);
  const level = [[0, 0.6], [1.1, 1], [duration - 1.4, 1], [duration - 0.1, 0]];
  for (let i = 0; i < out.length; i++) out[i] *= MUSIC_GAIN * levelAt(level, i / SAMPLE_RATE);
  return out;
}

// ---------------------------------------------------------------- the screen-recorded ad

// The screen-recorded ad (recorded/): the full cut's chords and tune from its bar 7 on, so it
// starts on the tune, resolving to the ending chord at `end` as the end card arrives.
const RECORDED_ARRANGEMENT = {
  progression: [[1, "C"], [3, "G"], [5, "Am"], [7, "F"], [9, "C"], [11, "G"], [13, "Am"], [15, "F"], [16, "G"]],
  melody: { "-1": MELODY["-1"], 1: MELODY[7], 3: MELODY[9], 5: MELODY[11], 7: MELODY[13], 9: MELODY[15], 11: MELODY[17], 13: MELODY[19], 15: MELODY[21] },
  end: 17,
};

/** The screen-recorded ad's music, as samples at SAMPLE_RATE over `duration` seconds. */
export function recordedMusic({ duration, end, hop }) {
  const out = new Float32Array(Math.round(duration * SAMPLE_RATE));
  const spans = chordSpans(RECORDED_ARRANGEMENT);
  chords(out, spans);
  bass(out, spans);
  tune(out, RECORDED_ARRANGEMENT.melody);
  drums(out, RECORDED_ARRANGEMENT.end);
  introSwell(out);
  ending(out, { cat: end, hop });
  placeSamples(out, 0, crackle(duration, 9), 0.05);
  const level = [[0, 0.7], [1.1, 1], [duration - 1.4, 1], [duration - 0.1, 0]];
  for (let i = 0; i < out.length; i++) out[i] *= MUSIC_GAIN * levelAt(level, i / SAMPLE_RATE);
  return out;
}

// ---------------------------------------------------------------- the workday ad

// The workday ad (recorded/make_workday.py) runs about 41 s, longer than the recorded arrangement,
// so it loops the full cut's tune (bars 7 to 21, eight lines) over C, G, Am, F, a chord a bar. Each
// eighth line ("A5 C6 B5 D6") gets a half bar of G under its second half, as in the full cut, and
// the last bar (an F) turns to G so it resolves to C as the end card lands on music time `bars`.
const TUNE_LINES = [7, 9, 11, 13, 15, 17, 19, 21];
const LOOP = ["C", "G", "Am", "F"];

function loopedArrangement(bars) {
  const progression = [];
  const melody = { "-1": MELODY["-1"] };
  for (let k = 0; 1 + 2 * k < bars; k++) {
    const at = 1 + 2 * k;
    progression.push([at, LOOP[k % LOOP.length]]);
    if (k % TUNE_LINES.length === TUNE_LINES.length - 1 || at + 2 >= bars) progression.push([at + 1, "G"]);
    melody[at] = MELODY[TUNE_LINES[k % TUNE_LINES.length]];
  }
  return { progression, melody, end: bars };
}

/** The workday ad's music over `duration` seconds; the end card (and final chord) arrives at `end`, an odd second plus ORIGIN. */
export function workdayMusic({ duration, end, hop }) {
  const arrangement = loopedArrangement(Math.round(end - ORIGIN));
  const out = new Float32Array(Math.round(duration * SAMPLE_RATE));
  const spans = chordSpans(arrangement);
  chords(out, spans);
  bass(out, spans);
  tune(out, arrangement.melody);
  drums(out, arrangement.end);
  introSwell(out);
  ending(out, { cat: end, hop });
  placeSamples(out, 0, crackle(duration, 9), 0.05);
  const level = [[0, 0.7], [1.1, 1], [duration - 1.4, 1], [duration - 0.1, 0]];
  for (let i = 0; i < out.length; i++) out[i] *= MUSIC_GAIN * levelAt(level, i / SAMPLE_RATE);
  return out;
}
