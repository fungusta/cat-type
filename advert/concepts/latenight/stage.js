// The "Late-night shift" page: draws every frame from the pure timeline (latenight.mjs) for any
// time t, so the renderer can seek the paused GSAP timeline to any frame in any order. One
// frame-driver tween runs a setter that calls applyFrame(t); nothing reads previous DOM state.

import { renderCat } from "../../../site/js/cat.js";
import { burstSince } from "../../src/timeline.mjs";
import { noise } from "../../src/synth.mjs";
import {
  ACHIEVEMENT, CAPTIONS, CARET_ROW, CLOSE, CLOSING, COMPOSITION_ID, DURATION, END, END_BEATS, END_CARD, LINES, MIDNIGHT, POP_SPAN, TURN,
  caretLineAt, caretOnAt, catAt, clockAt, presses, scrollRowsAt, shownAt, typedAt, warmthAt,
} from "./latenight.mjs";

// Editor geometry in stage pixels (see latenight.css): text starts at x 380, line i at y 270 + 72 i.
const TEXT_LEFT = 380;
const LINES_TOP = 270;
const ROW = 72;
// The cat's 280 px box sits just under the caret row, its middle a little right of the caret.
const CAT_BOX = 280;
const CAT_TOP = LINES_TOP + ROW * (CARET_ROW + 1) - 28;
const CAT_OFFSET_X = -60;
// The cat glides after the caret: its x is the caret's x averaged over the last SMOOTH_STEPS samples.
const SMOOTH_STEPS = 8;
const SMOOTH_GAP = 0.03;
// Burst lines round the small cat: the advert's burst scaled down, centred on the cat's head.
const BURST_SCALE = 0.42;
const BURST_CENTRE = { x: 140, y: 150 };
// Widest a caption or the closing line may be.
const MAX_WIDTH = 1920 - 2 * 100;

let stage = {};

const clamp01 = (x) => Math.min(1, Math.max(0, x));
const smooth = (x) => { const c = clamp01(x); return c * c * (3 - 2 * c); };
const easeOutBack = (x, s = 2.2) => { const c = clamp01(x) - 1; return 1 + (s + 1) * c * c * c + s * c * c; };
const easeOut = (x) => 1 - (1 - clamp01(x)) ** 3;

/** The caret's stage x at time t, from the measured widths of each line's typed prefix. */
function caretXAt(t) {
  const line = caretLineAt(t);
  const count = typedAt(t)[line] ?? 0;
  return TEXT_LEFT + (stage.prefixWidths[line]?.[count] ?? 0);
}

function catXAt(t) {
  let sum = 0;
  for (let k = 0; k < SMOOTH_STEPS; k++) sum += caretXAt(Math.max(TURN, t - k * SMOOTH_GAP));
  return sum / SMOOTH_STEPS + CAT_OFFSET_X;
}

/** Camera scale: a slow lonely drift, a push in towards the cat after the turn, and back out for the close. */
function cameraAt(t) {
  const drift = 1 + 0.025 * clamp01(t / TURN);
  const push = 0.1 * smooth((t - TURN - 0.3) / 2.2);
  const back = 0.125 * smooth((t - CLOSE + 0.2) / 1.4);
  return drift + push - back;
}

/** Sets everything for time t. Reads no previous DOM state. */
export function applyFrame(t) {
  const typed = typedAt(t);
  const caretLine = caretLineAt(t);
  const caretOn = caretOnAt(t) && t < END;
  stage.lines.forEach((line, i) => {
    if (!line.text) return;
    line.text.textContent = LINES[i].text.slice(0, typed[i]);
    line.caret.style.visibility = i === caretLine && caretOn ? "visible" : "hidden";
  });
  stage.linesBox.style.transform = `translateY(${-ROW * scrollRowsAt(t)}px)`;
  stage.clock.textContent = clockAt(t);
  stage.camera.style.transform = `scale(${cameraAt(t)})`;

  // The grade: cold, dim and grey until the turn; the cold recedes outward from the cat.
  const warmth = warmthAt(t);
  const catX = catXAt(t);
  const catCentre = { x: catX + CAT_BOX / 2, y: CAT_TOP + 150 };
  stage.world.style.filter = `saturate(${(0.3 + 0.75 * warmth).toFixed(3)}) brightness(${(0.6 + 0.4 * warmth).toFixed(3)})`;
  const reach = 2400 * smooth((t - TURN) / 1.7);
  const mask = reach <= 0 ? "none" : `radial-gradient(circle at ${catCentre.x}px ${catCentre.y}px, transparent ${Math.max(0, reach - 600)}px, black ${reach}px)`;
  stage.cool.style.maskImage = mask;
  stage.cool.style.webkitMaskImage = mask;
  stage.cool.style.opacity = String(0.85 * (1 - smooth((t - TURN - 1) / 0.8)));
  stage.warm.style.opacity = String(warmth);
  stage.warm.style.setProperty("--x", `${catCentre.x}px`);
  stage.warm.style.setProperty("--y", `${catCentre.y}px`);
  stage.vignette.style.opacity = String(1 - 0.65 * warmth);
  // The clock is a lit widget: cooler and dimmer at night, but always readable.
  stage.clockWidget.style.filter = `saturate(${(0.45 + 0.55 * warmth).toFixed(3)}) brightness(${(0.82 + 0.18 * warmth).toFixed(3)})`;

  applyCat(t, catX);
  applyBurst(t);

  CAPTIONS.forEach((caption, i) => {
    const shown = shownAt(caption, t);
    stage.captions[i].style.opacity = String(shown);
    stage.captions[i].style.transform = `translateX(-50%) translateY(${(1 - shown) * 14}px)`;
  });
  const closing = shownAt(CLOSING, t, 0.4);
  stage.closing.style.opacity = String(closing);
  stage.closingLine.style.transform = `translateY(${(1 - easeOut((t - CLOSING.from) / 0.5)) * 30}px)`;

  applyToast(t);
  applyEndCard(t);
}

function applyCat(t, catX) {
  const cat = catAt(t);
  stage.catFollow.style.visibility = cat.shown && t < END ? "visible" : "hidden";
  stage.catFollow.style.transform = `translate(${catX.toFixed(2)}px, ${CAT_TOP}px)`;
  // Pop: springs up from nothing with an overshoot; at midnight a happy squash.
  const grow = easeOutBack(cat.pop, 2.4);
  const rise = (1 - easeOut(cat.pop)) * 50;
  const since = t - MIDNIGHT;
  const squash = since >= 0 && since < 0.5 ? 0.16 * Math.exp(-since / 0.12) * Math.cos(since * 28) : 0;
  stage.catRig.style.transform = `translateY(${rise.toFixed(2)}px) scale(${(grow * (1 + squash)).toFixed(4)}, ${(grow * (1 - squash)).toFixed(4)})`;
  stage.catGlow.style.opacity = String(0.9 * smooth((t - TURN) / 0.6));
  for (const look of stage.looks) {
    look.element.style.visibility = look.headphones === cat.headphones ? "inherit" : "hidden";
    look.pawLeft.style.transform = `scaleY(${1 - 0.34 * cat.pawLeft})`;
    look.pawRight.style.transform = `scaleY(${1 - 0.34 * cat.pawRight})`;
    look.beansLeft.style.visibility = cat.beansLeft ? "inherit" : "hidden";
    look.beansRight.style.visibility = cat.beansRight ? "inherit" : "hidden";
    look.svg.classList.toggle("is-excited", cat.excited);
  }
}

function applyBurst(t) {
  const fired = [TURN + POP_SPAN * 0.5, MIDNIGHT].findLast((at) => at <= t);
  const burst = burstSince(fired === undefined ? -1 : t - fired);
  stage.burst.svg.style.visibility = burst.showing && t < END ? "visible" : "hidden";
  const point = (angle, distance) => {
    const radians = (angle * Math.PI) / 180;
    return [BURST_CENTRE.x + Math.cos(radians) * distance * BURST_SCALE, BURST_CENTRE.y + Math.sin(radians) * distance * BURST_SCALE];
  };
  burst.lines.forEach((line, i) => {
    const element = stage.burst.lines[i];
    const [x1, y1] = point(line.angle, line.tail);
    const [x2, y2] = point(line.angle, line.head);
    element.setAttribute("x1", x1);
    element.setAttribute("y1", y1);
    element.setAttribute("x2", x2);
    element.setAttribute("y2", y2);
    element.setAttribute("stroke-width", line.width * 0.55);
    element.setAttribute("opacity", line.head - line.tail > 0.5 ? 1 : 0);
  });
  const [cx, cy] = point(burst.dot.angle, burst.dot.radius);
  stage.burst.dot.setAttribute("cx", cx);
  stage.burst.dot.setAttribute("cy", cy);
  stage.burst.dot.setAttribute("r", burst.dot.size * 0.6);
}

function applyToast(t) {
  const shown = t >= ACHIEVEMENT.t && t < ACHIEVEMENT.until;
  stage.toast.style.visibility = shown ? "visible" : "hidden";
  const slide = 1 - easeOutBack((t - ACHIEVEMENT.t) / 0.45, 1.6);
  const leave = clamp01((t - (ACHIEVEMENT.until - 0.3)) / 0.3);
  stage.toast.style.transform = `translateX(${(slide * 700).toFixed(1)}px)`;
  stage.toast.style.opacity = String(1 - leave);
  const ring = t - ACHIEVEMENT.t - 0.25;
  const wiggle = ring > 0 && ring < 0.7 ? Math.sin(ring * 30) * 10 * Math.exp(-ring / 0.2) : 0;
  stage.toastArt.style.transform = `rotate(${wiggle.toFixed(2)}deg)`;
}

function applyEndCard(t) {
  const on = t >= END;
  stage.endCard.style.visibility = on ? "visible" : "hidden";
  const open = smooth((t - END) / 0.55);
  stage.endCard.style.clipPath = `circle(${(open * 1250).toFixed(1)}px at 50% 32%)`;
  const b = END_BEATS;
  const pop = easeOutBack((t - b.cat) / 0.45, 2.2);
  const hopAge = (t - b.hop) / 0.6;
  const hop = hopAge > 0 && hopAge < 1 ? Math.sin(Math.PI * hopAge) * 34 : 0;
  stage.endCat.style.transform = `translateY(${-hop.toFixed(2)}px) scale(${pop.toFixed(4)})`;
  const rise = (el, at) => {
    const x = easeOut((t - at) / 0.4);
    el.style.opacity = String(x);
    el.style.transform = `translateY(${((1 - x) * 30).toFixed(1)}px)`;
  };
  rise(stage.endTitle, b.title);
  rise(stage.endLine, b.line);
  rise(stage.endUrl, b.url);
}

// ---------------------------------------------------------------- setup

function renderLines() {
  const box = document.getElementById("lines");
  return LINES.map((line) => {
    const element = document.createElement("div");
    element.className = `line ${line.kind}`;
    box.append(element);
    if (line.kind === "heading") {
      element.textContent = line.text;
      return {};
    }
    if (line.kind === "placeholder") {
      for (const width of [520, 260, 380]) {
        const bar = document.createElement("i");
        bar.style.width = `${width}px`;
        element.append(bar);
      }
      return {};
    }
    const text = document.createElement("span");
    const caret = document.createElement("span");
    caret.className = "caret";
    element.append(text, caret);
    return { text, caret };
  });
}

/** prefixWidths[line][n]: the width of the first n characters of each typed line, measured in its own font. */
function measurePrefixes() {
  const probe = document.createElement("div");
  probe.className = "line typed";
  probe.style.cssText = "position:absolute;visibility:hidden;left:0;top:0";
  const span = document.createElement("span");
  probe.append(span);
  document.getElementById("lines").append(probe);
  const widths = LINES.map((line) => {
    if (line.kind !== "typed") return [0];
    return Array.from({ length: line.text.length + 1 }, (_, n) => {
      span.textContent = line.text.slice(0, n);
      return span.getBoundingClientRect().width;
    });
  });
  probe.remove();
  return widths;
}

function renderStars() {
  const svg = document.getElementById("stars");
  const next = noise(2024);
  for (let i = 0; i < 46; i++) {
    const star = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    star.setAttribute("class", "star");
    star.setAttribute("cx", ((next() + 1) / 2) * 1920);
    star.setAttribute("cy", ((next() + 1) / 2) * 620);
    star.setAttribute("r", 1.6 + ((next() + 1) / 2) * 2.6);
    star.setAttribute("opacity", 0.45 + ((next() + 1) / 2) * 0.5);
    svg.append(star);
  }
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

/** The scene cat twice: plain, and wearing the achievement's accessory. */
function renderLooks() {
  const rig = document.getElementById("cat-rig");
  return Promise.all([false, true].map(async (headphones) => {
    const element = document.createElement("div");
    element.className = "look";
    rig.append(element);
    const outfit = headphones ? { [ACHIEVEMENT.slot]: ACHIEVEMENT.id } : {};
    const svg = await renderCat(element, { cat: END_CARD.cat, outfit }, headphones ? "cat-hp" : "cat-plain", "assets/");
    const pawLeft = svg.querySelector(".cat-paw-left");
    const pawRight = svg.querySelector(".cat-paw-right");
    const beansLeft = svg.querySelector('[id$="pads-left"]');
    const beansRight = svg.querySelector('[id$="pads-right"]');
    if (!pawLeft || !pawRight || !beansLeft || !beansRight) throw new Error("cat artwork is missing paws or toe beans");
    return { headphones, element, svg, pawLeft, pawRight, beansLeft, beansRight };
  }));
}

/** The accessory's own artwork in the toast, cropped to its drawing. */
async function renderToastArt() {
  const response = await fetch(`assets/accessories/${ACHIEVEMENT.id}.svg`);
  if (!response.ok) throw new Error(`could not load the ${ACHIEVEMENT.id} artwork`);
  const svg = new DOMParser().parseFromString(await response.text(), "image/svg+xml").documentElement;
  svg.querySelectorAll("title, desc").forEach((node) => node.remove());
  svg.querySelectorAll("[id]").forEach((node) => node.removeAttribute("id"));
  svg.removeAttribute("width");
  svg.removeAttribute("height");
  const holder = document.getElementById("toast-art");
  holder.append(document.importNode(svg, true));
  const live = holder.querySelector("svg");
  const box = live.getBBox();
  const side = Math.max(box.width, box.height) * 1.35;
  live.setAttribute("viewBox", `${box.x + box.width / 2 - side / 2} ${box.y + box.height / 2 - side / 2} ${side} ${side}`);
}

function assertDurations() {
  for (const id of ["root", "scene", "soundtrack"]) {
    if (Number(document.getElementById(id)?.dataset.duration) !== DURATION) {
      throw new Error(`#${id} must have data-duration="${DURATION}" (DURATION in latenight.mjs)`);
    }
  }
}

function assertFits(elements) {
  for (const element of elements) {
    const width = element.getBoundingClientRect().width;
    if (width > MAX_WIDTH) throw new Error(`"${element.textContent}" is ${Math.ceil(width)} px wide; at most ${MAX_WIDTH} px fits`);
  }
}

async function setup() {
  assertDurations();
  const captions = CAPTIONS.map((caption) => {
    const p = document.createElement("p");
    p.className = "caption";
    p.textContent = caption.text;
    document.getElementById("captions").append(p);
    return p;
  });
  stage = {
    camera: document.getElementById("camera"),
    world: document.getElementById("world"),
    cool: document.getElementById("cool"),
    warm: document.getElementById("warm"),
    vignette: document.getElementById("vignette"),
    clock: document.getElementById("clock-time"),
    clockWidget: document.getElementById("clock"),
    linesBox: document.getElementById("lines"),
    lines: renderLines(),
    catFollow: document.getElementById("cat-follow"),
    catRig: document.getElementById("cat-rig"),
    catGlow: document.getElementById("cat-glow"),
    burst: renderBurst(),
    toast: document.getElementById("toast"),
    toastArt: document.getElementById("toast-art"),
    captions,
    closing: document.getElementById("closing"),
    closingLine: document.getElementById("closing-line"),
    endCard: document.getElementById("end-card"),
    endCat: document.getElementById("end-cat"),
    endTitle: document.getElementById("end-title"),
    endLine: document.getElementById("end-line"),
    endUrl: document.getElementById("end-url"),
    looks: [],
    prefixWidths: [],
  };
  stage.closingLine.textContent = CLOSING.text;
  stage.endTitle.textContent = END_CARD.title;
  stage.endLine.textContent = END_CARD.line;
  stage.endUrl.textContent = END_CARD.url;
  document.getElementById("toast-title").textContent = ACHIEVEMENT.title;
  document.getElementById("toast-line").textContent = `New accessory: ${ACHIEVEMENT.accessory}`;
  renderStars();
  await Promise.all([document.fonts.load('800 160px "Nunito"'), document.fonts.load('700 160px "Nunito"')]);
  if (!document.fonts.check('800 72px "Nunito"')) throw new Error("Nunito did not load");
  const [looks] = await Promise.all([
    renderLooks(),
    renderCat(stage.endCat, { cat: END_CARD.cat, outfit: { [ACHIEVEMENT.slot]: ACHIEVEMENT.id } }, "end-cat", "assets/"),
    renderToastArt(),
  ]);
  stage.looks = looks;
  stage.prefixWidths = measurePrefixes();
  assertFits([...captions, stage.closingLine]);
  if (presses().length === 0) throw new Error("no key presses");
}

async function main() {
  await setup();
  const tl = gsap.timeline({ paused: true });
  let current = 0;
  const clock = {
    get t() { return current; },
    set t(value) { current = value; applyFrame(value); },
  };
  tl.fromTo(clock, { t: 0 }, { t: DURATION, duration: DURATION, ease: "none" }, 0);
  applyFrame(0);
  window.__timelines = window.__timelines || {};
  window.__timelines[COMPOSITION_ID] = tl;
}

main().catch((error) => {
  console.error(error);
  throw error;
});
