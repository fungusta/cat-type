import assert from "node:assert/strict";
import { test } from "node:test";
import { workdayMusic } from "../src/music.mjs";
import { SAMPLE_RATE } from "../src/timeline.mjs";

test("the workday music fills the whole ad, quietly and without broken samples", () => {
  const duration = 45;
  const out = workdayMusic({ duration, end: 41.16, hop: 43.16 });
  assert.equal(out.length, Math.round(duration * SAMPLE_RATE));
  let peak = 0;
  for (const sample of out) {
    assert.ok(Number.isFinite(sample));
    peak = Math.max(peak, Math.abs(sample));
  }
  assert.ok(peak > 0.05 && peak < 0.6, `peak ${peak}`);
  // Still playing in the last bar before the end card, not run out of arrangement.
  const lastBar = out.subarray(Math.round(39.5 * SAMPLE_RATE), Math.round(41 * SAMPLE_RATE));
  assert.ok(lastBar.some((sample) => Math.abs(sample) > 0.02));
});
