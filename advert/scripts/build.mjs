// Assembles the advert into self-contained HyperFrames projects, one per cut (CUTS in
// src/timeline.mjs) in build/<cut>/: page, styles, bundled script, GSAP, fonts, the cat artwork the
// advert uses and the cut's soundtrack WAV (lofi music under the sound effects). It also builds the
// names video (src/names.*) into build/names/ the same way.

import { existsSync, readFileSync } from "node:fs";
import { copyFile, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";
import { CUTS, LOOKS, SAMPLE_RATE, UNLOCKS, cardsIn, cutDuration, soundCues } from "../src/timeline.mjs";
import { encodeWav, mixCues, parseWav, peakTo, soften } from "../src/mix.mjs";
import { effectSounds, room } from "../src/effects.mjs";
import { music, namesMusic } from "../src/music.mjs";
import { NAMES, NAMES_BEATS, NAMES_DURATION, namesSoundCues } from "../src/names.mjs";

const advertDir = fileURLToPath(new URL("../", import.meta.url));
const repoRoot = fileURLToPath(new URL("../../", import.meta.url));
const srcDir = join(advertDir, "src");
const defaultOutDir = resolve(advertDir, "build");
const modulesDir = join(advertDir, "node_modules");
const RECORDED_SOUNDS = ["key-1", "key-2", "key-3", "key-4", "key-5", "key-6", "space"];
// How much the recorded key clicks are softened before mixing (see soften in src/mix.mjs).
const KEY_SOFTENING = { cutoffHz: 1600, attackMs: 6 };
// Every softened click is brought back to this peak, so KEY_GAIN alone sets how loud each one is.
const KEY_PEAK = 0.8;
const FONTS = ["nunito-latin-700-normal.woff2", "nunito-latin-800-normal.woff2"];
// One Accessory("id", "name", "slot", ...) call, across lines, up to its closing parenthesis.
const ACCESSORY_CALL = /\bAccessory\(\s*"([^"]+)"\s*,\s*"[^"]*"\s*,\s*"([^"]+)"[^)]*\)/g;

/** Parses cat_accessories.py text into id -> { slot, hidden }; throws if it finds no accessories. */
export function parseCatalog(text) {
  const catalog = new Map();
  for (const match of text.matchAll(ACCESSORY_CALL)) {
    catalog.set(match[1], { slot: match[2], hidden: /\bhidden\s*=\s*True\b/.test(match[0]) });
  }
  if (catalog.size === 0) throw new Error("found no Accessory(...) entries in cat_accessories.py");
  return catalog;
}

/** Reads the accessory catalog from cat_accessories.py: id -> { slot, hidden }. */
export function readCatalog(root) {
  return parseCatalog(readFileSync(join(root, "cat_accessories.py"), "utf8"));
}

/** Throws when an accessory is unknown, secret, or worn in a slot other than its own. */
export function assertPublishable(looks, extraIds, catalog) {
  const worn = Object.values(looks).flatMap(({ outfit }) => Object.entries(outfit));
  for (const [slot, id] of [...worn, ...extraIds.map((id) => [null, id])]) {
    const entry = catalog.get(id);
    if (!entry) throw new Error(`accessory "${id}" is not in the catalog`);
    if (entry.hidden) throw new Error(`accessory "${id}" is a secret and must not appear in the advert`);
    if (slot !== null && slot !== entry.slot) throw new Error(`accessory "${id}" is a ${entry.slot} accessory, not ${slot}`);
  }
}

/** Builds every cut into outDir/<cut> (outDir defaults to advert/build) and returns outDir. */
export async function build({ outDir = defaultOutDir } = {}) {
  assertSafeOutDir(outDir);
  assertPublishable(LOOKS, UNLOCKS.map((unlock) => unlock.id), readCatalog(repoRoot));
  const out = resolve(outDir);
  const copies = plannedCopies();
  for (const from of [...copies.map(([source]) => source), ...RECORDED_SOUNDS.map(recordedSound)]) {
    if (!existsSync(from)) throw new Error(`missing source file ${from}`);
  }

  await rm(out, { recursive: true, force: true });
  const page = await readFile(join(srcDir, "index.html"), "utf8");
  for (const cut of Object.keys(CUTS)) {
    const cutDir = join(out, cut);
    for (const [from, to] of copies) {
      await mkdir(dirname(join(cutDir, to)), { recursive: true });
      await copyFile(from, join(cutDir, to));
    }
    await writeFile(join(cutDir, "index.html"), pageFor(page, cut));
    await esbuild.build({ entryPoints: [join(srcDir, "stage.js")], bundle: true, format: "iife", outfile: join(cutDir, "js/advert.js"), supported: { "template-literal": false }, logLevel: "warning" });
    await mkdir(join(cutDir, "sfx"), { recursive: true });
    await writeFile(join(cutDir, "sfx/soundtrack.wav"), await soundtrack(cut));
  }
  await buildNames(join(out, "names"));
  return out;
}

/** The names video (src/names.html, names-stage.js, names.mjs) as its own project in `dir`. */
async function buildNames(dir) {
  const copies = [
    [join(srcDir, "advert.css"), "advert.css"],
    [join(srcDir, "names.css"), "names.css"],
    [join(srcDir, "names.html"), "index.html"],
    [join(modulesDir, "gsap/dist/gsap.min.js"), "js/gsap.min.js"],
    ...FONTS.map((font) => [join(modulesDir, "@fontsource/nunito/files", font), `fonts/${font}`]),
    ...NAMES.map(({ cat }) => [join(repoRoot, "assets/vector-cats", `${cat}.svg`), `assets/cats/${cat}.svg`]),
  ];
  for (const [from, to] of copies) {
    if (!existsSync(from)) throw new Error(`missing source file ${from}`);
    await mkdir(dirname(join(dir, to)), { recursive: true });
    await copyFile(from, join(dir, to));
  }
  await esbuild.build({ entryPoints: [join(srcDir, "names-stage.js")], bundle: true, format: "iife", outfile: join(dir, "js/names.js"), supported: { "template-literal": false }, logLevel: "warning" });
  const options = { sampleRate: SAMPLE_RATE, duration: NAMES_DURATION };
  const { cues, sounds } = effectSounds(namesSoundCues(), {});
  const effects = room(mixCues(cues, sounds, options));
  const tune = namesMusic({ duration: NAMES_DURATION, end: NAMES_BEATS.end, hop: NAMES_BEATS.hop });
  await mkdir(join(dir, "sfx"), { recursive: true });
  await writeFile(join(dir, "sfx/soundtrack.wav"), encodeWav(mixCues([{ t: 0, sound: "effects", gain: 1 }, { t: 0, sound: "music", gain: 1 }], { effects, music: tune }, options), SAMPLE_RATE));
}

/**
 * src/index.html (the full cut) adapted to a cut: the root names the cut, the root, #scene-stage and
 * #soundtrack last the cut's length, and only the word cards the cut shows remain, at their cut-time
 * starts. Throws if the page does not have the markup this expects.
 */
export function pageFor(html, cut) {
  const duration = cutDuration(cut);
  const shown = new Map(cardsIn(cut).map((card) => [card.id, card]));
  const timed = /(id="(root|scene-stage|soundtrack)"[^>]*? data-duration=")[^"]*"/g;
  if ([...html.matchAll(timed)].map((match) => match[2]).join() !== "root,scene-stage,soundtrack") {
    throw new Error("src/index.html needs data-duration on #root, #scene-stage and #soundtrack");
  }
  return html
    .replace(timed, `$1${duration}"`)
    .replace('<div id="root"', `<div id="root" data-cut="${cut}"`)
    .replace(/\n\s*<section class="clip card" id="([^"]+)"[^>]*>.*?<\/section>/g, (section, id) =>
      shown.has(id) ? section.replace(/data-start="[^"]*"/, `data-start="${shown.get(id).start}"`) : "");
}

/** Throws unless outDir is exactly advert/build or a folder strictly inside the OS temp directory. Touches no files. */
export function assertSafeOutDir(outDir) {
  const out = resolve(outDir);
  const temp = resolve(tmpdir());
  const inTemp = (() => {
    const path = relative(temp, out);
    return path !== "" && !path.startsWith("..") && !isAbsolute(path);
  })();
  if (out !== defaultOutDir && !inTemp) {
    throw new Error(`refusing to empty ${out}: outDir must be ${defaultOutDir} or a folder inside ${temp}`);
  }
}

/** [source, path inside the build] pairs for every copied file. */
function plannedCopies() {
  const cats = new Set(Object.values(LOOKS).map((look) => look.cat));
  const accessories = new Set([...Object.values(LOOKS).flatMap((look) => Object.values(look.outfit)), ...UNLOCKS.map((unlock) => unlock.id)]);
  return [
    [join(srcDir, "advert.css"), "advert.css"],
    [join(modulesDir, "gsap/dist/gsap.min.js"), "js/gsap.min.js"],
    ...FONTS.map((font) => [join(modulesDir, "@fontsource/nunito/files", font), `fonts/${font}`]),
    ...[...cats].map((cat) => [join(repoRoot, "assets/vector-cats", `${cat}.svg`), `assets/cats/${cat}.svg`]),
    ...[...accessories].map((id) => [join(repoRoot, "assets/accessories", `${id}.svg`), `assets/accessories/${id}.svg`]),
  ];
}

/** The path of a recorded sound in advert/sfx/. */
function recordedSound(name) {
  return join(advertDir, "sfx", `${name}.wav`);
}

/**
 * A cut's soundtrack as one PCM16 mono WAV: the sound effects (key clicks included) mixed and put
 * through the room, with the music under them. mixCues scales the result down if it would clip.
 */
async function soundtrack(cut) {
  const keys = {};
  for (const name of RECORDED_SOUNDS) {
    const file = recordedSound(name);
    keys[name] = peakTo(soften(parseWav(await readFile(file), file), { sampleRate: SAMPLE_RATE, ...KEY_SOFTENING }), KEY_PEAK);
  }
  const options = { sampleRate: SAMPLE_RATE, duration: cutDuration(cut) };
  const { cues, sounds } = effectSounds(soundCues(cut), keys);
  const effects = room(mixCues(cues, sounds, options));
  return encodeWav(mixCues([{ t: 0, sound: "effects", gain: 1 }, { t: 0, sound: "music", gain: 1 }], { effects, music: music(cut) }, options), SAMPLE_RATE);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  console.log(await build());
}
