// Builds the "Late-night shift" advert into a self-contained HyperFrames project in
// advert/concepts/latenight/build/: page, styles, bundled script, GSAP, fonts, the cat and accessory
// artwork, and the soundtrack WAV (key clicks, pops and chime in a room, with the music under them).
// Run from advert/: node concepts/latenight/build.mjs

import { existsSync, readFileSync } from "node:fs";
import { copyFile, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";
import { encodeWav, mixCues, parseWav, peakTo, soften } from "../../src/mix.mjs";
import { effectSounds, room } from "../../src/effects.mjs";
import { ACHIEVEMENT, DURATION, END_CARD, SAMPLE_RATE, soundCues } from "./latenight.mjs";
import { music } from "./music.mjs";

const here = fileURLToPath(new URL("./", import.meta.url));
const advertDir = resolve(here, "../..");
const repoRoot = resolve(advertDir, "..");
const modulesDir = join(advertDir, "node_modules");
const outDir = join(here, "build");
const FONTS = ["nunito-latin-700-normal.woff2", "nunito-latin-800-normal.woff2"];
const RECORDED = ["key-1", "key-2", "key-3", "key-4", "key-5", "key-6", "space"];
// Before the turn the clicks are muffled and heavy; after it, brighter (but still soft).
const SOFTENING = { night: { cutoffHz: 900, attackMs: 9 }, day: { cutoffHz: 1700, attackMs: 5 } };
const KEY_PEAK = 0.8;
// The finished soundtrack's loudest sample (about -2 dBFS), leaving headroom for the AAC encode.
const FINAL_PEAK = 0.78;
const ACCESSORY_CALL = /\bAccessory\(\s*"([^"]+)"\s*,\s*"[^"]*"\s*,\s*"([^"]+)"[^)]*\)/g;

/** Throws unless the accessory is in cat_accessories.py, is not hidden, and is worn in its own slot. */
export function assertAccessory(catalogText, id, slot) {
  for (const match of catalogText.matchAll(ACCESSORY_CALL)) {
    if (match[1] !== id) continue;
    if (/\bhidden\s*=\s*True\b/.test(match[0])) throw new Error(`accessory "${id}" is a secret one`);
    if (match[2] !== slot) throw new Error(`accessory "${id}" is a ${match[2]} accessory, not ${slot}`);
    return;
  }
  throw new Error(`accessory "${id}" is not in cat_accessories.py`);
}

async function soundtrack() {
  const keys = {};
  for (const name of RECORDED) {
    const file = join(advertDir, "sfx", `${name}.wav`);
    const samples = parseWav(await readFile(file), file);
    for (const [set, softening] of Object.entries(SOFTENING)) {
      keys[`${set}-${name}`] = peakTo(soften(samples, { sampleRate: SAMPLE_RATE, ...softening }), KEY_PEAK);
    }
  }
  const options = { sampleRate: SAMPLE_RATE, duration: DURATION };
  const all = soundCues();
  const { cues, sounds } = effectSounds(all, keys);
  // The lonely keys get a bigger, emptier room; everything warm shares the advert's small warm one.
  const night = room(mixCues(cues.filter((cue) => cue.sound.startsWith("night-")), sounds, options), { wet: 0.45, size: 0.88, damping: 0.2 });
  const day = room(mixCues(cues.filter((cue) => !cue.sound.startsWith("night-")), sounds, options));
  const mixed = mixCues(
    [{ t: 0, sound: "night", gain: 1 }, { t: 0, sound: "day", gain: 1 }, { t: 0, sound: "music", gain: 1 }],
    { night, day, music: music() },
    options,
  );
  const peak = mixed.reduce((max, value) => Math.max(max, Math.abs(value)), 0);
  return encodeWav(peak > FINAL_PEAK ? peakTo(mixed, FINAL_PEAK) : mixed, SAMPLE_RATE);
}

export async function build() {
  assertAccessory(readFileSync(join(repoRoot, "cat_accessories.py"), "utf8"), ACHIEVEMENT.id, ACHIEVEMENT.slot);
  const copies = [
    [join(here, "index.html"), "index.html"],
    [join(here, "latenight.css"), "latenight.css"],
    [join(modulesDir, "gsap/dist/gsap.min.js"), "js/gsap.min.js"],
    ...FONTS.map((font) => [join(modulesDir, "@fontsource/nunito/files", font), `fonts/${font}`]),
    [join(repoRoot, "assets/vector-cats", `${END_CARD.cat}.svg`), `assets/cats/${END_CARD.cat}.svg`],
    [join(repoRoot, "assets/accessories", `${ACHIEVEMENT.id}.svg`), `assets/accessories/${ACHIEVEMENT.id}.svg`],
  ];
  for (const [from] of copies) if (!existsSync(from)) throw new Error(`missing source file ${from}`);
  await rm(outDir, { recursive: true, force: true });
  for (const [from, to] of copies) {
    await mkdir(dirname(join(outDir, to)), { recursive: true });
    await copyFile(from, join(outDir, to));
  }
  await esbuild.build({ entryPoints: [join(here, "stage.js")], bundle: true, format: "iife", outfile: join(outDir, "js/latenight.js"), supported: { "template-literal": false }, logLevel: "warning" });
  await mkdir(join(outDir, "sfx"), { recursive: true });
  await writeFile(join(outDir, "sfx/soundtrack.wav"), await soundtrack());
  return outDir;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  console.log(await build());
}
