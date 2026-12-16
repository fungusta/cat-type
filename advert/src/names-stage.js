// The names video's page: draws "Type with <name>." and the big cat from namesFrame (names.mjs)
// for any time, and adds the moves (the cat's arrival, the squash on each swap, the end card's pops
// and wave hop) to a paused GSAP timeline the renderer seeks frame by frame, as stage.js does.

import { renderCat } from "../../site/js/cat.js";
import { burstSince } from "./timeline.mjs";
import { NAMES, NAMES_BEATS, NAMES_DURATION, NAMES_END, NAMES_LINE, namesFrame } from "./names.mjs";

// Where the burst lines spread from (px, stage coordinates), as in stage.js.
const BURST_CENTRE = { x: 960, y: 500 };
// The widest the line may be (px): the frame less a margin each side.
const LINE_MAX = 1920 - 2 * 120;

let stage = {};

/** Sets every namesFrame-driven property for time t. Reads no previous DOM state. */
export function applyFrame(t) {
  const state = namesFrame(t);
  for (const look of stage.looks) look.element.style.visibility = look.cat === state.riseCat ? "visible" : "hidden";
  stage.catSpot.style.visibility = state.endCard ? "hidden" : "visible";
  stage.word.textContent = state.name ?? NAMES[0].name;
  stage.line.style.visibility = state.endCard ? "hidden" : "visible";
  stage.endCard.style.visibility = state.endCard ? "visible" : "hidden";
  applyBurst(t);
}

function applyBurst(t) {
  const burst = burstSince(t - NAMES_BEATS.swaps[0]);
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
    element.setAttribute("stroke-width", line.width);
    element.setAttribute("opacity", line.head - line.tail > 0.5 ? 1 : 0);
  });
  const [cx, cy] = point(burst.dot.angle, burst.dot.radius);
  stage.burst.dot.setAttribute("cx", cx);
  stage.burst.dot.setAttribute("cy", cy);
  stage.burst.dot.setAttribute("r", burst.dot.size);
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

/** One big .look per cat in #cat-rig, and one small cat with its name per cat in the end card's row. */
function renderCats() {
  const rig = document.getElementById("cat-rig");
  const row = document.getElementById("row");
  return Promise.all(NAMES.map(async ({ name, cat }) => {
    const element = document.createElement("div");
    element.className = "look";
    rig.append(element);
    const item = document.createElement("li");
    item.className = "row-cat";
    item.dataset.cat = cat;
    item.innerHTML = '<div class="row-art"></div><p class="row-name"></p>';
    item.querySelector(".row-name").textContent = name;
    row.append(item);
    await Promise.all([renderCat(element, { cat }, `big-${cat}`, "assets/"), renderCat(item.querySelector(".row-art"), { cat }, `row-${cat}`, "assets/")]);
    return { cat, element };
  }));
}

/** Throws, naming it, if any name makes the line wider than the frame allows. */
function assertLineFits() {
  for (const { name } of NAMES) {
    stage.word.textContent = name;
    const width = stage.line.getBoundingClientRect().width;
    if (width > LINE_MAX) throw new Error(`"${NAMES_LINE} ${name}." is ${Math.ceil(width)} px wide; at most ${LINE_MAX} px fits`);
  }
}

/** Throws unless the root, #scene-stage and #soundtrack each last NAMES_DURATION. */
function assertDurations() {
  for (const id of ["root", "scene-stage", "soundtrack"]) {
    if (Number(document.getElementById(id)?.dataset.duration) !== NAMES_DURATION) {
      throw new Error(`#${id} must have data-duration="${NAMES_DURATION}" (NAMES_DURATION in names.mjs)`);
    }
  }
}

async function setup() {
  assertDurations();
  stage = {
    catSpot: document.getElementById("cat-spot"),
    line: document.getElementById("name-line"),
    word: document.getElementById("name-word"),
    endCard: document.getElementById("end-card"),
    burst: renderBurst(),
    looks: [],
  };
  document.getElementById("name-lead").textContent = NAMES_LINE;
  document.getElementById("end-title").textContent = NAMES_END.title;
  document.getElementById("end-line").textContent = NAMES_END.line;
  document.getElementById("end-url").textContent = NAMES_END.url;
  stage.looks = await renderCats();
  await Promise.all([document.fonts.load('800 160px "Nunito"'), document.fonts.load('700 160px "Nunito"')]);
  if (!document.fonts.check('800 72px "Nunito"')) throw new Error("Nunito did not load");
  assertLineFits();
}

function frameDriver(tl) {
  let current = 0;
  const clock = {
    get t() { return current; },
    set t(value) { current = value; applyFrame(value); },
  };
  tl.fromTo(clock, { t: 0 }, { t: NAMES_DURATION, duration: NAMES_DURATION, ease: "none" }, 0);
}

/** A quick squeeze and settle that starts and ends at rest, as in stage.js. */
function pop(tl, target, at, squeezed, settle, press = 0.07) {
  const quiet = { immediateRender: false };
  tl.fromTo(target, { scaleX: 1, scaleY: 1 }, { ...squeezed, ...quiet, duration: press, ease: "power2.out" }, at);
  tl.fromTo(target, squeezed, { scaleX: 1, scaleY: 1, ...quiet, duration: settle, ease: "back.out(3)" }, at + press);
}

/** Donut springs up stretched, overshoots and lands squashed on the first downbeat as the line rises in. */
function arrive(tl) {
  const quiet = { immediateRender: false };
  const { rise } = NAMES_BEATS;
  const land = NAMES_BEATS.swaps[0];
  const peak = land - 0.1;
  const below = { y: 140, scaleX: 0.6, scaleY: 1.3 };
  const above = { y: -30, scaleX: 0.85, scaleY: 1.15 };
  const landed = { y: 0, scaleX: 1.18, scaleY: 0.82 };
  tl.set("#cat-rig", { ...below }, 0);
  tl.fromTo("#cat-rig", below, { ...above, ...quiet, duration: peak - rise, ease: "power2.out" }, rise);
  tl.fromTo("#cat-rig", above, { ...landed, ...quiet, duration: land - peak, ease: "power2.in" }, peak);
  tl.fromTo("#cat-rig", { scaleX: landed.scaleX, scaleY: landed.scaleY }, { scaleX: 1, scaleY: 1, ...quiet, duration: 0.32, ease: "elastic.out(1, 0.45)" }, land);
  tl.fromTo("#name-line", { y: 40, opacity: 0 }, { y: 0, opacity: 1, ...quiet, duration: 0.25, ease: "power2.out" }, land);
}

/** On each later swap the cat squashes, on the same frame the coat and the name change. */
function swaps(tl) {
  for (const at of NAMES_BEATS.swaps.slice(1)) {
    pop(tl, "#cat-rig", at, { scaleX: 1.12, scaleY: 0.88 }, 0.25);
  }
}

/**
 * The row's cats pop in left to right, the words follow, then the row hops in a wave. The first
 * tween on each element renders its starting state straight away (GSAP's default), so nothing shows
 * early; the hops after it start from where the one before ended.
 */
function endCard(tl) {
  const quiet = { immediateRender: false };
  const b = NAMES_BEATS;
  const arts = [...document.querySelectorAll(".row-art")];
  arts.forEach((art, i) => tl.fromTo(art, { scale: 0 }, { scale: 1, duration: 0.35, ease: "back.out(2.2)" }, b.end + b.stagger * i));
  tl.fromTo(".row-name", { opacity: 0 }, { opacity: 1, duration: 0.3 }, b.end + 0.2);
  tl.fromTo("#end-title", { y: 40, opacity: 0 }, { y: 0, opacity: 1, duration: 0.3, ease: "power2.out" }, b.title);
  tl.fromTo("#end-line", { scale: 0.6, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.35, ease: "back.out(2)" }, b.line);
  tl.fromTo("#end-url", { y: 30, opacity: 0 }, { y: 0, opacity: 1, duration: 0.3, ease: "power2.out" }, b.url);
  // The site's cat-hop (as stage.js's end scene), one cat after another.
  const hop = [
    [0.3, { y: -30, scaleX: 1.03, scaleY: 0.98 }, "power2.out"],
    [0.55, { y: 0, scaleX: 1.02, scaleY: 0.97 }, "power2.in"],
    [0.75, { y: -8, scaleX: 1, scaleY: 1 }, "power1.out"],
    [1, { y: 0, scaleX: 1, scaleY: 1 }, "power1.in"],
  ];
  arts.forEach((art, i) => {
    let from = { y: 0, scaleX: 1, scaleY: 1 };
    let at = 0;
    for (const [until, pose, ease] of hop) {
      tl.fromTo(art, { ...from }, { ...pose, ...quiet, duration: 0.9 * (until - at), ease }, b.hop + b.wave * i + 0.9 * at);
      [from, at] = [pose, until];
    }
  });
}

async function main() {
  await setup();
  const tl = gsap.timeline({ paused: true });
  frameDriver(tl);
  arrive(tl);
  swaps(tl);
  endCard(tl);
  applyFrame(0);
  window.__timelines = window.__timelines || {};
  window.__timelines.names = tl;
}

main().catch((error) => {
  console.error(error);
  throw error;
});
