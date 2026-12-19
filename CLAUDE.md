# Cat Type

Product words, the website's intent and the settings design language live in
[`CONTEXT.md`](CONTEXT.md). Use its terms in code, copy and release notes.

## User flow diagrams

Whenever a change alters a user flow, update the flow diagram in the same
change. A flow changes when a screen, menu item, button, notification or
message is added, removed, reworded or moved, or when a step leads somewhere
new, error paths included. Restyling alone counts only if the pictures no
longer look like the app.

| Platform | Diagram on claude.ai | Source |
|---|---|---|
| Mac and website | "Cat Type user flows" | `docs/user-flows/`: steps and arrows in `flows.js`, pictures in `shots/` |
| Windows | "Cat Type — Windows user flows" | `scripts/flowmap/`: layout in `build_board.py`, pictures from the `*_scenes.py` scripts |

1. Update every platform the change touches: steps, arrows, captions, click
   rings and the version shown.
2. Retake the affected pictures from the running code with sample data, never
   a real profile. `scripts/preview_macos_ui.py` renders the Mac windows; the
   Windows scripts need a Windows PC.
3. Look at the changed flow on the board, then update the claude.ai copy.
   Update the existing diagram; don't make a new one.
4. If part of it can't be done here, such as Windows pictures on a Mac, say
   which flows are out of date in the pull request and to the user.

Never show secret rewards, gifts or real unlock codes in a diagram.

## Commits and releases

Every push to `main` that contains a releasable commit ships a release on its
own: semantic-release picks the version from Conventional Commit types, the
release workflow builds every platform, and only then tags, publishes the
GitHub Release and adds the entry to `releases/log.json` and the website.

| Commit type | Release |
|---|---|
| `feat!:`, `fix!:` or a `BREAKING CHANGE:` footer | major (1.4.2 → 2.0.0) |
| `feat:` | minor (1.4.2 → 1.5.0) |
| `fix:`, `perf:` | patch (1.4.2 → 1.4.3) |
| `docs`, `test`, `ci`, `refactor`, `style`, `build`, `chore` | no release |

- A change people will notice must be `feat` or `fix` to ship.
  `style(macos): restyle…` on its own does not release.
- Never write `release: prepare vX` commits, bump version files, push `v*`
  tags or create GitHub Releases by hand. The workflow does all of that.

## Release notes

Write the release note when you make the change, while you know it best.

- **Pull request:** if any commit (or the title, when squash-merging) is
  `feat`, `fix`, `perf` or breaking, the description needs a
  `## Release note` section (the template has it). Otherwise write `none`.
  The "Release note" check enforces this.
- **Direct push to `main`:** end the body of the releasable commit with a
  block that starts with a line `Release-Note:`, before any trailers such as
  `Co-Authored-By:`.

Shape and hard limits, by the size of the release:

| Size | What to write | Limits |
|---|---|---|
| fix | one sentence | 100 characters |
| feature | a headline line, then 1–3 `- ` points | headline 60; points 90 each |
| breaking | a headline line, one summary line, then 2–5 `- ` points | headline 60; summary 240; points 90 each |

Example, for a fix:

```text
Release-Note:
Update checks work again on every Mac.
```

Voice: calm, plain and user-facing ("copy voice" in `CONTEXT.md`). Say what
changed for the person using Cat Type, not how it was done. No internal names
such as Tk, SwiftUI bridge, CI or refactor. Never name or hint at secret
rewards, and don't mention Linux (the website offers Windows and Mac only).
A missing note never blocks a release, but the log then falls back to
"Bug fixes and small improvements." or the commit subjects.
