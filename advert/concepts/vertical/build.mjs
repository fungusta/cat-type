// Assembles the vertical advert into a self-contained HyperFrames project in
// advert/concepts/vertical/build/: page, styles, bundled script, GSAP, fonts, the cat and accessory
// artwork it shows, and the soundtrack WAV (key clicks and effects through the room, music under them).
// Run from advert/: node concepts/vertical/build.mjs

import { existsSync, readFileSync } from "node:fs";
import { copyFile, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";
import { encodeWav, mixCues, parseWav, peakTo, soften } from "../../src/mix.mjs";
import { effectSounds, room } from "../../src/effects.mjs";
import { DURATION, LOOKS, SAMPLE_RATE, WARDROBE, accessoryIds, soundCues } from "./vertical.mjs";
import { music } from "./music.mjs";

const here = fileURLToPath(new URL("./", import.meta.url));
const advertDir = resolve(here, "../..");
const repoRoot = resolve(advertDir, "..");
const modulesDir = join(advertDir, "node_modules");
export const OUT_DIR = join(here, "build");
const RECORDED_SOUNDS = ["key-1", "key-2", "key-3", "key-4", "key-5", "key-6", "space"];
const KEY_SOFTENING = { cutoffHz: 1600, attackMs: 6 };
const KEY_PEAK = 0.8;
// The finished soundtrack's loudest sample (about -2 dBFS), leaving headroom for the AAC encoder.
const FINAL_PEAK = 0.78;
const FONTS = ["nunito-latin-700-normal.woff2", "nunito-latin-800-normal.woff2"];
const ACCESSORY_CALL = /\bAccessory\(\s*"([^"]+)"\s*,\s*"[^"]*"\s*,\s*"([^"]+)"[^)]*\)/g;

/** cat_accessories.py text -> id -> { slot, hidden }. */
export function parseCatalog(text) {
  const catalog = new Map();
  for (const match of text.matchAll(ACCESSORY_CALL)) catalog.set(match[1], { slot: match[2], hidden: /\bhidden\s*=\s*True\b/.test(match[0]) });
  if (catalog.size === 0) throw new Error("found no Accessory(...) entries in cat_accessories.py");
  return catalog;
}

/** Throws when an accessory is unknown, secret (hidden=True) or worn in a slot other than its own. */
export function assertPublishable(catalog) {
  const worn = [...Object.values(LOOKS).flatMap(({ outfit }) => Object.entries(outfit)), ...WARDROBE.map((w) => [w.slot, w.id])];
  for (const [slot, id] of [...worn, ...accessoryIds().map((id) => [null, id])]) {
    const entry = catalog.get(id);
    if (!entry) throw new Error(`accessory "${id}" is not in the catalog`);
    if (entry.hidden) throw new Error(`accessory "${id}" is a secret and must not appear`);
    if (slot !== null && slot !== entry.slot) throw new Error(`accessory "${id}" is a ${entry.slot} accessory, not ${slot}`);
  }
}

function copies() {
  const cats = new Set(Object.values(LOOKS).map((look) => look.cat));
  return [
    [join(here, "index.html"), "index.html"],
    [join(here, "vertical.css"), "vertical.css"],
    [join(modulesDir, "gsap/dist/gsap.min.js"), "js/gsap.min.js"],
    ...FONTS.map((font) => [join(modulesDir, "@fontsource/nunito/files", font), `fonts/${font}`]),
    ...[...cats].map((cat) => [join(repoRoot, "assets/vector-cats", `${cat}.svg`), `assets/cats/${cat}.svg`]),
    ...accessoryIds().map((id) => [join(repoRoot, "assets/accessories", `${id}.svg`), `assets/accessories/${id}.svg`]),
  ];
}

/** The soundtrack: effects and key clicks through the room, music under them, peak at FINAL_PEAK. */
async function soundtrack() {
  const keys = {};
  for (const name of RECORDED_SOUNDS) {
    const file = join(advertDir, "sfx", `${name}.wav`);
    keys[name] = peakTo(soften(parseWav(await readFile(file), file), { sampleRate: SAMPLE_RATE, ...KEY_SOFTENING }), KEY_PEAK);
  }
  const options = { sampleRate: SAMPLE_RATE, duration: DURATION };
  const { cues, sounds } = effectSounds(soundCues(), keys);
  const effects = room(mixCues(cues, sounds, options));
  const mixed = mixCues([{ t: 0, sound: "effects", gain: 1 }, { t: 0, sound: "music", gain: 1 }], { effects, music: music() }, options);
  return encodeWav(peakTo(mixed, FINAL_PEAK), SAMPLE_RATE);
}

export async function build() {
  assertPublishable(parseCatalog(readFileSync(join(repoRoot, "cat_accessories.py"), "utf8")));
  const planned = copies();
  for (const [from] of planned) if (!existsSync(from)) throw new Error(`missing source file ${from}`);
  await rm(OUT_DIR, { recursive: true, force: true });
  for (const [from, to] of planned) {
    await mkdir(dirname(join(OUT_DIR, to)), { recursive: true });
    await copyFile(from, join(OUT_DIR, to));
  }
  await esbuild.build({ entryPoints: [join(here, "stage.js")], bundle: true, format: "iife", outfile: join(OUT_DIR, "js/vertical.js"), supported: { "template-literal": false }, logLevel: "warning" });
  await mkdir(join(OUT_DIR, "sfx"), { recursive: true });
  await writeFile(join(OUT_DIR, "sfx/soundtrack.wav"), await soundtrack());
  return OUT_DIR;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  console.log(await build());
}
