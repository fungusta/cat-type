// "Late-night shift": the timeline of a 21 s Cat Type advert, told as a before and after.
// A dim, cold editor at 11:48 PM with slow, lonely typing; on one keystroke a tiny cat pops up
// beside the caret, the scene warms, the music comes in, the typing picks up, and at midnight the
// cat earns its headphones. Then the closing line and the end card.
//
// Pure data and pure functions only (no DOM, no Node APIs), so the page, the soundtrack build and
// the tests all read the same times. Times are in seconds.

import { pawFor } from "../../src/timeline.mjs";

export const COMPOSITION_ID = "latenight";
export const FPS = 60;
export const WIDTH = 1920;
export const HEIGHT = 1080;
export const DURATION = 21;
export const SAMPLE_RATE = 48000;

// The music (music.mjs) is 90 BPM. Its first downbeat is the turn: the keystroke that brings the cat.
export const BPM = 90;
export const BEAT = 60 / BPM;
export const BAR = 4 * BEAT;
export const TURN = 4.6;
/** Advert time of the music's downbeat `n` bars after the turn. */
export const bar = (n) => TURN + n * BAR;
// Midnight (and the achievement) on bar 3, the closing line on bar 4, the end card on bar 5.
export const MIDNIGHT = bar(3);
export const CLOSE = bar(4);
export const END = bar(5);

// How long the scene takes to warm up after the turn, and how long the cat's pop lasts.
export const WARM_SPAN = 1.6;
export const POP_SPAN = 0.42;

// The editor's lines. Line 0 (a heading) and 1 (a few grey placeholder bars) are already written;
// the rest are typed. `gaps` (before the turn) are the slow, uneven gaps between keys; `pace` (after
// it) starts at `first` and closes in on `steady` by `ratio` per key, like a person warming up.
// Each typed line ends with Enter, `enter` seconds after its last key.
export const LINES = [
  { kind: "heading", text: "Final report — draft 3" },
  { kind: "placeholder", text: "" },
  {
    kind: "typed",
    text: "One more page...",
    start: 0.55,
    // O n e _ m o r e _ p a g e . . .  (a long, tired pause before "page")
    gaps: [0.18, 0.15, 0.22, 0.2, 0.16, 0.18, 0.2, 0.24, 0.5, 0.17, 0.15, 0.18, 0.24, 0.26, 0.3],
    enter: 0.22,
  },
  { kind: "typed", text: "Okay, this is kind of fun.", start: TURN, pace: { first: 0.22, steady: 0.112, ratio: 0.78 }, enter: 0.26 },
  { kind: "typed", text: "Two more pages and done.", pace: { first: 0.1, steady: 0.078, ratio: 0.8 }, after: 0.28, enter: 0.26 },
  { kind: "typed", text: "Last bit, then bed.", pace: { first: 0.09, steady: 0.08, ratio: 0.8 }, after: 0.45, enter: null },
  { kind: "typed", text: "Done! Good night.", start: MIDNIGHT + 1.0, pace: { first: 0.14, steady: 0.12, ratio: 0.8 }, enter: null },
];
// The first line typed after the turn.
export const FIRST_WARM_LINE = 3;
// The editor keeps the line being typed on this row: later lines scroll the page up a row each.
export const CARET_ROW = 3;

// Midnight's achievement: an accessory the app unlocks by typing (cat_accessories.py), never a secret one.
export const ACHIEVEMENT = { t: MIDNIGHT, id: "headphones", title: "In the Zone", accessory: "Headphones", slot: "ears", until: CLOSE - 0.25 };

export const CAPTIONS = [
  { text: "Another late one.", from: 0.12, to: 4.1 },
  { text: "Then a tiny cat shows up right where you type.", from: 5.35, to: 8.5 },
  { text: "Its paws tap along with every key.", from: 8.85, to: 12.1 },
];
export const CLOSING = { text: "Brighten up your day, one key at a time.", from: CLOSE + 0.1, to: END };
export const END_CARD = { title: "Cat Type", line: "Get it for Windows, Mac or Linux", url: "fungusta.github.io/cat-type", cat: "gray" };
// End card beats after END: the cat pops in, then the title, the pill and the URL.
export const END_BEATS = { cat: END + 0.1, title: END + 0.45, line: END + 0.8, url: END + 1.1, hop: END + 1.9 };

// The clock in the corner: 11:48 PM until the turn, then the minutes fly by to 12:00 AM at MIDNIGHT.
const CLOCK_START = 23 * 60 + 48;
const CLOCK_FLY_FROM = TURN + 0.8;
const CLOCK_AFTER_MIDNIGHT = MIDNIGHT + 2.2;

// Paw tap shape, as in the app's 0.16 s tap frame.
const PAW_HOLD = 0.08;
const PAW_RELEASE = 0.16;
// A paw's toe beans hide while it is pressed further down than this.
export const BEANS_HIDE_DEPTH = 0.5;
// Fast typing excites the cat, as in the app (five keys inside 0.34 s), held a little after so the
// face never flickers: excited while the last five keys span at most EXCITE_SPAN and the last key
// was under EXCITE_HOLD ago.
const EXCITE_SPAN = 0.42;
const EXCITE_HOLD = 0.3;
// The cat also beams as it lands and when it earns the headphones.
const BEAMS = [[TURN + 0.45, TURN + 0.95], [MIDNIGHT + 0.12, MIDNIGHT + 1.05]];

const byTime = (a, b) => a.t - b.t;
const clamp01 = (x) => Math.min(1, Math.max(0, x));

function paceGaps({ first, steady, ratio }, count) {
  return Array.from({ length: count }, (_, i) => steady + (first - steady) * ratio ** i);
}

/** Every key press, in time order: { t, line, index, char ("\n" for Enter), paw, warm }. */
export function presses() {
  const keys = [];
  let previousEnd = 0;
  LINES.forEach((line, lineIndex) => {
    if (line.kind !== "typed") return;
    const count = line.text.length;
    const gaps = line.gaps ?? paceGaps(line.pace, count - 1);
    if (gaps.length !== count - 1) throw new Error(`line ${lineIndex} needs ${count - 1} gaps, has ${gaps.length}`);
    let t = line.start ?? previousEnd + line.after;
    let previousPaw = null;
    for (let i = 0; i < count; i++) {
      if (i > 0) t += gaps[i - 1];
      const char = line.text[i];
      let paw = pawFor(char);
      if (paw === "alternate") paw = previousPaw === "left" ? "right" : "left";
      keys.push({ t, line: lineIndex, index: i, char, paw, warm: t >= TURN - 1e-9 });
      previousPaw = paw;
    }
    if (line.enter !== null) {
      t += line.enter;
      // Enter is the app's two-paw stomp.
      keys.push({ t, line: lineIndex, index: count, char: "\n", paw: "both", warm: t >= TURN - 1e-9 });
    }
    previousEnd = t;
  });
  return keys.sort(byTime);
}

const PRESSES = presses();

/** How many characters of each line show at time t (written lines show in full). */
export function typedAt(t) {
  return LINES.map((line, i) => {
    if (line.kind !== "typed") return line.text.length;
    return PRESSES.filter((key) => key.line === i && key.char !== "\n" && key.t <= t).length;
  });
}

/** The line the caret is on at time t: the last line with a key pressed, moved down by its Enter. */
export function caretLineAt(t) {
  const last = PRESSES.findLast((key) => key.t <= t);
  if (!last) return LINES.findIndex((line) => line.kind === "typed");
  return last.char === "\n" ? last.line + 1 : last.line;
}

/** Rows the page has scrolled up at time t, keeping the caret line on CARET_ROW. */
export function scrollRowsAt(t) {
  return Math.max(0, caretLineAt(t) - CARET_ROW);
}

/** True while the caret is drawn: solid while typing, blinking (0.53 s on, 0.53 s off) when idle. */
export function caretOnAt(t) {
  const last = PRESSES.findLast((key) => key.t <= t);
  const idle = last ? t - last.t : t + 10;
  if (idle < 0.5) return true;
  return Math.floor((idle - 0.5) / 0.53) % 2 === 1;
}

function pawDepth(press, t) {
  if (!press) return 0;
  const age = t - press.t;
  if (age < PAW_HOLD) return 1;
  if (age < PAW_RELEASE) return (PAW_RELEASE - age) / (PAW_RELEASE - PAW_HOLD);
  return 0;
}

/** The cat at time t: shown (from the turn), its pop progress, paws, face, and outfit. */
export function catAt(t) {
  const past = PRESSES.filter((key) => key.t <= t && key.warm);
  const latestOn = (side) => past.findLast((key) => key.paw === side || key.paw === "both");
  const left = pawDepth(latestOn("left"), t);
  const right = pawDepth(latestOn("right"), t);
  const lastFive = past.slice(-5);
  const fast = lastFive.length === 5 && lastFive[4].t - lastFive[0].t <= EXCITE_SPAN && t - lastFive[4].t < EXCITE_HOLD;
  const beaming = BEAMS.some(([from, to]) => t >= from && t < to);
  return {
    shown: t >= TURN,
    pop: clamp01((t - TURN) / POP_SPAN),
    pawLeft: left,
    pawRight: right,
    beansLeft: left <= BEANS_HIDE_DEPTH,
    beansRight: right <= BEANS_HIDE_DEPTH,
    excited: t >= TURN && (fast || beaming),
    headphones: t >= ACHIEVEMENT.t,
  };
}

/** How warm the scene is at time t: 0 (cold night) until the turn, easing to 1 over WARM_SPAN. */
export function warmthAt(t) {
  const x = clamp01((t - TURN) / WARM_SPAN);
  return x * x * (3 - 2 * x);
}

/** The clock's text at time t ("11:48 PM" ... "12:00 AM"). */
export function clockAt(t) {
  let minutes = 0;
  if (t >= CLOCK_FLY_FROM) {
    const step = (MIDNIGHT - CLOCK_FLY_FROM) / 11;
    minutes = Math.min(12, 1 + Math.floor((t - CLOCK_FLY_FROM) / step + 1e-6));
  }
  if (t >= MIDNIGHT - 1e-9) minutes = 12;
  if (t >= CLOCK_AFTER_MIDNIGHT) minutes = 13;
  const total = (CLOCK_START + minutes) % (24 * 60);
  const hours = Math.floor(total / 60);
  const shown = hours % 12 === 0 ? 12 : hours % 12;
  return `${shown}:${String(total % 60).padStart(2, "0")} ${hours < 12 ? "AM" : "PM"}`;
}

/** Opacity (0..1) of a timed caption-like item at time t, fading over `fade` seconds at each end. */
export function shownAt({ from, to }, t, fade = 0.25) {
  if (t < from || t >= to) return 0;
  return Math.min(1, (t - from) / fade, (to - t) / fade);
}

/**
 * The advert's sound cues ({ t, sound, gain }) for effectSounds (advert/src/effects.mjs). Keys
 * before the turn use the muffled "night" clicks, the rest the brighter ones; spaces and Enter use
 * the space-bar recording.
 */
export function soundCues() {
  const cues = [];
  let k = 0;
  for (const key of PRESSES) {
    const set = key.warm ? "day" : "night";
    const big = key.char === " " || key.char === "\n";
    const sound = big ? `${set}-space` : `${set}-key-${(k++ % 6) + 1}`;
    const gain = key.warm ? (key.char === "\n" ? 0.5 : 0.42) : 0.62;
    cues.push({ t: key.t, sound, gain });
  }
  cues.push({ t: TURN, sound: "pop", gain: 0.8 });
  cues.push({ t: ACHIEVEMENT.t, sound: "chime", gain: 1.1 });
  cues.push({ t: END_BEATS.cat, sound: "pop", gain: 0.8 });
  return cues.sort(byTime);
}
