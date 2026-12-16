// The desktop concept's page: draws every frame from the pure functions in desktop.mjs, so the
// renderer can seek the paused timeline to any time in any order. One GSAP tween (the frame driver)
// calls applyFrame on every seek; nothing reads earlier DOM state.

import { renderCat } from "../../../site/js/cat.js";
import { burstSince } from "../../src/timeline.mjs";
import {
  CAPTIONS, DURATION, END, FULL_TEXT, HAT_REVEAL, LOOKS, TOAST, UNLOCK,
  cameraAt, caretGlide, caretOn, catPresence, excitedAt, lookAt, pawsAt, typedAt,
} from "./desktop.mjs";

// The frame point the camera's focus maps to (a little above centre, clear of the captions).
const ANCHOR = { x: 960, y: 440 };
// Cat box (px) and its offset from the caret: the app's gap, and the artwork's empty top band.
const CAT_BOX = 175;
const GAP = 6;
const ART_TOP = (13 / 120) * CAT_BOX;
// Burst geometry (burstSince) is drawn for a 700 px cat centred at (350, 368) in the burst SVG.
const BURST_CENTRE = { x: 350, y: 368 };
const CAPTION_FADE = 0.2;
const FRAME_MARGIN = 120;

const clamp01 = (x) => Math.min(1, Math.max(0, x));
const easeOut = (x) => 1 - (1 - x) ** 3;
const backOut = (x, k = 2.2) => 1 + (k + 1) * (x - 1) ** 3 + k * (x - 1) ** 2;
const ramp = (t, from, length) => clamp01((t - from) / length);

let stage = {};
let carets = [];

/** Sets everything on screen for time t. */
export function applyFrame(t) {
  applyCamera(t);
  applyEditor(t);
  applyCat(t);
  applyBurst(t);
  applyToast(t);
  applyCaptions(t);
  applyEnd(t);
}

function applyCamera(t) {
  const { x, y, s } = cameraAt(t);
  stage.camera.style.transform = `translate(${ANCHOR.x - x * s}px, ${ANCHOR.y - y * s}px) scale(${s})`;
}

function applyEditor(t) {
  stage.typed.textContent = FULL_TEXT.slice(0, typedAt(t));
  stage.caret.style.visibility = caretOn(t) ? "visible" : "hidden";
}

function applyCat(t) {
  const presence = catPresence(t);
  const { from, to, k } = caretGlide(t);
  const a = carets[from];
  const b = carets[to];
  const left = a.right + (b.right - a.right) * k + GAP;
  const top = a.bottom + (b.bottom - a.bottom) * k + GAP - ART_TOP;
  stage.rig.style.left = `${left}px`;
  stage.rig.style.top = `${top}px`;
  stage.rig.style.opacity = presence.opacity;
  stage.rig.style.transform = `scale(${presence.scale})`;
  stage.rig.style.visibility = presence.opacity > 0 ? "visible" : "hidden";

  const look = lookAt(t);
  const paws = pawsAt(t);
  const excited = excitedAt(t);
  for (const item of stage.looks) {
    item.element.style.visibility = item.key === look ? "visible" : "hidden";
    item.pawLeft.style.transform = `scaleY(${1 - 0.34 * paws.left})`;
    item.pawRight.style.transform = `scaleY(${1 - 0.34 * paws.right})`;
    item.beansLeft.style.visibility = paws.beansLeft ? "inherit" : "hidden";
    item.beansRight.style.visibility = paws.beansRight ? "inherit" : "hidden";
    item.svg.classList.toggle("is-excited", excited);
  }
  // The reveal in the new hat: a squash that springs back.
  const since = t - HAT_REVEAL;
  let sx = 1;
  let sy = 1;
  if (since >= 0 && since < 0.45) {
    const wobble = Math.exp(-since / 0.12) * Math.cos((since / 0.45) * Math.PI * 3);
    sx = 1 + 0.16 * wobble;
    sy = 1 - 0.16 * wobble;
  }
  stage.squash.style.transform = `scale(${sx}, ${sy})`;
}

function applyBurst(t) {
  const burst = burstSince(t - HAT_REVEAL);
  stage.burst.svg.style.visibility = burst.showing ? "visible" : "hidden";
  const point = (angle, distance) => {
    const radians = (angle * Math.PI) / 180;
    return [BURST_CENTRE.x + Math.cos(radians) * distance, BURST_CENTRE.y + Math.sin(radians) * distance];
  };
  burst.lines.forEach((line, i) => {
    const element = stage.burst.lines[i];
    const [x1, y1] = point(line.angle, line.tail);
    const [x2, y2] = point(line.angle, line.head);
    element.setAttribute("x1", x1);
    element.setAttribute("y1", y1);
    element.setAttribute("x2", x2);
    element.setAttribute("y2", y2);
    element.setAttribute("stroke-width", line.width * 1.6);
    element.setAttribute("opacity", line.head - line.tail > 0.5 ? 1 : 0);
  });
  const [cx, cy] = point(burst.dot.angle, burst.dot.radius);
  stage.burst.dot.setAttribute("cx", cx);
  stage.burst.dot.setAttribute("cy", cy);
  stage.burst.dot.setAttribute("r", burst.dot.size * 1.6);
}

function applyToast(t) {
  const enter = backOut(ramp(t, TOAST.in, 0.45), 1.4);
  const leave = easeOut(ramp(t, TOAST.out, 0.35));
  const shown = t >= TOAST.in && t < TOAST.out + 0.35;
  stage.toast.style.visibility = shown ? "visible" : "hidden";
  stage.toast.style.transform = `translateX(${(1 - enter + leave) * 640}px)`;
}

function applyCaptions(t) {
  CAPTIONS.forEach((caption, i) => {
    const element = stage.captions[i];
    const fadeIn = easeOut(ramp(t, caption.from, CAPTION_FADE));
    const fadeOut = ramp(t, caption.to - CAPTION_FADE, CAPTION_FADE);
    const opacity = t < caption.from || t >= caption.to ? 0 : fadeIn * (1 - fadeOut);
    element.style.opacity = opacity;
    element.style.visibility = opacity > 0 ? "visible" : "hidden";
    element.style.transform = `translate(-50%, ${(1 - fadeIn) * 30}px)`;
  });
}

function applyEnd(t) {
  const { at, beats } = END;
  const card = ramp(t, at, 0.3);
  stage.end.style.opacity = card;
  stage.end.style.visibility = card > 0 ? "visible" : "hidden";
  const pop = ramp(t, beats.cat, 0.45);
  // The hop: up and back down over 0.5 s, squashing a little as it lands.
  const hop = ramp(t, beats.hop, 0.5);
  const lift = hop > 0 && hop < 1 ? Math.sin(Math.PI * hop) * 46 : 0;
  const land = ramp(t, beats.hop + 0.5, 0.3);
  const squash = land > 0 && land < 1 ? 0.08 * Math.sin(Math.PI * land) : 0;
  const scale = t < beats.cat ? 0 : backOut(pop, 2);
  stage.endCat.style.transform = `translateY(${-lift}px) scale(${scale * (1 + squash)}, ${scale * (1 - squash)})`;
  for (const [element, beat] of [[stage.endTitle, beats.title], [stage.endLine, beats.line], [stage.endUrl, beats.url]]) {
    const k = easeOut(ramp(t, beat, 0.35));
    element.style.opacity = k;
    element.style.transform = `translateY(${(1 - k) * 36}px)`;
  }
}

/** Measures where the caret sits (in #text's coordinates) after each prefix of FULL_TEXT. */
function measureCarets() {
  const out = [];
  for (let n = 0; n <= FULL_TEXT.length; n++) {
    stage.typed.textContent = FULL_TEXT.slice(0, n);
    const caret = stage.caret;
    out.push({ right: caret.offsetLeft + caret.offsetWidth, bottom: caret.offsetTop + caret.offsetHeight });
  }
  return out;
}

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

function renderLooks() {
  const holder = document.getElementById("cat-squash");
  return Promise.all(Object.entries(LOOKS).map(async ([key, look]) => {
    const element = document.createElement("div");
    element.className = "look";
    holder.append(element);
    const svg = await renderCat(element, look, `look-${key}`, "assets/");
    const pawLeft = svg.querySelector(".cat-paw-left");
    const pawRight = svg.querySelector(".cat-paw-right");
    const beansLeft = svg.querySelector('[id$="pads-left"]');
    const beansRight = svg.querySelector('[id$="pads-right"]');
    if (!pawLeft || !pawRight || !beansLeft || !beansRight) throw new Error(`look ${key}: missing paws or toe beans`);
    return { key, element, svg, pawLeft, pawRight, beansLeft, beansRight };
  }));
}

/** Inlines an accessory's art without ids, cropped to its drawing. */
async function inlineAccessory(holder, id) {
  const url = `assets/accessories/${id}.svg`;
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Could not load ${url}`);
  const svg = new DOMParser().parseFromString(await response.text(), "image/svg+xml").documentElement;
  svg.querySelectorAll("[id]").forEach((element) => element.removeAttribute("id"));
  svg.querySelectorAll("title, desc").forEach((element) => element.remove());
  const inline = document.importNode(svg, true);
  holder.append(inline);
  const box = inline.getBBox();
  if (!box.width || !box.height) throw new Error(`Could not measure ${url}`);
  const pad = Math.max(box.width, box.height) * 0.18;
  inline.setAttribute("viewBox", `${box.x - pad} ${box.y - pad} ${box.width + pad * 2} ${box.height + pad * 2}`);
  inline.removeAttribute("width");
  inline.removeAttribute("height");
}

function assertDurations() {
  for (const id of ["root", "scene", "soundtrack"]) {
    if (Number(document.getElementById(id)?.dataset.duration) !== DURATION) {
      throw new Error(`#${id} must have data-duration="${DURATION}" (DURATION in desktop.mjs)`);
    }
  }
}

/** Throws, naming it, if a caption or end-card line is wider than the frame less a margin each side. */
function assertFits() {
  const limit = 1920 - 2 * FRAME_MARGIN;
  for (const element of [...stage.captions, stage.endTitle, stage.endLine, stage.endUrl]) {
    const width = element.getBoundingClientRect().width;
    if (width > limit) throw new Error(`"${element.textContent}" is ${Math.ceil(width)} px wide; at most ${limit} px fits`);
  }
}

async function setup() {
  assertDurations();
  const captions = document.getElementById("captions");
  stage = {
    camera: document.getElementById("camera"),
    typed: document.getElementById("typed"),
    caret: document.getElementById("caret"),
    rig: document.getElementById("cat-rig"),
    squash: document.getElementById("cat-squash"),
    toast: document.getElementById("toast"),
    end: document.getElementById("end-card"),
    endCat: document.getElementById("end-cat"),
    endTitle: document.getElementById("end-title"),
    endLine: document.getElementById("end-line"),
    endUrl: document.getElementById("end-url"),
    burst: renderBurst(),
    captions: CAPTIONS.map(({ text }) => {
      const element = document.createElement("p");
      element.className = "caption";
      element.textContent = text;
      captions.append(element);
      return element;
    }),
    looks: [],
  };
  stage.endTitle.textContent = END.title;
  stage.endLine.textContent = END.line;
  stage.endUrl.textContent = END.url;
  document.getElementById("toast-title").textContent = "New accessory unlocked";
  document.getElementById("toast-text").textContent = `${UNLOCK.name} is ready to try on in your Wardrobe.`;
  const [looks] = await Promise.all([
    renderLooks(),
    renderCat(stage.endCat, LOOKS.party, "end", "assets/"),
    renderCat(document.getElementById("toast-icon"), LOOKS.plain, "icon", "assets/"),
    inlineAccessory(document.getElementById("toast-art"), UNLOCK.id),
  ]);
  stage.looks = looks;
  await Promise.all([document.fonts.load('800 60px "Nunito"'), document.fonts.load('700 44px "Nunito"')]);
  if (!document.fonts.check('800 60px "Nunito"') || !document.fonts.check('700 44px "Nunito"')) throw new Error("Nunito did not load");
  carets = measureCarets();
  stage.end.style.visibility = "visible";
  stage.end.style.opacity = 0;
  assertFits();
}

function frameDriver(tl) {
  let current = 0;
  const clock = {
    get t() { return current; },
    set t(value) { current = value; applyFrame(value); },
  };
  tl.fromTo(clock, { t: 0 }, { t: DURATION, duration: DURATION, ease: "none" }, 0);
}

async function main() {
  await setup();
  const tl = gsap.timeline({ paused: true });
  frameDriver(tl);
  applyFrame(0);
  window.__timelines = window.__timelines || {};
  window.__timelines.desktop = tl;
}

main().catch((error) => {
  console.error(error);
  throw error;
});
