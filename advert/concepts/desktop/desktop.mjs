// "On your desktop": what happens when, for the desktop concept advert.
// Pure data and pure functions only (no DOM, no Node APIs), so node:test can check them.
// Times are in seconds from the start of the video.
//
// The cat follows the app's own rules (cat_type.py AnimationState): it shows on a key, stays for
// HIDE_AFTER seconds after the last key and fades over the last FADE of them; five keys inside
// 0.34 s give the excited face; Enter stomps (both paws), space taps both paws, and other keys tap
// the paw on their side of the keyboard (pawFor in src/timeline.mjs, copied from cat_type.py).

import { pawFor as sidePaw } from "../../src/timeline.mjs";

export const FPS = 60;
export const WIDTH = 1920;
export const HEIGHT = 1080;
export const DURATION = 20;
export const SAMPLE_RATE = 48000;

// The app's defaults (AnimationState in cat_type.py).
export const HIDE_AFTER = 0.9;
export const FADE = 0.35;
const EXCITED_KEYS = 5;
const EXCITED_WINDOW = 0.34;
const TAP_FRAME = 0.16;

// Paw tap shape (as the main advert): fully down for PAW_HOLD, back up by PAW_RELEASE.
const PAW_HOLD = 0.08;
const PAW_RELEASE = 0.16;
// A paw's toe beans hide while it is pressed further down than this.
const BEANS_HIDE_DEPTH = 0.5;

// The pop when the cat appears (an advert flourish on top of the app's plain show): scale from
// POP_FROM to 1 with a small overshoot over POP seconds.
const POP = 0.3;
const POP_FROM = 0.35;

// What gets typed. Each run starts at `at`; the gap between letters starts at `first` and closes in
// on `steady` by `ratio` each key, so the typing speeds up like a person finding their rhythm.
// "\n" is Enter. The fourth run is a fast burst (gaps well under 0.085 s) that makes the cat excited.
export const RUNS = [
  { at: 0.4, text: "Weekend plans", first: 0.2, steady: 0.11, ratio: 0.72 },
  { at: 2.25, text: "\n- bake cinnamon rolls", first: 0.16, steady: 0.095, ratio: 0.72 },
  { at: 7.5, text: "\n- call Gran", first: 0.14, steady: 0.1, ratio: 0.72 },
  { at: 8.85, text: "\n- finally start my novel!!!", first: 0.11, steady: 0.05, ratio: 0.7 },
  { at: 12.6, text: "\n- celebrate!", first: 0.14, steady: 0.1, ratio: 0.72 },
];

// The look the cat wears: plain Mushroom, then (hidden between runs, so it pops back dressed) the
// party hat the toast announces. Party hat: 50,000 keystrokes in cat_accessories.py.
export const LOOKS = {
  plain: { cat: "gray", outfit: {} },
  party: { cat: "gray", outfit: { hat: "party-hat" } },
};
export const UNLOCK = { id: "party-hat", name: "Party hat" };
export const TOAST = { in: 10.95, out: 14.2 };
export const HAT_ON = 12.4;

// The captions that carry the story when muted. Each shows from `from` to `to`.
export const CAPTIONS = [
  { text: "Your cursor just got a cat.", from: 0.5, to: 2.75 },
  { text: "It taps along as you type.", from: 2.85, to: 4.85 },
  { text: "Stop typing, it slips away.", from: 4.95, to: 7.4 },
  { text: "Start again, and it's back.", from: 7.5, to: 8.8 },
  { text: "Type fast, it gets excited!", from: 8.9, to: 10.65 },
  { text: "Keep typing to unlock outfits.", from: 10.75, to: 12.5 },
  { text: "Then dress it up.", from: 12.6, to: 14.8 },
];

export const END = {
  at: 15.0,
  title: "Cat Type",
  line: "Get it for Windows, Mac or Linux",
  url: "fungusta.github.io/cat-type",
  beats: { cat: 15.15, title: 15.45, line: 15.8, url: 16.1, hop: 17.6 },
};

// The camera: where in the desktop (px) it looks, and how close (1 = the whole desktop). Between
// keys it eases in and out; it holds after the last.
export const CAMERA = [
  { t: 0, x: 830, y: 400, s: 1.4 },
  { t: 2, x: 840, y: 410, s: 1.45 },
  { t: 7.4, x: 840, y: 430, s: 1.45 },
  { t: 8.8, x: 820, y: 460, s: 1.62 },
  { t: 10.45, x: 840, y: 470, s: 1.7 },
  { t: 11.1, x: 1040, y: 400, s: 1.12 },
  { t: 12.05, x: 1040, y: 400, s: 1.12 },
  { t: 12.6, x: 820, y: 500, s: 1.62 },
  { t: 15, x: 830, y: 505, s: 1.66 },
];

const clamp01 = (x) => Math.min(1, Math.max(0, x));
const smooth = (x) => x * x * (3 - 2 * x);
const backOut = (x, k = 2.2) => 1 + (k + 1) * (x - 1) ** 3 + k * (x - 1) ** 2;

/** The paw a key taps: Enter stomps (both), space taps both, others by keyboard side. */
export function pawForKey(char) {
  if (char === "\n") return "both";
  return sidePaw(char);
}

/** Every keystroke, in time order: { t, char, paw ("left", "right" or "both"), run, index }. */
export function presses() {
  const out = [];
  let taps = 0;
  RUNS.forEach((run, r) => {
    let t = run.at;
    [...run.text].forEach((char, i) => {
      if (i > 0) t += run.steady + (run.first - run.steady) * run.ratio ** (i - 1);
      taps += 1;
      let paw = pawForKey(char);
      // As AnimationState.record_key: an "alternate" key taps left on odd taps, right on even.
      if (paw === "alternate") paw = taps % 2 ? "left" : "right";
      out.push({ t, char, paw, run: r, index: out.length });
    });
  });
  return out;
}

const PRESSES = presses();

/** The full text the editor ends with. */
export const FULL_TEXT = RUNS.map((run) => run.text).join("");

/** How many characters are typed at time t. */
export function typedAt(t) {
  let n = 0;
  while (n < PRESSES.length && PRESSES[n].t <= t) n++;
  return n;
}

/** The last press at or before t, or null. */
function lastPress(t) {
  const n = typedAt(t);
  return n ? PRESSES[n - 1] : null;
}

/** The first press of the run of keys that the press at `index` belongs to (no gap of HIDE_AFTER or more). */
function runStart(index) {
  let i = index;
  while (i > 0 && PRESSES[i].t - PRESSES[i - 1].t < HIDE_AFTER) i--;
  return PRESSES[i];
}

/**
 * The cat's presence at t: opacity (the app's hold and fade), scale (the pop as it appears),
 * and `appeared` (when the current showing began, or null while it is gone).
 */
export function catPresence(t) {
  const last = lastPress(t);
  if (!last) return { opacity: 0, scale: POP_FROM, appeared: null };
  const age = t - last.t;
  const opacity = age < HIDE_AFTER - FADE ? 1 : clamp01((HIDE_AFTER - age) / FADE);
  if (opacity === 0) return { opacity: 0, scale: POP_FROM, appeared: null };
  const start = runStart(last.index);
  const since = t - start.t;
  const scale = since >= POP ? 1 : POP_FROM + (1 - POP_FROM) * backOut(since / POP);
  return { opacity: opacity * clamp01(since / 0.06), scale, appeared: start.t };
}

/** Whether the cat shows its excited face at t: five keys inside 0.34 s, and a key in the last 0.16 s. */
export function excitedAt(t) {
  const n = typedAt(t);
  if (n < EXCITED_KEYS) return false;
  const last = PRESSES[n - 1];
  if (t - last.t > TAP_FRAME) return false;
  return last.t - PRESSES[n - EXCITED_KEYS].t < EXCITED_WINDOW;
}

function pawDepth(press, t) {
  if (!press) return 0;
  const age = t - press.t;
  if (age < PAW_HOLD) return 1;
  if (age < PAW_RELEASE) return (PAW_RELEASE - age) / (PAW_RELEASE - PAW_HOLD);
  return 0;
}

/** How far each paw is pressed at t (0 up, 1 down), and whether its toe beans show. */
export function pawsAt(t) {
  const past = PRESSES.slice(0, typedAt(t));
  const latest = (side) => past.findLast((press) => press.paw === side || press.paw === "both");
  const left = pawDepth(latest("left"), t);
  const right = pawDepth(latest("right"), t);
  return { left, right, beansLeft: left <= BEANS_HIDE_DEPTH, beansRight: right <= BEANS_HIDE_DEPTH };
}

/**
 * Where the cat is between caret positions at t: the index of the caret position it is leaving
 * (from), the one it is going to (to), and how far along (k, 0..1). It glides only while it is
 * showing; a cat that pops back in starts at its new caret.
 */
export function caretGlide(t) {
  const n = typedAt(t);
  if (n === 0) return { from: 0, to: 0, k: 1 };
  const press = PRESSES[n - 1];
  const glide = press.char === "\n" ? 0.2 : 0.07;
  const previous = PRESSES[n - 2];
  if (!previous || press.t - previous.t >= HIDE_AFTER) return { from: n, to: n, k: 1 };
  return { from: n - 1, to: n, k: smooth(clamp01((t - press.t) / glide)) };
}

/** Whether the caret is drawn at t: solid while typing, blinking every 0.5 s once typing stops. */
export function caretOn(t) {
  const last = lastPress(t);
  const since = last ? t - last.t : t;
  if (since < 0.5) return true;
  return Math.floor((since - 0.5) / 0.5) % 2 === 1;
}

/** Which look the cat wears at t. */
export function lookAt(t) {
  return t >= HAT_ON ? "party" : "plain";
}

/** The camera at t: { x, y, s }. */
export function cameraAt(t) {
  if (t <= CAMERA[0].t) return { x: CAMERA[0].x, y: CAMERA[0].y, s: CAMERA[0].s };
  for (let i = 1; i < CAMERA.length; i++) {
    const a = CAMERA[i - 1];
    const b = CAMERA[i];
    if (t <= b.t) {
      const k = smooth((t - a.t) / (b.t - a.t));
      return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k, s: a.s + (b.s - a.s) * k };
    }
  }
  const last = CAMERA.at(-1);
  return { x: last.x, y: last.y, s: last.s };
}

/** The caption showing at t, or null. */
export function captionAt(t) {
  return CAPTIONS.find((caption) => t >= caption.from && t < caption.to) ?? null;
}

// Sound levels (cue gains, before effects.mjs's own LEVEL scaling).
const KEY_GAIN = { normal: 0.55, fast: 0.4 };
const KEY_SOUNDS = 6;

/** Every sound cue ({ t, sound, gain }) in the form effectSounds (src/effects.mjs) takes. */
export function soundCues() {
  const keys = PRESSES.map((press, i) => ({
    t: press.t,
    sound: press.paw === "both" ? "space" : `key-${(i % KEY_SOUNDS) + 1}`,
    gain: RUNS[press.run].steady < 0.08 ? KEY_GAIN.fast : KEY_GAIN.normal,
  }));
  // A pop each time the cat appears; the one wearing the new hat gets a kalimba swap too.
  const appearances = PRESSES.filter((press) => runStart(press.index) === press).map((press) => press.t);
  const pops = appearances.map((t) => ({ t, sound: "pop", gain: 0.6 }));
  const hat = appearances.filter((t) => t >= HAT_ON).slice(0, 1).map((t) => ({ t: t + 0.02, sound: "swap", gain: 0.9 }));
  return [
    ...keys,
    ...pops,
    ...hat,
    { t: TOAST.in + 0.05, sound: "chime", gain: 0.9 },
    { t: END.at, sound: "whoosh", gain: 0.6 },
    { t: END.beats.cat, sound: "pop", gain: 0.6 },
  ].sort((a, b) => a.t - b.t);
}

/** When the cat first pops back wearing the unlocked hat (the burst and swap sound fire then). */
export const HAT_REVEAL = PRESSES.find((press) => press.t >= HAT_ON && runStart(press.index) === press).t;
