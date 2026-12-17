import test from "node:test";
import assert from "node:assert/strict";
import { ARRIVE_BEATS, ENTER_BEATS, burstAt, CARDS, DURATION, END_BEATS, LOOKS, LOOK_CHANGES, SCENES, STATS, TYPED_TEXT, UNLOCKS, cardsIn, cutDuration, cutTime, frameState, fullTime, pawFor, presses, soundCues } from "../src/timeline.mjs";

const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} vs ${b}`);

test("pawFor follows the app's keyboard split", () => {
  assert.equal(pawFor("B"), "left");
  assert.equal(pawFor("u"), "right");
  assert.equal(pawFor(","), "right");
  assert.equal(pawFor(" "), "both");
  assert.equal(pawFor("é"), "alternate");
});

test("the typed sentence gets one press per character, speeding up", () => {
  const typed = presses().filter((p) => p.scene === "type");
  assert.equal(typed.length, TYPED_TEXT.length);
  assert.equal(typed.map((p) => p.char).join(""), TYPED_TEXT);
  near(typed[0].t, 2.3);
  near(typed.at(-1).t, 4.3);
  const gaps = typed.slice(1).map((p, i) => p.t - typed[i].t);
  assert.ok(gaps.every((gap, i) => i === 0 || gap < gaps[i - 1]));
  assert.ok(gaps.at(-1) > 0.05);
});

test("typing starts hesitant and visibly picks up speed, like a person finding their rhythm", () => {
  const typed = presses().filter((p) => p.scene === "type");
  const gaps = typed.slice(1).map((p, i) => p.t - typed[i].t);
  assert.ok(gaps[0] >= 2 * gaps.at(-1), `first gap ${gaps[0]} vs last ${gaps.at(-1)}`);
  // Most of the speed-up happens in the first word, then the pace settles.
  const firstWord = TYPED_TEXT.indexOf(" ");
  assert.ok(gaps[0] - gaps[firstWord] > 0.6 * (gaps[0] - gaps.at(-1)), "speed-up should land early");
});

test("a paw goes down on its key and comes back up within 0.16 s", () => {
  assert.equal(frameState(2.3).pawLeft, 1);
  assert.equal(frameState(2.3).pawRight, 0);
  near(frameState(2.3 + 0.12).pawLeft, 0.5);
  assert.equal(frameState(2.29).pawLeft, 0);
});

test("space taps both paws and the face stays calm while typing", () => {
  const space = presses().find((p) => p.paw === "both");
  const state = frameState(space.t);
  assert.deepEqual([state.pawLeft, state.pawRight, state.excited], [1, 1, false]);
});

test("the only excited faces are the hello smile and the proud smile after Enter", () => {
  for (let frame = 0; frame < 27 * 60; frame++) {
    const t = frame / 60;
    const smiling = (t >= ARRIVE_BEATS.smile && t < ARRIVE_BEATS.smileEnd) || (t >= ENTER_BEATS.smile && t < ENTER_BEATS.smileEnd);
    assert.equal(frameState(t).excited, smiling, `frame ${frame}`);
  }
});

test("the cat stays calm between keys", () => {
  assert.equal(frameState(2.35).excited, false);
  assert.equal(frameState(1).excited, false);
});

test("the sentence fills in and stays", () => {
  assert.equal(frameState(2.29).typedChars, 0);
  assert.equal(frameState(2.3).typedChars, 1);
  assert.equal(frameState(6.9).typedChars, TYPED_TEXT.length);
});

test("looks change on schedule outside the customise scene", () => {
  const looks = [0, 8.59, 13.5, 15.0, 17.5, 24].map((t) => frameState(t).look);
  assert.deepEqual(looks, ["plain", "plain", "plain", "party", "crownWings", "brand"]);
  for (const { look } of LOOK_CHANGES) assert.ok(LOOKS[look], look);
});

const [customiseFrom, customiseTo] = SCENES.customise;
const customiseChanges = LOOK_CHANGES.filter((change) => change.t > customiseFrom && change.t < customiseTo);

test("the customise scene changes look slow to fast, exponentially", () => {
  assert.ok(customiseChanges.length >= 14, `${customiseChanges.length} changes`);
  const gaps = customiseChanges.slice(1).map((change, i) => change.t - customiseChanges[i].t);
  const ratios = gaps.slice(1).map((gap, i) => gap / gaps[i]);
  assert.ok(ratios.every((r) => r < 1 && Math.abs(r - ratios[0]) < 1e-9), ratios.join(","));
  assert.ok(gaps[0] >= 0.5 && gaps.at(-1) <= 0.1, `${gaps[0]} → ${gaps.at(-1)}`);
  assert.ok(customiseChanges.at(-1).t <= customiseTo - 0.3, "the last look holds a moment");
});

test("the customise scene shows many different cats and outfits", () => {
  const looks = customiseChanges.map((change) => LOOKS[change.look]);
  assert.ok(new Set(looks.map((look) => look.cat)).size >= 5);
  const outfits = looks.map((look) => JSON.stringify(look.outfit));
  assert.equal(new Set(outfits).size, outfits.length, "an outfit repeats");
  assert.ok(looks.every((look) => Object.keys(look.outfit).length > 0), "every look wears something");
  assert.ok(looks.slice(1).every((look, i) => look.cat !== looks[i].cat), "the same cat twice in a row");
});

test("the counter reaches each target as its outfit unlocks", () => {
  assert.equal(frameState(14).counter, 0);
  assert.equal(frameState(15.0).counter, 50000);
  assert.equal(frameState(16.2).counter, 100000);
  assert.equal(frameState(26).counter, 500000);
  assert.deepEqual(frameState(14.99).unlocked, []);
  assert.deepEqual(frameState(17.4).unlocked, ["party-hat", "crown", "dragon-wings"]);
});

test("stats count up and bars grow one after another", () => {
  assert.deepEqual(frameState(19.4).stats, { today: 0, last7: 0, allTime: 0 });
  assert.deepEqual(frameState(22).stats, { today: 1440, last7: 10500, allTime: 510500 });
  assert.deepEqual(frameState(19.5).bars, [0, 0, 0, 0, 0, 0, 0]);
  near(frameState(22).bars[5], 1);
  near(frameState(22).bars[0], 1180 / 2060);
  assert.ok(frameState(19.8).bars[0] > 0 && frameState(19.8).bars[1] === 0);
});

test("frameState is a pure function of time", () => {
  const first = frameState(3.21);
  frameState(20);
  assert.deepEqual(frameState(3.21), first);
});

test("every press has a sound cue at the same time", () => {
  const cues = soundCues();
  for (const press of presses()) {
    assert.ok(cues.some((cue) => cue.t === press.t && /^(key-[1-6]|space)$/.test(cue.sound)), `press at ${press.t}`);
  }
});

test("scene sounds sit on their beats and inside the video", () => {
  const at = (sound) => soundCues().filter((cue) => cue.sound === sound).map((cue) => cue.t);
  const [customiseFrom, customiseTo] = SCENES.customise;
  assert.deepEqual(at("whoosh"), CARDS.map((card) => card.start));
  assert.deepEqual(at("swap"), LOOK_CHANGES.filter((change) => change.t > customiseFrom && change.t < customiseTo).map((change) => change.t));
  assert.deepEqual(at("chime"), UNLOCKS.map((unlock) => unlock.t));
  assert.deepEqual(at("pop"), [ARRIVE_BEATS.land, ENTER_BEATS.enter, END_BEATS.cat]);
  assert.equal(at("tick").length, 7);
  assert.ok(soundCues().every((cue) => cue.t >= 0 && cue.t <= DURATION - 0.7 && cue.gain > 0 && cue.gain <= 1));
});

test("the counter shows each unlock's target at its moment", () => {
  for (const unlock of UNLOCKS) assert.equal(frameState(unlock.t).counter, unlock.target, unlock.id);
});

test("today and last 7 days follow from the bars", () => {
  assert.equal(STATS.today, STATS.week.at(-1));
  assert.equal(STATS.last7, STATS.week.reduce((sum, value) => sum + value, 0));
});

test("the arrival beats run in order and finish before typing", () => {
  const b = ARRIVE_BEATS;
  const order = [b.rise, b.peak, b.land, b.rest, b.blink, b.smile, b.smileEnd];
  assert.ok(order.every((t, i) => i === 0 || t > order[i - 1]), order.join(","));
  const firstKey = presses().find((p) => p.scene === "type").t;
  assert.ok(b.rest <= firstKey && b.smileEnd <= firstKey);
  assert.equal(b.rise, 0.9);
});

test("the arrival pop lands with the cat", () => {
  const pops = soundCues().filter((cue) => cue.sound === "pop").map((cue) => cue.t);
  assert.ok(pops.includes(ARRIVE_BEATS.land));
  assert.ok(!pops.some((t) => t < ARRIVE_BEATS.land));
});

test("the cat smiles hello before typing", () => {
  assert.equal(frameState(ARRIVE_BEATS.smile - 0.01).excited, false);
  assert.equal(frameState(ARRIVE_BEATS.smile).excited, true);
  assert.equal(frameState((ARRIVE_BEATS.smile + ARRIVE_BEATS.smileEnd) / 2).excited, true);
  assert.equal(frameState(ARRIVE_BEATS.smileEnd).excited, false);
});

test("gentle typing never makes a fast run", () => {
  const all = presses();
  for (let i = 4; i < all.length; i++) {
    const sameScene = all.slice(i - 4, i + 1).every((p) => p.scene === all[i].scene);
    if (sameScene) assert.ok(all[i].t - all[i - 4].t >= 0.34, `fast run ending at ${all[i].t}`);
  }
});

test("the typed line is the short one", () => {
  assert.equal(TYPED_TEXT, "Type with a friend.");
});

test("key clicks are quieter than the scene sounds", () => {
  const keys = soundCues().filter((c) => /^(key-\d|space)$/.test(c.sound));
  assert.ok(keys.every((c) => c.gain <= 0.55), "a key click is too loud");
});

test("the cat types at a natural pace, then the line holds", () => {
  const rate = (scene) => {
    const keys = presses().filter((p) => p.scene === scene);
    return (keys.length - 1) / (keys.at(-1).t - keys[0].t);
  };
  assert.ok(rate("type") >= 8 && rate("type") <= 11, `typed ${rate("type")}/s`);
  assert.ok(rate("unlock") >= 7 && rate("unlock") <= 9, `unlock ${rate("unlock")}/s`);
  assert.ok(rate("track") >= 4.5 && rate("track") <= 6, `track ${rate("track")}/s`);
  assert.ok(presses().filter((p) => p.scene === "type").at(-1).t <= 4.5);
});

const land = ARRIVE_BEATS.land;

test("burst lines spring out at the landing and are gone soon after", () => {
  assert.equal(burstAt(land - 0.01).showing, false);
  const mid = burstAt(land + 0.1);
  assert.equal(mid.showing, true);
  assert.equal(mid.lines.length, 6);
  assert.ok(mid.lines.every((line) => line.head > line.tail && line.width > 0));
  assert.equal(burstAt(land + 0.45).showing, false);
});

test("burst lines draw on from the cat and trail outward", () => {
  const early = burstAt(land + 0.04).lines[1];
  const late = burstAt(land + 0.2).lines[1];
  assert.ok(late.head > early.head && late.tail > early.tail);
  assert.ok(late.width < early.width);
});

test("the middle line of each group leads", () => {
  const { lines } = burstAt(land + 0.05);
  assert.ok(lines[1].head > lines[0].head && lines[1].head > lines[2].head);
  assert.ok(lines[4].head > lines[3].head && lines[4].head > lines[5].head);
});

test("the burst is two mirrored groups of three above the head", () => {
  const angles = burstAt(land + 0.1).lines.map((line) => line.angle);
  assert.equal(angles.filter((a) => a < -90).length, 3);
  assert.equal(angles.filter((a) => a > -90).length, 3);
  assert.ok(angles.every((a) => a < 0 && a > -180));
  const mirrored = angles.map((a) => -180 - a).sort((x, y) => x - y);
  assert.deepEqual(mirrored, [...angles].sort((x, y) => x - y));
});

test("a sparkle dot pops above the head with the burst", () => {
  assert.equal(burstAt(land - 0.01).dot.size, 0);
  assert.ok(burstAt(land + 0.15).dot.size > 0);
  assert.equal(burstAt(land + 0.45).dot.size, 0);
  assert.equal(burstAt(land + 0.15).dot.angle, -90);
});

test("each paw's toe beans hide only while that paw is down", () => {
  const first = presses().find((p) => p.scene === "type");
  assert.equal(first.paw, "left");
  const down = frameState(first.t);
  assert.deepEqual([down.beansLeft, down.beansRight], [false, true]);
  const rising = frameState(first.t + 0.15);
  assert.equal(rising.beansLeft, true);
  const before = frameState(1.0);
  assert.deepEqual([before.beansLeft, before.beansRight], [true, true]);
  const space = presses().find((p) => p.paw === "both");
  const both = frameState(space.t);
  assert.deepEqual([both.beansLeft, both.beansRight], [false, false]);
});

test("the full cut is the whole advert, unchanged", () => {
  assert.equal(cutDuration("full"), DURATION);
  for (const t of [0, 5, 18.5, 26.9]) assert.equal(fullTime("full", t), t);
  assert.deepEqual(soundCues("full"), soundCues());
  assert.deepEqual(cardsIn("full"), CARDS);
});

test("the short cut leaves out the track card and stats scene", () => {
  assert.equal(cutDuration("short"), DURATION - 5);
  assert.equal(fullTime("short", 17.99), 17.99);
  assert.equal(fullTime("short", 18), SCENES.end[0]);
  assert.equal(fullTime("short", cutDuration("short")), DURATION);
  assert.equal(cutTime("short", 20), null);
  assert.equal(cutTime("short", END_BEATS.cat), END_BEATS.cat - 5);
  assert.deepEqual(cardsIn("short").map((card) => card.id), ["card-customise", "card-unlock"]);
});

test("the short cut's sounds are the full cut's, minus the stats scene, moved up", () => {
  const short = soundCues("short");
  const kept = soundCues().filter((cue) => cue.t < SCENES.cardTrack[0] || cue.t >= SCENES.end[0]);
  assert.equal(short.length, kept.length);
  short.forEach((cue, i) => assert.deepEqual(cue, { ...kept[i], t: cutTime("short", kept[i].t) }));
  assert.ok(!short.some((cue) => cue.sound === "tick" || cue.sound === "whoosh" && cue.t >= 18 - 1e-9));
  assert.deepEqual(short.filter((cue) => cue.sound === "pop").map((cue) => cue.t), [ARRIVE_BEATS.land, ENTER_BEATS.enter, END_BEATS.cat - 5]);
});

test("unknown cuts are refused", () => {
  assert.throws(() => cutDuration("long"), /unknown cut "long"/);
  assert.throws(() => soundCues("long"), /unknown cut "long"/);
});

test("after typing, the cat presses Enter with both paws before the first card", () => {
  const typed = presses().filter((p) => p.scene === "type");
  const enter = presses().filter((p) => p.scene === "enter");
  assert.equal(enter.length, 1);
  assert.equal(enter[0].t, ENTER_BEATS.enter);
  assert.equal(enter[0].paw, "both");
  assert.ok(enter[0].t - typed.at(-1).t >= 0.4 && enter[0].t - typed.at(-1).t <= 0.7, "Enter comes about half a second after the last key");
  const state = frameState(ENTER_BEATS.enter);
  assert.deepEqual([state.pawLeft, state.pawRight], [1, 1]);
  assert.equal(state.typedChars, TYPED_TEXT.length, "Enter types no character");
});

test("the proud smile, then the idle blink, fill the hold before the first card", () => {
  const b = ENTER_BEATS;
  const order = [b.enter, b.smile, b.smileEnd, b.blink];
  assert.ok(order.every((t, i) => i === 0 || t > order[i - 1]), order.join(","));
  assert.ok(b.blink + 0.16 <= CARDS[0].start - 0.3, "the blink finishes before the card swell");
});

test("burst lines spring out again when the cat presses Enter", () => {
  const enter = ENTER_BEATS.enter;
  assert.equal(burstAt(enter - 0.01).showing, false);
  const mid = burstAt(enter + 0.1);
  assert.equal(mid.showing, true);
  const landing = burstAt(ARRIVE_BEATS.land + 0.1);
  mid.lines.forEach((line, i) => {
    for (const key of ["angle", "tail", "head", "width"]) assert.ok(Math.abs(line[key] - landing.lines[i][key]) < 1e-6, `line ${i} ${key}`);
  });
  assert.ok(Math.abs(mid.dot.size - landing.dot.size) < 1e-6, "the same burst as the landing");
  assert.equal(burstAt(enter + 0.45).showing, false);
});

test("Enter sounds like the space bar with a soft pop, quieter than the landing", () => {
  const cues = soundCues().filter((cue) => cue.t === ENTER_BEATS.enter);
  assert.deepEqual(cues.map((cue) => cue.sound).sort(), ["pop", "space"]);
  const pop = (t) => soundCues().find((cue) => cue.sound === "pop" && cue.t === t).gain;
  assert.ok(pop(ENTER_BEATS.enter) < pop(ARRIVE_BEATS.land));
});
