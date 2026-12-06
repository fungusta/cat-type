# Advert burst lines, fewer words, gentler typing — design

Status: approved by Peter, 2026-12-05. Builds on `2026-12-05-advert-pop-out-design.md`.

## Intent

Peter found the typing too harsh and wanted fewer words so the few that remain land harder,
plus comic-style lines bursting out when the cat appears.

## Decisions (Peter's)

- **Burst lines:** when the cat lands (1.18 s), about 8 short dark strokes shoot out around it
  and fade within about a third of a second.
- **Typed line:** "Type with a friend." replaces "Brighten up your day, one key at a time.",
  at about 110 px instead of 72 px. The three word cards stay as they are.
- **Fewer, gentler clicks:** 19 key presses on the typed line instead of 40 at an unhurried
  pace; about 6 a second in the unlock scene (was ~13) and about 4 a second in the stats
  scene (was 7.5); each click with its sharp top end rounded off, a softer start, and a lower
  volume.

## Consequences Peter accepted

- The cat's excited face no longer comes from fast bursts of typing; it still shows for the
  hello smile and on each space.
- Everything else stays: 27 s, same scenes and timings, same branch `advert-pop-out`.

## Approaches (Claude's calls)

- Clicks are softened in code at build time (a gentle low-pass filter and a short fade-in),
  not by re-exporting the recordings, so the original files stay as they are and the
  amount of softening is one constant to tune.
- The burst lines are a small inline SVG positioned with the cat, animated by GSAP from the
  landing beat, so they follow the cat's spot but not its squash.
- Excitement rules stay as they are; the gentler rhythm simply never meets the fast-run rule.

## Non-goals

- No new sound files or downloads; no change to the word cards, the end card or scene times.
