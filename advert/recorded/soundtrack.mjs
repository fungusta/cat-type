// The screen-recorded ad's soundtrack: a key click at every logged keystroke (moved to ad time by
// make_ad.py), a pop as the cat appears and at the end card, and the music under them.
// Usage: node recorded/soundtrack.mjs <plan.json> <out.wav>
import { readFile, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { encodeWav, mixCues, parseWav, peakTo, soften } from "../src/mix.mjs";
import { effectSounds, room } from "../src/effects.mjs";
import { recordedMusic, workdayMusic } from "../src/music.mjs";
import { SAMPLE_RATE } from "../src/timeline.mjs";

const advertDir = join(dirname(fileURLToPath(import.meta.url)), "..");
const KEY_NAMES = ["key-1", "key-2", "key-3", "key-4", "key-5", "key-6"];
// The same treatment build.mjs gives the recorded key sounds.
const KEY_SOFTENING = { cutoffHz: 1600, attackMs: 6 };
const KEY_PEAK = 0.8;
const KEY_GAIN = 0.75;

const [planPath, outPath] = process.argv.slice(2);
const plan = JSON.parse(await readFile(planPath, "utf8"));

const keys = {};
for (const name of [...KEY_NAMES, "space"]) {
  const file = join(advertDir, "sfx", `${name}.wav`);
  keys[name] = peakTo(soften(parseWav(await readFile(file), file), { sampleRate: SAMPLE_RATE, ...KEY_SOFTENING }), KEY_PEAK);
}
const cues = [
  ...plan.keys.map(({ t, key }, i) => ({ t, sound: key === " " || key === "\n" ? "space" : KEY_NAMES[i % KEY_NAMES.length], gain: KEY_GAIN })),
  ...plan.pops.map((t) => ({ t, sound: "pop", gain: 0.5 })),
];
const options = { sampleRate: SAMPLE_RATE, duration: plan.duration };
const { cues: placed, sounds } = effectSounds(cues, keys);
const effects = room(mixCues(placed, sounds, options));
const makeMusic = plan.music === "workday" ? workdayMusic : recordedMusic;
const music = makeMusic({ duration: plan.duration, end: plan.end, hop: plan.hop });
await writeFile(outPath, encodeWav(mixCues([{ t: 0, sound: "effects", gain: 1 }, { t: 0, sound: "music", gain: 1 }], { effects, music }, options), SAMPLE_RATE));
console.log("wrote", outPath);
