// The advert's timeline: what is on screen and what sounds at time t.
// Pure data and pure functions only: no imports, no DOM, no Node APIs, no state.
// Edit the constants below to change words, outfits and timings.

export const FPS = 60;
export const WIDTH = 1920;
export const HEIGHT = 1080;
export const DURATION = 27;
export const SAMPLE_RATE = 48000;

export const SCENES = {
  arrive: [0, 2],
  type: [2, 7],
  cardCustomise: [7, 8],
  customise: [8, 13],
  cardUnlock: [13, 14],
  unlock: [14, 18],
  cardTrack: [18, 19],
  track: [19, 23],
  end: [23, 27],
};

// The advert comes in two cuts. Each keeps stretches of the full advert ([from, to) in full-advert
// seconds) and plays them back to back. "short" leaves out the "Track your productivity." card and
// the stats scene, so the end card follows the unlocks straight away. Everything else in this file
// is in full-advert time; fullTime and cutTime convert.
export const CUTS = {
  full: { keep: [[0, 27]] },
  short: { keep: [[0, 18], [23, 27]] },
};

export const CARDS = [
  { id: "card-customise", text: "Customise it.", start: 7, duration: 1 },
  { id: "card-unlock", text: "Unlock new outfits.", start: 13, duration: 1 },
  { id: "card-track", text: "Track your productivity.", start: 18, duration: 1 },
];

export const TYPED_TEXT = "Type with a friend.";

// The "Customise it." scene runs through these looks in order, slow to fast (see CUSTOMISE_PACE).
// Each is a cat colour and an outfit; no two cats in a row share a colour.
const CUSTOMISE_LOOKS = {
  cowboy: { cat: "ginger", outfit: { hat: "cowboy-hat" } },
  scholar: { cat: "black-white", outfit: { glasses: "round-glasses", neck: "bow-tie" } },
  wizard: { cat: "brown-tabby", outfit: { hat: "wizard-hat" } },
  cool: { cat: "charcoal", outfit: { glasses: "sunglasses", neck: "red-bandana" } },
  island: { cat: "white", outfit: { neck: "flower-lei", ears: "daisy-clip" } },
  chef: { cat: "gray", outfit: { hat: "chef-hat" } },
  dj: { cat: "ginger", outfit: { ears: "headphones", glasses: "heart-glasses" } },
  frog: { cat: "brown-tabby", outfit: { hat: "frog-hat" } },
  sailor: { cat: "black-white", outfit: { hat: "sailor-hat", neck: "bell-collar" } },
  hero: { cat: "charcoal", outfit: { back: "superhero-cape", glasses: "aviator-goggles" } },
  angler: { cat: "white", outfit: { hat: "fishing-hat", neck: "fish-necklace" } },
  dapper: { cat: "gray", outfit: { neck: "tuxedo", glasses: "pixel-glasses" } },
  laurel: { cat: "ginger", outfit: { hat: "laurel-wreath", neck: "suit-and-tie" } },
  partyStar: { cat: "brown-tabby", outfit: { hat: "party-hat", glasses: "star-glasses" } },
  golden: { cat: "charcoal", outfit: { back: "golden-wings", ears: "leaf-sprout" } },
  royal: { cat: "gray", outfit: { hat: "crown", back: "royal-cape" } },
};

export const LOOKS = {
  plain: { cat: "gray", outfit: {} },
  ...CUSTOMISE_LOOKS,
  party: { cat: "gray", outfit: { hat: "party-hat" } },
  crown: { cat: "gray", outfit: { hat: "crown" } },
  crownWings: { cat: "gray", outfit: { hat: "crown", back: "dragon-wings" } },
  brand: { cat: "gray", outfit: { hat: "beanie", neck: "bow-tie" } },
};

// Customise pace: the first change at `first`, the last at `last`, and each gap `ratio` times the
// one before, so the looks start slow and speed up exponentially.
const CUSTOMISE_PACE = { first: 8.6, last: 12.6, ratio: 0.84 };

function customiseChanges() {
  const keys = Object.keys(CUSTOMISE_LOOKS);
  const { first, last, ratio } = CUSTOMISE_PACE;
  const gaps = keys.length - 1;
  const firstGap = ((last - first) * (1 - ratio)) / (1 - ratio ** gaps);
  return keys.map((look, i) => ({ t: first + (firstGap * (1 - ratio ** i)) / (1 - ratio), look }));
}

export const LOOK_CHANGES = [
  { t: 0, look: "plain" },
  ...customiseChanges(),
  { t: 13, look: "plain" },
  { t: 15.0, look: "party" },
  { t: 16.2, look: "crown" },
  { t: 17.4, look: "crownWings" },
  { t: 23, look: "brand" },
];

export const UNLOCKS = [
  { t: 15.0, id: "party-hat", name: "Party hat", target: 50000 },
  { t: 16.2, id: "crown", name: "Crown", target: 100000 },
  { t: 17.4, id: "dragon-wings", name: "Dragon wings", target: 500000 },
];

const WEEK = [1180, 1620, 940, 1850, 1410, 2060, 1440];
// today and last7 follow from the bars, so they cannot disagree with them.
export const STATS = {
  week: WEEK,
  labels: ["M", "T", "W", "T", "F", "S", "Today"],
  today: WEEK.at(-1),
  last7: WEEK.reduce((sum, value) => sum + value, 0),
  allTime: 510500,
};

export const END = { title: "Cat Type", line: "Get it for Windows or Mac", url: "fungusta.github.io/cat-type" };

// Picture beats that also carry a sound (s). stage.js tweens on them and SCENE_CUES places the sound on them.
// The cat's arrival in the opening shot: it springs up stretched (rise), overshoots (peak), lands
// squashed with the pop sound (land), wobbles back to its normal shape (rest), blinks (blink) and
// smiles hello with its excited mouth from smile until smileEnd. All before typing starts.
export const ARRIVE_BEATS = { rise: 0.9, peak: 1.08, land: 1.18, rest: 1.5, blink: 1.55, smile: 1.65, smileEnd: 2.05 };
// The end scene: the cat pops in, the words follow, the cat hops with a heart.
// After typing, so the finished line never just sits there: the cat presses Enter with a two-paw
// stomp, a squash, the landing's burst lines and a soft pop (enter), smiles proudly with its excited
// mouth (smile to smileEnd), then blinks once (blink) before the "Customise it." card.
export const ENTER_BEATS = { enter: 4.8, smile: 5.15, smileEnd: 6.0, blink: 6.35 };
export const END_BEATS = { cat: 23.1, title: 23.4, line: 23.9, url: 24.3, hop: 25.0 };

// Burst lines as the cat lands (and again as it presses Enter, ENTER_BEATS), in the motion-graphics "line burst" style: two mirrored groups of
// three short strokes above the head. Each line draws on outward from `from` (its head races out),
// then its tail chases after it until the line vanishes at `to`; the middle line of each group
// leads by `lead`. Lines thin from `width[0]` to `width[1]` as they trail out. A sparkle dot pops
// above the head. Angles in degrees (0 = right, negative = up); distances in px from the centre.
const BURST = {
  angles: [-165, -140, -115, -65, -40, -15],
  lead: [0.03, 0, 0.03, 0.03, 0, 0.03],
  from: 330,
  to: 460,
  drawOn: 0.16,
  trailDelay: 0.07,
  trailOut: 0.2,
  width: [15, 6],
  dot: { angle: -90, radius: 405, size: 15, start: 0.04, life: 0.3 },
};

// Keyboard halves, copied from cat_type.py (LEFT_/RIGHT_PORTABLE_CHARACTERS).
const LEFT_CHARACTERS = new Set("`~12345!@#$%qwertasdfgzxcvb");
const RIGHT_CHARACTERS = new Set("67890-=_+^&*()yuiop[]{}\\|hjkl:;'\"nm,./<>?");

// Paw tap shape, as in the app's 0.16 s tap frame.
const PAW_HOLD = 0.08;
const PAW_RELEASE = 0.16;
// A paw's toe beans are hidden while it is pressed further down than this (0 = up, 1 = fully down).
const BEANS_HIDE_DEPTH = 0.5;

// The cat's face is excited (open mouth) only for its hello smile, ARRIVE_BEATS.smile to smileEnd.
// Typing never changes the face: brief flashes on each key read as flicker in video.

// Typing schedules.
const TYPE_START = 2.3;
const TYPE_SPAN = 2.0;
// Like a person finding their rhythm: the first gap between letters is `first` seconds, and each
// gap closes in on a steady pace by `ratio`, so most of the speed-up lands in the first word. The
// steady pace follows from TYPE_SPAN; the gentle-typing rule keeps it from becoming a fast run.
const TYPE_PACE = { first: 0.19, ratio: 0.75 };
const UNLOCK_KEYS = { start: 14.2, step: 0.125, last: 17.6 };
const TRACK_KEYS = { start: 19.3, step: 0.2, last: 22.6 };

// Counter: straight lines from 0 at the start of the unlock scene through each unlock's target.
const COUNTER_POINTS = [[SCENES.unlock[0], 0], ...UNLOCKS.map((unlock) => [unlock.t, unlock.target])];

// Stats and bars.
const STATS_FROM = 19.4;
const STATS_TO = 21.8;
const BAR_START = 19.6;
const BAR_STAGGER = 0.3;
const BAR_GROW = 0.35;

// Sounds.
const KEY_SOUNDS = 6;
const KEY_GAIN = { type: 0.55, enter: 0.55, unlock: 0.35, track: 0.22 };
const [CUSTOMISE_FROM, CUSTOMISE_TO] = SCENES.customise;
const SCENE_CUES = [
  { sound: "pop", gain: 0.9, times: [ARRIVE_BEATS.land, END_BEATS.cat] },
  { sound: "pop", gain: 0.5, times: [ENTER_BEATS.enter] },
  { sound: "whoosh", gain: 0.7, times: CARDS.map((card) => card.start) },
  { sound: "swap", gain: 0.8, times: LOOK_CHANGES.filter((change) => change.t > CUSTOMISE_FROM && change.t < CUSTOMISE_TO).map((change) => change.t) },
  { sound: "chime", gain: 0.8, times: UNLOCKS.map((unlock) => unlock.t) },
  { sound: "tick", gain: 0.5, times: STATS.week.map((_, i) => BAR_START + BAR_STAGGER * i) },
];

const clamp01 = (x) => Math.min(1, Math.max(0, x));
const ramp = (t, from, to) => clamp01((t - from) / (to - from));
const byTime = (a, b) => a.t - b.t;
const opposite = (paw) => (paw === "left" ? "right" : "left");

function pawDepth(press, t) {
  if (!press) return 0;
  const age = t - press.t;
  if (age < PAW_HOLD) return 1;
  if (age < PAW_RELEASE) return (PAW_RELEASE - age) / (PAW_RELEASE - PAW_HOLD);
  return 0;
}

function evenKeys({ start, step, last }, scene) {
  const keys = [];
  for (let k = 0; start + step * k <= last; k++) {
    keys.push({ t: start + step * k, paw: k % 2 === 0 ? "left" : "right", scene });
  }
  return keys;
}

// Gaps between typed letters: gap i is steady + (first - steady) * ratio^i, with `steady` chosen so
// the gaps add up to exactly TYPE_SPAN.
function typedGaps() {
  const { first, ratio } = TYPE_PACE;
  const count = TYPED_TEXT.length - 1;
  const decay = (1 - ratio ** count) / (1 - ratio);
  const steady = (TYPE_SPAN - first * decay) / (count - decay);
  return Array.from({ length: count }, (_, i) => steady + (first - steady) * ratio ** i);
}

function typedKeys() {
  const gaps = typedGaps();
  const keys = [];
  let previous = null;
  let t = TYPE_START;
  for (let i = 0; i < TYPED_TEXT.length; i++) {
    if (i > 0) t += gaps[i - 1];
    const char = TYPED_TEXT[i];
    let paw = pawFor(char);
    // "alternate" flips the previous paw; with no previous one-sided paw it starts left.
    if (paw === "alternate") paw = previous === "left" || previous === "right" ? opposite(previous) : "left";
    keys.push({ t, paw, scene: "type", char });
    previous = paw;
  }
  return keys;
}

function counterAt(t) {
  const [first] = COUNTER_POINTS;
  const final = COUNTER_POINTS.at(-1);
  if (t < first[0]) return 0;
  if (t >= final[0]) return final[1];
  for (let i = 0; i < COUNTER_POINTS.length - 1; i++) {
    const [t0, v0] = COUNTER_POINTS[i];
    const [t1, v1] = COUNTER_POINTS[i + 1];
    if (t < t1) return Math.floor(v0 + ((t - t0) / (t1 - t0)) * (v1 - v0));
  }
  return final[1];
}

export function pawFor(char) {
  if (char === " ") return "both";
  const key = char.toLowerCase();
  if (LEFT_CHARACTERS.has(key)) return "left";
  if (RIGHT_CHARACTERS.has(key)) return "right";
  return "alternate";
}

export function presses() {
  const enter = { t: ENTER_BEATS.enter, paw: "both", scene: "enter" };
  return [...typedKeys(), enter, ...evenKeys(UNLOCK_KEYS, "unlock"), ...evenKeys(TRACK_KEYS, "track")].sort(byTime);
}

/**
 * The burst lines and sparkle dot at time t, in polar form round the burst centre. Each line has
 * its angle, the distances of its tail and head, and its width; showing is false outside the burst.
 */
export function burstAt(t) {
  // The burst fires as the cat lands and again as it presses Enter; each one is over well before the next.
  const fired = [ARRIVE_BEATS.land, ENTER_BEATS.enter].findLast((start) => start <= t) ?? ARRIVE_BEATS.land;
  return burstSince(t - fired);
}

/** The burst `since` seconds after it fires (negative: not yet), in the same form as burstAt. */
export function burstSince(since) {
  const easeOut = (x) => 1 - (1 - x) ** 3;
  const easeInOut = (x) => (x < 0.5 ? 2 * x * x : 1 - (-2 * x + 2) ** 2 / 2);
  const span = BURST.to - BURST.from;
  const lines = BURST.angles.map((angle, i) => {
    const local = since - BURST.lead[i];
    const head = easeOut(clamp01(local / BURST.drawOn));
    const tail = easeInOut(clamp01((local - BURST.trailDelay) / BURST.trailOut));
    const [thick, thin] = BURST.width;
    return { angle, tail: BURST.from + span * tail, head: BURST.from + span * head, width: thick + (thin - thick) * tail };
  });
  const { dot } = BURST;
  const dotLife = (since - dot.start) / dot.life;
  const size = dotLife > 0 && dotLife < 1 ? dot.size * Math.sin(Math.PI * dotLife) : 0;
  const showing = lines.some((line) => line.head - line.tail > 0.5) || size > 0;
  return { showing, lines, dot: { angle: dot.angle, radius: dot.radius, size } };
}

export function frameState(t) {
  const past = presses().filter((press) => press.t <= t);
  const latestOn = (side) => past.findLast((press) => press.paw === side || press.paw === "both");

  const smiling = (t >= ARRIVE_BEATS.smile && t < ARRIVE_BEATS.smileEnd) || (t >= ENTER_BEATS.smile && t < ENTER_BEATS.smileEnd);

  const look = LOOK_CHANGES.findLast((change) => change.t <= t).look;
  const grow = ramp(t, STATS_FROM, STATS_TO);
  const tallest = Math.max(...STATS.week);

  return {
    look,
    pawLeft: pawDepth(latestOn("left"), t),
    pawRight: pawDepth(latestOn("right"), t),
    beansLeft: pawDepth(latestOn("left"), t) <= BEANS_HIDE_DEPTH,
    beansRight: pawDepth(latestOn("right"), t) <= BEANS_HIDE_DEPTH,
    excited: smiling,
    typedChars: past.filter((press) => press.scene === "type").length,
    counter: counterAt(t),
    unlocked: UNLOCKS.filter((unlock) => t >= unlock.t).map((unlock) => unlock.id),
    stats: {
      today: Math.round(STATS.today * grow),
      last7: Math.round(STATS.last7 * grow),
      allTime: Math.round(STATS.allTime * grow),
    },
    bars: STATS.week.map((value, i) => {
      const start = BAR_START + BAR_STAGGER * i;
      return ramp(t, start, start + BAR_GROW) * (value / tallest);
    }),
  };
}

function keptStretches(cut) {
  const stretches = CUTS[cut]?.keep;
  if (!stretches) throw new Error(`unknown cut "${cut}"`);
  return stretches;
}

/** How long a cut runs (s). */
export function cutDuration(cut) {
  return keptStretches(cut).reduce((sum, [from, to]) => sum + to - from, 0);
}

/** The full-advert time shown at time t of a cut. */
export function fullTime(cut, t) {
  let start = 0;
  const stretches = keptStretches(cut);
  for (const [i, [from, to]] of stretches.entries()) {
    const end = start + to - from;
    if (t < end || i === stretches.length - 1) return from + t - start;
    start = end;
  }
}

/** The time in a cut at which full-advert time t is shown, or null when the cut leaves t out. */
export function cutTime(cut, t) {
  let start = 0;
  const stretches = keptStretches(cut);
  for (const [i, [from, to]] of stretches.entries()) {
    if (t >= from && (t < to || (i === stretches.length - 1 && t === to))) return start + t - from;
    start += to - from;
  }
  return null;
}

/** The word cards a cut shows, each with its start moved to cut time. */
export function cardsIn(cut) {
  return CARDS.filter((card) => cutTime(cut, card.start) !== null).map((card) => ({ ...card, start: cutTime(cut, card.start) }));
}

/** Every sound cue of a cut, in cut time: cues the cut leaves out are dropped. */
export function soundCues(cut = "full") {
  return fullSoundCues()
    .filter((cue) => cutTime(cut, cue.t) !== null)
    .map((cue) => ({ ...cue, t: cutTime(cut, cue.t) }));
}

function fullSoundCues() {
  const sceneIndex = { type: 0, enter: 0, unlock: 0, track: 0 };
  const keyCues = presses().map((press) => {
    const index = sceneIndex[press.scene]++;
    const sound = press.paw === "both" ? "space" : `key-${(index % KEY_SOUNDS) + 1}`;
    return { t: press.t, sound, gain: KEY_GAIN[press.scene] };
  });
  const beatCues = SCENE_CUES.flatMap(({ sound, gain, times }) => times.map((t) => ({ t, sound, gain })));
  return [...keyCues, ...beatCues].sort(byTime);
}
