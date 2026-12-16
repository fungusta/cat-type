// The vertical advert's page: draws every frame from frameState (vertical.mjs) for any time t, and
// adds the moves (the cat's pop-up, squashes, caption pops, end card) to one paused GSAP timeline the
// renderer seeks frame by frame, as src/stage.js and src/names-stage.js do.
//
// applyFrame(t) sets everything that depends only on t (what shows, text, paws, face, keys, where the
// cat stands); a frame-driver tween re-runs it on every seek. GSAP only tweens #cat-bounce, #caption,
// #cat-name, #toast, the tiles, #stats-card and the end-card parts, which applyFrame never touches.

import { renderCat } from "../../../site/js/cat.js";
import { burstSince } from "../../src/timeline.mjs";
import {
  ARRIVE, CAPTIONS, CATS, COLUMN, DURATION, END, END_BEATS, HOOK, LOOKS, SAFE, SCENES, STATS, TYPED_TEXT, TYPING_SCENES,
  UNLOCKS, WARDROBE, WARDROBE_TILES, burstAge, followX, frameState, typedKeys,
} from "./vertical.mjs";

// Where the cat stands in each scene: centre x, the y of its feet, and the size of its 120-unit box (px).
// While it types it sits on the text box's top edge and follows the caret along x.
const TYPING_SPOT = { feet: 890, size: 340, minX: 230, maxX: 770 };
const SPOTS = {
  cats: { x: COLUMN, feet: 1130, size: 620 },
  unlock: { x: COLUMN, feet: 1000, size: 520 },
  wardrobe: { x: COLUMN, feet: 1020, size: 560 },
  stats: { x: 770, feet: 792, size: 300 },
  end: { x: COLUMN, feet: 760, size: 470 },
};
const RIG = 700;
const FEET = 102 / 120;

const ARROW = '<svg class="arrow" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12h16M13 5.5 19.5 12 13 18.5" fill="none" stroke="currentColor" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const TICK = '<svg viewBox="0 0 16 16" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" d="M3.5 8.5l3 3 6-7"/></svg>';
const KEY_ROWS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"];
const ROW_INDENT = [0, 41, 123];
const LEFT_KEYS = new Set("qwertasdfgzxcvb");

let stage = {};
let caretSteps = [];
let caretStart = COLUMN;
let shownCaption = null;

/** Sets every frameState-driven property for time t. Reads no previous DOM state that matters. */
export function applyFrame(t) {
  const s = frameState(t);
  const typing = TYPING_SCENES.has(s.scene);
  show(stage.hook, s.scene === "hook");
  show(stage.captionBox, s.caption !== null);
  if (s.caption !== shownCaption) {
    stage.caption.innerHTML = s.caption === null ? "" : captionHtml(s.caption);
    shownCaption = s.caption;
  }
  show(stage.editor, typing);
  show(stage.keyboard, typing);
  stage.typed.textContent = TYPED_TEXT.slice(0, s.typedChars);
  stage.caret.style.visibility = s.caretOn ? "inherit" : "hidden";
  for (const [char, key] of stage.keys) key.classList.toggle("is-down", (s.keysDown[char] ?? 0) > 0.5);

  show(stage.catName, s.scene === "cats");
  stage.catName.textContent = s.catName ?? "";
  show(stage.unlockUi, s.scene === "unlock");
  stage.counter.textContent = s.counter.toLocaleString("en");
  stage.toast.style.visibility = s.unlock ? "inherit" : "hidden";
  stage.toastName.textContent = s.unlock?.name ?? "";
  show(stage.wardrobe, s.scene === "wardrobe");
  for (const tile of stage.tiles) tile.classList.toggle("is-picked", s.picked.includes(tile.dataset.id));
  show(stage.statsCard, s.scene === "stats");
  stage.statsToday.textContent = s.statsToday.toLocaleString("en");
  stage.barFills.forEach((fill, i) => { fill.style.transform = `scaleY(${s.bars[i]})`; });
  show(stage.endCard, s.scene === "end");

  applyCat(s, t, typing);
  applyBurst(t);
}

function show(element, on) {
  element.style.visibility = on ? "visible" : "hidden";
}

function applyCat(s, t, typing) {
  stage.rig.style.visibility = s.catVisible ? "visible" : "hidden";
  for (const look of stage.looks) {
    look.element.style.visibility = look.key === s.look ? "inherit" : "hidden";
    look.pawLeft.style.transform = `scaleY(${1 - 0.34 * s.pawLeft})`;
    look.pawRight.style.transform = `scaleY(${1 - 0.34 * s.pawRight})`;
    look.beansLeft.style.visibility = s.beansLeft ? "inherit" : "hidden";
    look.beansRight.style.visibility = s.beansRight ? "inherit" : "hidden";
    look.svg.classList.toggle("is-excited", s.excited);
  }
  const spot = typing ? { x: followX(t, caretStart, caretSteps), feet: TYPING_SPOT.feet, size: TYPING_SPOT.size } : SPOTS[s.scene];
  const scale = spot.size / RIG;
  stage.rig.style.transform = `translate(${spot.x - (RIG * scale) / 2}px, ${spot.feet - RIG * FEET * scale}px) scale(${scale})`;
}

function applyBurst(t) {
  const burst = burstSince(burstAge(t));
  stage.burst.svg.style.visibility = burst.showing ? "inherit" : "hidden";
  const point = (angle, distance) => {
    const radians = (angle * Math.PI) / 180;
    return [Math.cos(radians) * distance, Math.sin(radians) * distance];
  };
  burst.lines.forEach((line, i) => {
    const element = stage.burst.lines[i];
    const [x1, y1] = point(line.angle, line.tail);
    const [x2, y2] = point(line.angle, line.head);
    element.setAttribute("x1", x1);
    element.setAttribute("y1", y1);
    element.setAttribute("x2", x2);
    element.setAttribute("y2", y2);
    element.setAttribute("stroke-width", line.width);
    element.setAttribute("opacity", line.head - line.tail > 0.5 ? 1 : 0);
  });
  const [cx, cy] = point(burst.dot.angle, burst.dot.radius);
  stage.burst.dot.setAttribute("cx", cx);
  stage.burst.dot.setAttribute("cy", cy);
  stage.burst.dot.setAttribute("r", burst.dot.size);
}

/** Caption words with the part before "→" on a butter marker and the arrow drawn. */
function captionHtml(text) {
  const escape = (value) => value.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const [before, after] = text.split("→");
  if (after === undefined) return `<span class="mark">${escape(text)}</span>`;
  return `<span class="mark">${escape(before.trim())}</span><br><span class="rest">${ARROW} ${escape(after.trim())}</span>`;
}

// ---------------------------------------------------------------- setup

function renderBurst() {
  const svg = document.getElementById("burst");
  const make = (tag, className) => {
    const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
    element.setAttribute("class", className);
    svg.append(element);
    return element;
  };
  const lines = burstSince(0).lines.map(() => make("line", "burst-line"));
  return { svg, lines, dot: make("circle", "burst-dot") };
}

function renderKeyboard() {
  const keyboard = document.getElementById("keyboard");
  const keys = new Map();
  KEY_ROWS.forEach((row, r) => {
    const line = document.createElement("div");
    line.className = "key-row";
    line.style.paddingLeft = `${ROW_INDENT[r]}px`;
    for (const char of row) {
      const key = document.createElement("div");
      key.className = `key ${LEFT_KEYS.has(char) ? "side-left" : "side-right"}`;
      key.textContent = char;
      line.append(key);
      keys.set(char, key);
    }
    keyboard.append(line);
  });
  const space = document.createElement("div");
  space.className = "key space";
  keyboard.append(space);
  keys.set(" ", space);
  return keys;
}

function renderLooks() {
  const bounce = document.getElementById("cat-bounce");
  return Promise.all(Object.entries(LOOKS).map(async ([key, look]) => {
    const element = document.createElement("div");
    element.className = "look";
    bounce.append(element);
    const svg = await renderCat(element, look, `look-${key}`, "assets/");
    const pawLeft = svg.querySelector(".cat-paw-left");
    const pawRight = svg.querySelector(".cat-paw-right");
    const beansLeft = svg.querySelector('[id$="pads-left"]');
    const beansRight = svg.querySelector('[id$="pads-right"]');
    if (!pawLeft || !pawRight || !beansLeft || !beansRight) throw new Error(`look ${key}: missing paws or toe beans`);
    return { key, element, svg, pawLeft, pawRight, beansLeft, beansRight };
  }));
}

async function inlineAccessory(holder, id) {
  const url = `assets/accessories/${id}.svg`;
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Could not load ${url}`);
  const svg = new DOMParser().parseFromString(await response.text(), "image/svg+xml").documentElement;
  svg.querySelectorAll("[id]").forEach((element) => element.removeAttribute("id"));
  svg.querySelectorAll("title, desc").forEach((element) => element.remove());
  svg.setAttribute("aria-hidden", "true");
  const inline = document.importNode(svg, true);
  holder.append(inline);
  const box = inline.getBBox();
  if (!box.width || !box.height) throw new Error(`Could not measure ${url}`);
  inline.setAttribute("viewBox", `${box.x - 4} ${box.y - 4} ${box.width + 8} ${box.height + 8}`);
  inline.removeAttribute("width");
  inline.removeAttribute("height");
}

function renderTiles() {
  const list = document.getElementById("wardrobe");
  return Promise.all(WARDROBE_TILES.map(async (id) => {
    const tile = document.createElement("li");
    tile.className = "tile";
    tile.dataset.id = id;
    tile.innerHTML = `<div class="tile-art"></div><span class="tile-tick">${TICK}</span>`;
    list.append(tile);
    await inlineAccessory(tile.querySelector(".tile-art"), id);
    return tile;
  }));
}

function renderRow() {
  const row = document.getElementById("end-row");
  return Promise.all(CATS.map(async ({ look }) => {
    const item = document.createElement("li");
    item.className = "row-cat";
    row.append(item);
    await renderCat(item, LOOKS[look], `row-${look}`, "assets/");
    return item;
  }));
}

function renderBars() {
  const chart = document.getElementById("chart");
  return STATS.labels.map((label, i) => {
    const bar = document.createElement("div");
    bar.className = i === STATS.labels.length - 1 ? "bar bar-today" : "bar";
    bar.innerHTML = '<div class="bar-fill"></div><p class="bar-label"></p>';
    bar.querySelector(".bar-label").textContent = label;
    chart.append(bar);
    return bar.querySelector(".bar-fill");
  });
}

/** A rectangle in stage pixels (the root may be shown scaled). */
function stageRect(element) {
  const root = document.getElementById("root").getBoundingClientRect();
  const k = 1080 / root.width;
  const r = element.getBoundingClientRect();
  return { left: (r.left - root.left) * k, right: (r.right - root.left) * k, top: (r.top - root.top) * k, bottom: (r.bottom - root.top) * k, x: ((r.left + r.right) / 2 - root.left) * k };
}

/** The caret's centre x for each number of typed characters, measured from the laid-out text. */
function measureCaret() {
  const xs = [];
  for (let n = 0; n <= TYPED_TEXT.length; n++) {
    stage.typed.textContent = TYPED_TEXT.slice(0, n);
    xs.push(stageRect(stage.caret).x);
  }
  const clamp = (x) => Math.min(TYPING_SPOT.maxX, Math.max(TYPING_SPOT.minX, x));
  caretStart = clamp(xs[0]);
  caretSteps = typedKeys().map((key, i) => ({ t: key.t, x: clamp(xs[i + 1]) }));
}

/** Throws, naming it, if a caption, text or key visual lands outside the safe zone. */
function assertSafe() {
  const check = (name, element) => {
    const r = stageRect(element);
    if (r.left < SAFE.left - 0.5 || r.right > SAFE.right + 0.5 || r.top < SAFE.top - 0.5 || r.bottom > SAFE.bottom + 0.5) {
      throw new Error(`${name} is outside the safe zone: x ${Math.round(r.left)}-${Math.round(r.right)}, y ${Math.round(r.top)}-${Math.round(r.bottom)} (safe x ${SAFE.left}-${SAFE.right}, y ${SAFE.top}-${SAFE.bottom})`);
    }
  };
  for (const text of Object.values(CAPTIONS)) {
    stage.caption.innerHTML = captionHtml(text);
    for (const mark of stage.caption.children) check(`caption "${text}"`, mark);
    check(`caption "${text}"`, stage.caption);
  }
  stage.caption.innerHTML = "";
  shownCaption = null;
  for (const { name } of CATS) {
    stage.catName.textContent = name;
    check(`name "${name}"`, stage.catName.firstChild ? wrapText(stage.catName) : stage.catName);
  }
  for (const { name } of UNLOCKS) {
    stage.toastName.textContent = name;
    check(`toast "${name}"`, stage.toast);
  }
  stage.typed.textContent = TYPED_TEXT;
  for (const [name, element] of [["hook", stage.hook], ["editor", stage.editor], ["keyboard", stage.keyboard], ["wardrobe", stage.wardrobe], ["stats card", stage.statsCard], ["end card", stage.endCard], ["unlock ui", stage.unlockUi]]) {
    check(name, element);
  }
  for (const id of ["hook-headline", "end-title", "end-line", "end-url", "end-row", "counter"]) check(`#${id}`, document.getElementById(id));
}

/** A range around an element's text, so a centred line is measured by its words, not its box. */
function wrapText(element) {
  const range = document.createRange();
  range.selectNodeContents(element);
  return { getBoundingClientRect: () => range.getBoundingClientRect() };
}

function assertDurations() {
  for (const id of ["root", "scene-stage", "soundtrack"]) {
    if (Number(document.getElementById(id)?.dataset.duration) !== DURATION) throw new Error(`#${id} must have data-duration="${DURATION}"`);
  }
}

async function setup() {
  assertDurations();
  stage = {
    hook: document.getElementById("hook"),
    captionBox: document.getElementById("caption-box"),
    caption: document.getElementById("caption"),
    rig: document.getElementById("cat-rig"),
    editor: document.getElementById("editor"),
    typed: document.getElementById("typed"),
    caret: document.getElementById("caret"),
    keyboard: document.getElementById("keyboard"),
    catName: document.getElementById("cat-name"),
    unlockUi: document.getElementById("unlock-ui"),
    counter: document.getElementById("counter"),
    toast: document.getElementById("toast"),
    toastName: document.getElementById("toast-name"),
    wardrobe: document.getElementById("wardrobe"),
    statsCard: document.getElementById("stats-card"),
    statsToday: document.getElementById("stats-today"),
    endCard: document.getElementById("end-card"),
    burst: renderBurst(),
    keys: renderKeyboard(),
    barFills: renderBars(),
  };
  document.getElementById("hook-kicker").textContent = HOOK.kicker;
  document.getElementById("hook-headline").textContent = HOOK.headline;
  document.getElementById("stats-label").textContent = STATS.label;
  document.getElementById("end-title").textContent = END.title;
  document.getElementById("end-line").textContent = END.line;
  document.getElementById("end-url").textContent = END.url;
  stage.counter.textContent = "10,480";
  stage.statsToday.textContent = STATS.week.at(-1).toLocaleString("en");
  const [looks, tiles] = await Promise.all([renderLooks(), renderTiles(), renderRow()]);
  stage.looks = looks;
  stage.tiles = tiles;
  await Promise.all([document.fonts.load('800 160px "Nunito"'), document.fonts.load('700 160px "Nunito"')]);
  if (!document.fonts.check('800 72px "Nunito"') || !document.fonts.check('700 30px "Nunito"')) throw new Error("Nunito did not load");
  measureCaret();
  assertSafe();
}

// ---------------------------------------------------------------- timeline

function frameDriver(tl) {
  let current = 0;
  const clock = {
    get t() { return current; },
    set t(value) { current = value; applyFrame(value); },
  };
  tl.fromTo(clock, { t: 0 }, { t: DURATION, duration: DURATION, ease: "none" }, 0);
}

const quiet = { immediateRender: false };

/** A quick squeeze and settle that starts and ends at rest. */
function pop(tl, target, at, squeezed, settle = 0.25, press = 0.06) {
  const rest = Object.fromEntries(Object.keys(squeezed).map((key) => [key, 1]));
  tl.fromTo(target, rest, { ...squeezed, ...quiet, duration: press, ease: "power2.out" }, at);
  tl.fromTo(target, squeezed, { ...rest, ...quiet, duration: settle, ease: "back.out(3)" }, at + press);
}

/** The cat springs up from behind the text box, stretched, and lands squashed on the first beat. */
function arrive(tl) {
  const { rise, land } = ARRIVE;
  const peak = land - 0.07;
  const below = { y: 260, scaleX: 0.6, scaleY: 1.3 };
  const above = { y: -40, scaleX: 0.85, scaleY: 1.15 };
  const landed = { y: 0, scaleX: 1.2, scaleY: 0.8 };
  tl.fromTo("#cat-bounce", below, { ...above, ...quiet, duration: peak - rise, ease: "power2.out" }, rise);
  tl.fromTo("#cat-bounce", above, { ...landed, ...quiet, duration: land - peak, ease: "power2.in" }, peak);
  tl.fromTo("#cat-bounce", { scaleX: landed.scaleX, scaleY: landed.scaleY }, { scaleX: 1, scaleY: 1, ...quiet, duration: 0.35, ease: "elastic.out(1, 0.45)" }, land);
}

function catMoves(tl) {
  const squash = { scaleX: 1.14, scaleY: 0.86 };
  // The space stomp, a little hop on each fast-typing beat, every cut and every swap.
  pop(tl, "#cat-bounce", 2, { scaleX: 1.22, scaleY: 0.78 }, 0.3);
  for (const at of [4, 4.5]) pop(tl, "#cat-bounce", at, { scaleX: 0.9, scaleY: 1.1 }, 0.22);
  for (const { t } of CATS) pop(tl, "#cat-bounce", t, squash);
  for (const at of [8, ...UNLOCKS.map((u) => u.t), ...WARDROBE.map((w) => w.t), 11]) pop(tl, "#cat-bounce", at, squash);
  // End card: the cat pops in from nothing, then hops (the site's cat-hop).
  tl.fromTo("#cat-bounce", { scaleX: 0, scaleY: 0 }, { scaleX: 1, scaleY: 1, ...quiet, duration: 0.4, ease: "back.out(2.2)" }, END_BEATS.cat);
  const hop = [
    [0.3, { y: -60, scaleX: 1.03, scaleY: 0.98 }, "power2.out"],
    [0.55, { y: 0, scaleX: 1.04, scaleY: 0.95 }, "power2.in"],
    [0.75, { y: -14, scaleX: 1, scaleY: 1 }, "power1.out"],
    [1, { y: 0, scaleX: 1, scaleY: 1 }, "power1.in"],
  ];
  let from = { y: 0, scaleX: 1, scaleY: 1 };
  let at = 0;
  for (const [until, pose, ease] of hop) {
    tl.fromTo("#cat-bounce", { ...from }, { ...pose, ...quiet, duration: 0.8 * (until - at), ease }, END_BEATS.hop + 0.8 * at);
    [from, at] = [pose, until];
  }
}

function textMoves(tl) {
  for (const scene of SCENES.filter((s) => CAPTIONS[s.id])) {
    tl.fromTo("#caption", { scale: 0.8 }, { scale: 1, ...quiet, duration: 0.24, ease: "back.out(2.6)" }, scene.start);
  }
  for (const { t } of CATS) tl.fromTo("#cat-name", { scale: 0.7 }, { scale: 1, ...quiet, duration: 0.22, ease: "back.out(2.6)" }, t);
  for (const { t } of UNLOCKS) tl.fromTo("#toast", { scale: 0.5 }, { scale: 1, ...quiet, duration: 0.28, ease: "back.out(2.4)" }, t);
  for (const { t, id } of WARDROBE) pop(tl, `.tile[data-id="${id}"]`, t, { scaleX: 1.12, scaleY: 1.12 }, 0.25, 0.07);
  tl.fromTo("#stats-card", { y: 60, scale: 0.94 }, { y: 0, scale: 1, ...quiet, duration: 0.3, ease: "back.out(1.8)" }, 11);
  // The hook's kicker bumps on the first beat as the cat lands.
  pop(tl, "#hook-kicker", ARRIVE.land, { scaleX: 1.12, scaleY: 1.12 }, 0.25, 0.05);
}

function endCard(tl) {
  const b = END_BEATS;
  tl.fromTo("#end-title", { y: 50, opacity: 0 }, { y: 0, opacity: 1, duration: 0.3, ease: "power2.out" }, b.title);
  tl.fromTo("#end-line", { scale: 0.6, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.35, ease: "back.out(2)" }, b.line);
  tl.fromTo("#end-url", { y: 30, opacity: 0 }, { y: 0, opacity: 1, duration: 0.3, ease: "power2.out" }, b.url);
  document.querySelectorAll(".row-cat").forEach((cat, i) => {
    tl.fromTo(cat, { scale: 0 }, { scale: 1, duration: 0.3, ease: "back.out(2.4)" }, b.row + b.stagger * i);
  });
}

async function main() {
  await setup();
  const tl = gsap.timeline({ paused: true });
  frameDriver(tl);
  arrive(tl);
  catMoves(tl);
  textMoves(tl);
  endCard(tl);
  applyFrame(0);
  window.__timelines = window.__timelines || {};
  window.__timelines.vertical = tl;
}

main().catch((error) => {
  console.error(error);
  throw error;
});
