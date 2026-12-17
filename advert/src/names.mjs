// The names video's timeline: "Type with <name>." under a big cat, where the name and the cat's coat
// swap together on the beat (nothing is typed), then an end card with all six cats in a row.
// Pure data and pure functions only, like timeline.mjs. Times are in seconds.

// The cats in the order they appear, each with the coat the app's cat picker gives that name
// (CAT_STYLE_NAMES in settings_window.py).
export const NAMES = [
  { name: "Donut", cat: "ginger" },
  { name: "Mushroom", cat: "gray" },
  { name: "Peanut", cat: "charcoal" },
  { name: "Allie", cat: "black-white" },
  { name: "Leo", cat: "brown-tabby" },
  { name: "Maru", cat: "white" },
];

// The words before the name; the name follows with a full stop.
export const NAMES_LINE = "Type with";

// The music (music.mjs) is 120 BPM with beats 0.16 s after each half second. Donut springs up from
// `rise` and lands on the first downbeat with the line; each later cat swaps in one second (two
// beats) after the one before. After Maru's turn the end card arrives on a downbeat (`end`): the
// six cats pop into a row one after another `stagger` apart, the words follow, and on the next
// downbeat (`hop`) the row hops in a wave.
const FIRST = 1.16;
const TURN = 1;
export const NAMES_BEATS = {
  rise: 0.9,
  swaps: NAMES.map((_, i) => FIRST + TURN * i),
  end: FIRST + TURN * NAMES.length,
  stagger: 0.08,
  title: FIRST + TURN * NAMES.length + 0.5,
  line: FIRST + TURN * NAMES.length + 0.9,
  url: FIRST + TURN * NAMES.length + 1.25,
  hop: FIRST + TURN * NAMES.length + 2,
  // Each cat in the row hops this long after the one to its left.
  wave: 0.09,
};
export const NAMES_DURATION = 11;

export const NAMES_END = { title: "Cat Type", line: "Get it for Windows or Mac", url: "fungusta.github.io/cat-type" };

/** What the names video shows at time t: which cat (index into NAMES, or null) and whether the end card is up. */
export function namesFrame(t) {
  const { swaps, end } = NAMES_BEATS;
  const endCard = t >= end;
  const index = endCard ? null : swaps.findLastIndex((at) => at <= t);
  const shown = index === null || index < 0 ? null : index;
  return {
    index: shown,
    name: shown === null ? null : NAMES[shown].name,
    cat: shown === null ? null : NAMES[shown].cat,
    // The big cat is drawn from its rise; it shows Donut until the first swap lands.
    riseCat: !endCard && t >= NAMES_BEATS.rise ? NAMES[shown ?? 0].cat : null,
    endCard,
  };
}

/** The names video's sound cues ({ t, sound, gain }), in the form effectSounds (effects.mjs) takes. */
export function namesSoundCues() {
  const { swaps, end } = NAMES_BEATS;
  return [
    { t: swaps[0], sound: "pop", gain: 0.9 },
    ...swaps.slice(1).map((t) => ({ t, sound: "swap", gain: 0.8 })),
    { t: end, sound: "pop", gain: 0.9 },
  ];
}
