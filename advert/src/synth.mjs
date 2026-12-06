// Small building blocks shared by the music (src/music.mjs) and the sound effects (src/effects.mjs).

export const TAU = 2 * Math.PI;

/** A small seeded noise generator (mulberry32) giving values in -1..1, so every render is identical. */
export function noise(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return (((t ^ (t >>> 14)) >>> 0) / 4294967296) * 2 - 1;
  };
}

const NOTE_INDEX = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };

/** A note name such as "C5" -> its frequency in Hz (A4 = 440). */
export function hz(name) {
  const match = /^([A-G])(-?\d)$/.exec(name);
  if (!match) throw new Error(`bad note "${name}"`);
  return 440 * 2 ** ((12 * (Number(match[2]) + 1) + NOTE_INDEX[match[1]] - 69) / 12);
}

/** Attack-then-exponential-decay envelope at `time` seconds. */
export const env = (time, attack, decay) => Math.min(1, time / attack) * Math.exp(-Math.max(0, time - attack) / decay);
