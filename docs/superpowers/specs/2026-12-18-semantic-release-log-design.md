# Semantic releases and a release log page

## Why

Cat Type ships often (v1.0.36 to v1.0.68 in about three months) but every
version is a patch bump chosen by hand, so `1.0.67` tells nobody whether a
release rebuilt Settings or fixed one bug. Peter wants:

1. **Version numbers that mean something, chosen automatically** from commit
   messages: a breaking change bumps the first number, a feature the middle,
   a fix the last.
2. **A release log on the website** so people can see what changed, grouped
   by release, where bigger releases get more room and smaller ones collapse
   to a line.

## Goals

- Every push to `main` that contains a releasable commit ships a release with
  no manual step: version bump, version files, tag, platform builds, GitHub
  Release, release log entry, website update.
- The bump comes from Conventional Commits, which the repo already uses.
- The release log text is a short, separate **Release note section that
  Claude writes when it opens the pull request** (or in the commit message
  when it pushes straight to `main`), not raw commit subjects and not an API
  call at release time.
- The page is concise and straight to the point. No marketing, no fluff.

## Non-goals

- Changing the build, signing, notarization or smoke-test steps in
  `release.yml`.
- Rewriting the long hand-written notes in `docs/releases/`. They stay as an
  archive; nothing new is added there.
- A release-preview or approval step (Peter chose fully automatic over a
  release pull request).
- Beta releases. Peter: "if I release, I release to everyone." The app's
  `IS_BETA_BUILD` code (Beta bandana reward) stays as-is and switched off;
  it is inert while `False`, and people who earned the bandana keep it.
  Removing that app code is out of scope.

## Anti-goals

- A release log that reads like a commit log or a marketing page.
- A release that half-happens: tag pushed but no build, or build shipped but
  version files not matching (`check_release_version.py` must still pass).
- A release blocked because a note is missing or malformed: the release
  always ships, with fallback text if needed.

## Approaches considered

1. **release-please (release pull request).** Bot keeps a "release vX" PR;
   merging ships. Lets Peter batch fixes and read Claude's text first. Costs
   one click per release.
2. **semantic-release (fully automatic).** Every `feat`/`fix` on `main`
   releases immediately. No clicks; no preview; adds Node tooling.
3. **Custom Python script behind a "Release" button.** No new tools, but
   hand-maintained bump logic and still a click.

**Chosen: semantic-release (2)**, Peter's call. Trade-off accepted: each
merged fix becomes a signed build pushed to users' auto-update, and Claude's
text goes public on merge (Peter sees it in the PR before merging).

## Version rules

semantic-release's `@semantic-release/commit-analyzer` with the
`conventionalcommits` preset:

| Commit | Bump | Example |
|---|---|---|
| `feat!:`, `fix!:` or a `BREAKING CHANGE:` footer | major | 1.4.2 → 2.0.0 |
| `feat:` | minor | 1.4.2 → 1.5.0 |
| `fix:`, `perf:` | patch | 1.4.2 → 1.4.3 |
| `docs`, `test`, `ci`, `refactor`, `style`, `build`, `chore` | none | — |

Scopes (`feat(macos):`) work as today. The old `release: prepare vX` commit
type is retired. Consequence to note in the README: a user-visible change
must be `feat` or `fix` to ship (e.g. `style(macos): restyle…` alone would
not release).

Starting point: the latest tag `v1.0.68`. Tag format stays `v${version}`.
The app's updater (`auto_update._parse_version`) compares numeric tuples, so
1.1.0 and 2.0.0 are ordered correctly.

## Release flow

**Rule: nothing becomes public until every platform build passes.** No tag,
no `log.json` entry on `main`, no GitHub Release and no auto-update until
the whole matrix (build, sign, notarize, staple, smoke tests) is green. A
failed run leaves `main` and the tags untouched; the next push (or a
re-run) tries again with the same computed version.

`release.yml` is reshaped into one pipeline on push to `main` plus
`workflow_dispatch` (re-run). Concurrency group `release`, no
cancel-in-progress, so pushes queue rather than cancel a release mid-way.
Jobs:

1. **plan** (ubuntu)
   - Checkout with full history and tags.
   - `npx semantic-release --dry-run` with a pinned `package.json`/lockfile
     containing only release tooling and
     `@semantic-release/commit-analyzer` (conventionalcommits). Outputs
     `version` and `type` (major/minor/patch). No releasable commit ⇒
     every later job is skipped and the run ends green.
   - `python -m scripts.prepare_release <version> <type>`:
     (a) writes the version into every file checked by
     `check_release_version.py` (`app_version.py`, `CatType.spec`,
     `packaging/CatType.iss`, `packaging/version_info.txt`) and the README
     version mention; (b) collects the release notes (below) for the
     commits since the previous tag, builds the entry and adds it to
     `releases/log.json`.
   - Uploads the changed files as an artifact (`release-files`).
2. **build** (existing 5-runner matrix, steps unchanged) — checks out the
   same `main` commit, downloads and applies `release-files`, then runs the
   existing check-version / test / build / sign / notarize / smoke steps.
   The version check reads the planned version instead of `github.ref_name`.
3. **publish** (ubuntu, needs every build job green)
   - Applies `release-files`, commits `chore(release): v<version> [skip ci]`,
     creates tag `v<version>`, pushes both with `GITHUB_TOKEN`
     (`contents: write`; `main` has no branch protection). If `main` moved
     during the build, the commit is rebased onto it before pushing
     (release files only touch version lines and `log.json`).
   - Creates the GitHub Release with the assets (existing `gh release create`),
     body = the release log entry as markdown, then GitHub's generated notes.
     Always a normal, latest release.
4. **site** — calls `pages.yml` (which gains `workflow_call`), because
   pushes made with `GITHUB_TOKEN` don't trigger other workflows.

Tag pushes no longer trigger releases: the automation is the only way to
release, so the version files, tags and release log can't drift apart. The
`IS_BETA_BUILD` prerelease path is removed from the workflow; every release
goes to everyone.

`build.yml` (PR and `main` CI) is unchanged. Its runs on `main` overlap
with the release build; accepted, not deduplicated.

## Where the words come from: the Release note

Claude writes the user-facing text at the moment it makes the change, when it
knows the change best. No API call, key or cost at release time.

**In a pull request** — a `## Release note` section in the PR description:

```markdown
## Release note
<!-- fix: one sentence. feat: a headline line, then up to 3 "- " points.
     breaking (feat!/fix!): headline, one summary line, up to 5 points.
     Write "none" if nothing changes for people using Cat Type. -->
Update checks work again on every Mac.
```

**Pushed straight to `main`** (no PR, common today: v1.0.67 and v1.0.68 were
direct pushes) — the same text as a trailer-style block at the end of the
commit body, starting with a line `Release-Note:`.

**Shape and hard limits by bump:**

| Bump | Fields | Limits |
|---|---|---|
| patch | `summary` | one sentence, ≤ 100 chars |
| minor | `headline`, `points` | headline ≤ 60 chars; 1–3 points, each ≤ 90 chars |
| major | `headline`, `summary`, `points` | headline ≤ 60; summary ≤ 240 chars; 2–5 points ≤ 90 chars |

**Voice:** calm, plain, user-facing; what changed for the person using
Cat Type, not how. No internal names (Tk, SwiftUI bridge, CI, refactor). Uses
`CONTEXT.md` product words and "copy voice".

**Making sure Claude writes it:**
- New `CLAUDE.md` at the repo root (none exists today) with the rule: every
  PR with a `feat`/`fix`/breaking commit gets a `## Release note` section,
  and every direct push of such a commit gets a `Release-Note:` block; it
  states the format, limits and voice above and points to `CONTEXT.md`.
- New `.github/pull_request_template.md` with the empty section and the
  format comment.
- New check `.github/workflows/release-note.yml` on `pull_request`
  (opened, edited, synchronize, reopened): works out the PR's bump from its
  commits; if it would release, the section must exist, not be "none", and
  fit the limits for that bump; otherwise the section is optional. Fails
  with a message saying exactly what to fix. Shared parsing/validation lives
  in `scripts/release_notes.py`, unit-tested.

**At release time** (`prepare_release`, `scripts/release_notes.py`):
- For each releasable commit since the previous tag, find its merged PR
  (`gh api repos/{repo}/commits/{sha}/pulls`) and read the section from the
  PR body; for commits with no PR, read the `Release-Note:` block from the
  commit body. Deduplicate by PR.
- Combine into one entry for the computed bump: the note from the
  highest-bump source supplies the headline/summary; other notes contribute
  points (their headline or summary line) up to the limit. Several patch
  notes: keep the most recent summary. Order and tie-breaking left to the
  builder; limits always hold.
- **Fallback, never blocking:** no usable note → patch:
  `"Bug fixes and small improvements."`; minor/major: headline
  `"New in v{version}"`, points from `feat` commit subjects with type/scope
  stripped (max 3/5). Emit a workflow warning naming the commits that had
  no note.

## Release log data

`releases/log.json` at repo root (newest first):

```json
[
  {
    "version": "1.1.0",
    "date": "2027-01-05",
    "size": "minor",
    "headline": "…",
    "points": ["…"]
  }
]
```

`size` is `major` | `minor` | `patch`; only the fields that size uses are
present. This file is the single source for the page and the GitHub Release
body.

**Backfill:** entries for v1.0.36–v1.0.68 written once now (by Claude in
the implementing session) from `docs/releases/*.md` and tag dates, same
limits. All are patch bumps by number, but releases that were really feature
releases get `"size": "minor"` so they don't collapse to one line (at least
v1.0.66 and v1.0.67; others judged from their notes). Releases before
v1.0.36 are not listed; the page ends with a link to GitHub Releases for
older versions.

## The page

`site/releases.html`, rendered statically by `scripts/build_site.py` from
`releases/log.json` (no client-side JS). Same header, footer, fonts and
toybox styling as `help.html`; Butter Sun used only for the major tag.

```
Cat Type releases
What changed in each version.

┌─ v2.0.0 · 5 Jan 2027 ────────── Major ┐   large card
│ Headline                               │
│ Summary, two sentences at most.        │
│ • point  • point  • point              │
└────────────────────────────────────────┘
┌─ v1.1.0 · 2 Jan 2027 ───────── Feature ┐   medium card
│ Headline                               │
│ • point  • point                       │
└────────────────────────────────────────┘
  v1.0.69 · 28 Dec   Update checks work again.      one-line rows
  v1.0.68 · 18 Dec   Bug fixes and small improvements.

Older releases are on GitHub →
```

- Each release has an anchor (`#v1.1.0`) so it can be linked.
- Linked from the landing page and help page footers ("What's new").
- `pages.yml` path filter adds `releases/**`.
- Tests in `tests/test_site_build.py`: page is generated, each size renders
  its component, text is HTML-escaped, entries are newest first.

## Constraints

- Python stays the project language; Node is added only as release tooling
  (`package.json` with devDependencies, pinned; `.gitignore` `node_modules/`).
- Version files must always satisfy `check_release_version.py`.
- Existing `release.yml` build/sign/notarize/smoke steps unchanged apart
  from the new job layout, version source and release body.
- `tests/test_release_version_check.py` compares against `APP_VERSION`
  instead of a hard-coded literal, so releases never need to edit it.

## Calls made by Claude (not discussed with Peter)

- Build-before-publish layout above, and retiring manual tag releases.
- Leaving the beta app code in place, switched off.
- Backfill starts at v1.0.36 (first release with written notes).
- Patch fallback text "Bug fixes and small improvements."
- Release log lives in `releases/log.json`; page at `releases.html`, linked
  from the site footers.
- Length limits in the table above.
- Direct pushes to `main` carry the note as a `Release-Note:` commit block.
- The PR check only requires a note when the PR would trigger a release.

## Left to the builder

- Exact semantic-release plugin config syntax and Node version.
- Exact wording of the `CLAUDE.md` rule and PR template.
- How several notes are ordered when combined into one entry.
- CSS details within the site's existing visual language.
- How `prepare_release` updates each version file (regex vs. templating).
