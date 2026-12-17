// "Hook-first vertical": a 9:16 (1080x1920, 60 fps, 15 s) Cat Type advert for phone feeds.
// Pure data and pure functions only (no DOM), so the page (stage.js), the soundtrack (build.mjs,
// music.mjs) and the tests all read the same times. Times are in seconds.
//
// Shape: a bold hook on the very first frame, the cat popping up beside a text caret by 0.5 s, then
// a new beat every 0.5-1.5 s on the 120 BPM music (beats every 0.5 s), each with a short caption, and
// a call-to-action end card.

import { SAMPLE_RATE } from "../../src/timeline.mjs";

export { SAMPLE_RATE };
export const WIDTH = 1080;
export const HEIGHT = 1920;
export const DURATION = 15;
export const BEAT = 0.5;

// Where platform UI sits on phone feeds; every caption and key visual stays inside this box (px).
export const SAFE = { left: 60, right: WIDTH - 140, top: 160, bottom: HEIGHT - 420 };
// The column everything is centred on: the middle of the safe zone.
export const COLUMN = (SAFE.left + SAFE.right) / 2;

// The scenes, back to back, each starting on a beat or half beat.
export const SCENES = [
  { id: "hook", start: 0, end: 1 },
  { id: "left", start: 1, end: 2 },
  { id: "space", start: 2, end: 2.75 },
  { id: "right", start: 2.75, end: 3.75 },
  { id: "fast", start: 3.75, end: 5 },
  { id: "cats", start: 5, end: 8 },
  { id: "unlock", start: 8, end: 9.5 },
  { id: "wardrobe", start: 9.5, end: 11 },
  { id: "stats", start: 11, end: 12.5 },
  { id: "end", start: 12.5, end: DURATION },
];
export const TYPING_SCENES = new Set(["hook", "left", "space", "right", "fast"]);

// The hook, on screen from frame 0.
export const HOOK = { kicker: "POV:", headline: "a tiny cat types along with you" };

// One caption per scene ("→" is drawn as an arrow). The end card has its own words.
export const CAPTIONS = {
  left: "Left keys → left paw",
  space: "Space → both paws",
  right: "Right keys → right paw",
  fast: "Type fast → it gets excited",
  cats: "Pick from 6 cats",
  unlock: "Unlock outfits as you type",
  wardrobe: "Dress it up in the Wardrobe",
  stats: "See your typing stats",
};

export const END = { title: "Cat Type", line: "Get it for Windows, Mac & Linux", url: "fungusta.github.io/cat-type" };

// What the cat types into the text box: a left-hand word, a space, a right-hand word, then a fast run.
export const TYPING = [
  { text: "sweet", start: 1.08, step: 0.15, scene: "type" },
  { text: " ", start: 2.0, step: 0, scene: "type" },
  { text: "pumpkin", start: 2.82, step: 0.13, scene: "type" },
  { text: " is typing so fast", start: 3.8, step: 0.065, scene: "fast" },
];
export const TYPED_TEXT = TYPING.map((run) => run.text).join("");

// Keyboard halves, copied from cat_type.py (LEFT_/RIGHT_PORTABLE_CHARACTERS).
export const LEFT_CHARACTERS = new Set("`~12345!@#$%qwertasdfgzxcvb");
export const RIGHT_CHARACTERS = new Set("67890-=_+^&*()yuiop[]{}\\|hjkl:;'\"nm,./<>?");

/** Which paw a character taps: "left", "right" or "both" (space). Throws on a character with no side. */
export function pawFor(char) {
  const lower = char.toLowerCase();
  if (char === " ") return "both";
  if (LEFT_CHARACTERS.has(lower)) return "left";
  if (RIGHT_CHARACTERS.has(lower)) return "right";
  throw new Error(`no paw for "${char}"`);
}

// While the counter climbs and the stats fill, the cat keeps typing, paws in turn.
export const BUSY_KEYS = [
  { start: 8.06, step: 0.125, last: 9.44, scene: "busy" },
  { start: 11.06, step: 0.125, last: 12.44, scene: "busy" },
];

// The six cats, with the coat the app gives each name, in the order they swap in on the beat.
export const CATS = [
  { name: "Donut", look: "ginger", t: 5 },
  { name: "Peanut", look: "charcoal", t: 5.5 },
  { name: "Leo", look: "brown-tabby", t: 6 },
  { name: "Maru", look: "white", t: 6.5 },
  { name: "Allie", look: "black-white", t: 7 },
  { name: "Mushroom", look: "gray", t: 7.5 },
];

// Milestone unlocks (ids and keystroke targets as in cat_accessories.py).
export const UNLOCKS = [
  { t: 8.5, id: "round-glasses", name: "Round glasses", target: 1000 },
  { t: 9, id: "beanie", name: "Beanie", target: 10000 },
];
// The keystroke counter: [time, value] points, eased between.
export const COUNTER_POINTS = [[8, 0], [8.5, 1000], [9, 10000], [9.5, 10480]];

// Wardrobe picks, one per beat; the fourth tile stays unpicked.
export const WARDROBE = [
  { t: 9.5, id: "crown", slot: "hat" },
  { t: 10, id: "dragon-wings", slot: "back" },
  { t: 10.5, id: "bow-tie", slot: "neck" },
];
export const WARDROBE_TILES = ["crown", "dragon-wings", "bow-tie", "party-hat"];

// Every look the big cat wears.
export const LOOKS = {
  gray: { cat: "gray", outfit: {} },
  ginger: { cat: "ginger", outfit: {} },
  charcoal: { cat: "charcoal", outfit: {} },
  "brown-tabby": { cat: "brown-tabby", outfit: {} },
  white: { cat: "white", outfit: {} },
  "black-white": { cat: "black-white", outfit: {} },
  glasses: { cat: "gray", outfit: { glasses: "round-glasses" } },
  beanie: { cat: "gray", outfit: { glasses: "round-glasses", hat: "beanie" } },
  crown: { cat: "gray", outfit: { glasses: "round-glasses", hat: "crown" } },
  wings: { cat: "gray", outfit: { glasses: "round-glasses", hat: "crown", back: "dragon-wings" } },
  dressed: { cat: "gray", outfit: { glasses: "round-glasses", hat: "crown", back: "dragon-wings", neck: "bow-tie" } },
};
export const LOOK_CHANGES = [
  { t: 0, look: "gray" },
  ...CATS.map(({ t, look }) => ({ t, look })),
  { t: UNLOCKS[0].t, look: "glasses" },
  { t: UNLOCKS[1].t, look: "beanie" },
  { t: WARDROBE[0].t, look: "crown" },
  { t: WARDROBE[1].t, look: "wings" },
  { t: WARDROBE[2].t, look: "dressed" },
];

// Typing stats card: the week's keystrokes (today last), climbing in from STATS_FROM to STATS_TO.
export const STATS = { label: "Keystrokes today", week: [3120, 4460, 2890, 5230, 3970, 2410, 4812], labels: ["M", "T", "W", "T", "F", "S", "S"] };
export const STATS_FROM = 11.1;
export const STATS_TO = 12.15;
export const BAR_START = 11.15;
export const BAR_STAGGER = 0.08;
export const BAR_GROW = 0.35;

// The open-mouth face: while typing fast, after each unlock, and as the end card lands.
export const EXCITED = [[3.95, 5], [8.5, 8.95], [9, 9.45], [12.55, 13.4]];

// The cat pops up beside the caret (rise to land), and the end card's beats.
export const ARRIVE = { rise: 0.3, land: 0.5 };
export const END_BEATS = { cat: 12.5, title: 12.75, line: 13, url: 13.25, row: 13.5, stagger: 0.07, hop: 14 };
// Burst lines fire as the cat lands, on the two-paw space stomp, on each unlock and on the end card.
export const BURSTS = [ARRIVE.land, 2, UNLOCKS[0].t, UNLOCKS[1].t, END_BEATS.cat];

// Paw tap shape, as in the app's 0.16 s tap frame.
const PAW_HOLD = 0.08;
const PAW_RELEASE = 0.16;
const BEANS_HIDE_DEPTH = 0.5;
const CARET_BLINK = 0.5;

const byTime = (a, b) => a.t - b.t;
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const easeOut = (x) => 1 - (1 - x) ** 3;

/** The typed keys as presses { t, paw, char, scene }. */
export function typedKeys() {
  return TYPING.flatMap((run) => [...run.text].map((char, i) => ({ t: round(run.start + run.step * i), paw: pawFor(char), char, scene: run.scene })));
}

/** Every paw press in time order: typed keys, busy typing, and a two-paw stomp on each cat or outfit swap. */
export function presses() {
  const busy = BUSY_KEYS.flatMap(({ start, step, last, scene }) => {
    const keys = [];
    for (let k = 0; start + step * k <= last + 1e-9; k++) keys.push({ t: round(start + step * k), paw: k % 2 ? "right" : "left", char: null, scene });
    return keys;
  });
  const stomps = [...CATS.slice(1), ...WARDROBE].map(({ t }) => ({ t, paw: "both", char: null, scene: "stomp" }));
  return [...typedKeys(), ...busy, ...stomps].sort(byTime);
}

function round(x) {
  return Math.round(x * 1e6) / 1e6;
}

/** How far down a paw is (0 up, 1 down) `press` seconds ago. */
function pawDepth(press, t) {
  if (!press) return 0;
  const age = t - press.t;
  if (age < PAW_HOLD) return 1;
  if (age < PAW_RELEASE) return (PAW_RELEASE - age) / (PAW_RELEASE - PAW_HOLD);
  return 0;
}

/** The scene whose [start, end) holds t (the last scene from its end on). */
export function sceneAt(t) {
  return (SCENES.find((scene) => t >= scene.start && t < scene.end) ?? SCENES.at(-1)).id;
}

/** Piecewise value from [time, value] points with an ease-out between each pair, held before and after. */
export function counterAt(t) {
  const points = COUNTER_POINTS;
  if (t <= points[0][0]) return points[0][1];
  for (let i = 1; i < points.length; i++) {
    const [t1, v1] = points[i];
    const [t0, v0] = points[i - 1];
    if (t <= t1) return Math.round(v0 + (v1 - v0) * easeOut((t - t0) / (t1 - t0)));
  }
  return points.at(-1)[1];
}

/** 0 before `from`, 1 after `to`, eased between. */
function ramp(t, from, to) {
  return easeOut(clamp01((t - from) / (to - from)));
}

/**
 * Where the cat sits along x while it types: it glides (ease-out over `glide` s) towards each new
 * target from wherever it was when the target changed. steps: [{ t, x }] in time order.
 */
export function followX(t, x0, steps, glide = 0.18) {
  let from = x0;
  let to = x0;
  let since = Infinity;
  for (let i = 0; i < steps.length && steps[i].t <= t; i++) {
    const step = steps[i];
    // Where the cat is at this step's start: the glide towards the previous target so far.
    from = from + (to - from) * easeOut(clamp01((step.t - (steps[i - 1]?.t ?? -Infinity)) / glide));
    to = step.x;
    since = t - step.t;
  }
  return since === Infinity ? x0 : from + (to - from) * easeOut(clamp01(since / glide));
}

/** Everything the page shows at time t that is a pure function of t. */
export function frameState(t) {
  const scene = sceneAt(t);
  const past = presses().filter((press) => press.t <= t);
  const latestOn = (side) => past.findLast((press) => press.paw === side || press.paw === "both");
  const typed = past.filter((press) => press.char !== null);
  const lastTyped = typed.at(-1);
  const keysDown = {};
  for (const press of typed) {
    const depth = pawDepth(press, t);
    if (depth > 0) keysDown[press.char] = depth;
  }
  const pawLeft = pawDepth(latestOn("left"), t);
  const pawRight = pawDepth(latestOn("right"), t);
  const typingRecently = lastTyped && t - lastTyped.t < CARET_BLINK;
  const unlock = UNLOCKS.findLast((u) => u.t <= t) ?? null;
  const picked = WARDROBE.filter((w) => w.t <= t).map((w) => w.id);
  return {
    scene,
    caption: CAPTIONS[scene] ?? null,
    typedChars: typed.length,
    caretOn: typingRecently || Math.floor(t / CARET_BLINK) % 2 === 0,
    keysDown,
    pawLeft,
    pawRight,
    beansLeft: pawLeft <= BEANS_HIDE_DEPTH,
    beansRight: pawRight <= BEANS_HIDE_DEPTH,
    excited: EXCITED.some(([from, to]) => t >= from && t < to),
    look: LOOK_CHANGES.findLast((change) => change.t <= t).look,
    catVisible: t >= ARRIVE.rise,
    catName: scene === "cats" ? CATS.findLast((c) => c.t <= t).name : null,
    counter: counterAt(t),
    unlock: unlock && { id: unlock.id, name: unlock.name },
    picked,
    statsToday: Math.round(STATS.week.at(-1) * ramp(t, STATS_FROM, STATS_TO)),
    bars: STATS.week.map((value, i) => ramp(t, BAR_START + BAR_STAGGER * i, BAR_START + BAR_STAGGER * i + BAR_GROW) * (value / Math.max(...STATS.week))),
  };
}

/** Seconds since the latest burst (negative before the first), for burstSince in src/timeline.mjs. */
export function burstAge(t) {
  const fired = BURSTS.findLast((at) => at <= t) ?? BURSTS[0];
  return t - fired;
}

/** Times at which the picture visibly changes beat (scene, caption, look, unlock, pick). */
export function changeTimes() {
  return [...new Set([...SCENES.map((s) => s.start), ...LOOK_CHANGES.map((c) => c.t), ...UNLOCKS.map((u) => u.t), ...WARDROBE.map((w) => w.t), ...TYPING.map((r) => r.start)])].sort((a, b) => a - b);
}

// Key click files (advert/sfx/key-1..6.wav), taken in turn, and how loud each kind of press is.
export const KEY_SOUNDS = ["key-1", "key-2", "key-3", "key-4", "key-5", "key-6"];
export const KEY_GAIN = { type: 1, fast: 0.8, busy: 0.42 };

/** Sound cues ({ t, sound, gain }) in the form effectSounds (src/effects.mjs) takes. */
export function soundCues() {
  let next = 0;
  const keys = presses().filter((press) => press.scene !== "stomp").map((press) => {
    const gain = KEY_GAIN[press.scene];
    if (press.char === " ") return { t: press.t, sound: "space", gain };
    return { t: press.t, sound: KEY_SOUNDS[next++ % KEY_SOUNDS.length], gain };
  });
  return [
    { t: ARRIVE.land, sound: "pop", gain: 1 },
    ...keys,
    ...[...CATS, ...WARDROBE].map(({ t }) => ({ t, sound: "swap", gain: 0.9 })),
    ...UNLOCKS.map(({ t }) => ({ t, sound: "chime", gain: 1.2 })),
    ...STATS.week.map((_, i) => ({ t: BAR_START + BAR_STAGGER * i, sound: "tick", gain: 0.8 })),
    { t: END_BEATS.cat, sound: "whoosh", gain: 0.8 },
    { t: END_BEATS.cat, sound: "pop", gain: 1 },
  ].sort(byTime);
}

/** Every accessory id the video shows. */
export function accessoryIds() {
  return [...new Set([...Object.values(LOOKS).flatMap((look) => Object.values(look.outfit)), ...UNLOCKS.map((u) => u.id), ...WARDROBE_TILES])];
}
