# Semantic releases and a release log page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a release automatically from every releasable push to `main`, with the version chosen from Conventional Commits, and publish a short release log on the website.

**Architecture:** One stdlib-only Python module, `scripts/release_notes.py`, owns everything about the words: commit bump rules, Release note parsing and limits, combining notes into one log entry, and rendering that entry as markdown. `scripts/prepare_release.py` writes version files and the new log entry; `scripts/build_site.py` renders `releases/log.json` into `releases.html`. semantic-release (Node, dry run only) decides the version in CI; Python does everything else.

**Tech Stack:** Python 3.12 + `unittest`, GitHub Actions, semantic-release 25 with the `conventionalcommits` preset on Node 24, static HTML/CSS.

**Spec:** `docs/superpowers/specs/2026-12-18-semantic-release-log-design.md`

## Global Constraints

- Bump rules: breaking (`!` or a `BREAKING CHANGE:` footer) → major; `feat` → minor; `fix`, `perf` → patch; everything else → none.
- Limits: patch `summary` ≤ 100 chars; minor `headline` ≤ 60, 1–3 `points` ≤ 90 each; major `headline` ≤ 60, `summary` ≤ 240, 2–5 `points` ≤ 90 each.
- Patch fallback text: `Bug fixes and small improvements.`; minor/major fallback headline: `New in v{version}`.
- Tag format `v${version}`; release commit `chore(release): v<version> [skip ci]`.
- Version files must satisfy `scripts/check_release_version.py`.
- Built site text must not contain `Linux` or any hidden accessory id (existing test), and the release log never names secret rewards.
- Voice: calm, plain, user-facing; no internal names (Tk, SwiftUI bridge, CI, refactor).
- New Python code is stdlib-only (the Pages job installs no requirements).
- Node is release tooling only: pinned `package.json` + lockfile, `node_modules/` ignored.

## Review Focus

1. **A PR squash-merged under a `feat:` title whose commits are all `chore:`** — the PR check must still demand a note, so the PR title counts as a commit message.
2. **`Release-Note:` block followed by `Co-Authored-By:` trailers** — the trailers must not leak into the note.
3. **A note written for a smaller bump than the release** (a `fix` note in a release that also has an undocumented `feat`) — the entry must still meet the minor limits, with the fallback headline.
4. **A text with `<`, `&` or quotes in `log.json`** — escaped on the page.
5. **`main` moved while the five-runner build ran** — the tag must point at the built tree, and the new commits must still be picked up by the next release.

Each of these is pinned by a test in the task that owns the code (1, 2, 3 in Tasks 1–2 and 4; 4 in Task 5). Item 5 is a workflow decision (Task 6): the release commit is tagged on top of the built commit and then merged into the moved `main`, instead of rebased, so the tag never covers unbuilt code and later commits stay "since the last tag". This is a deliberate refinement of the spec's "rebased onto it".

## Deliberate deviations from the spec

- **README version mention:** the only one is "Push a tag such as `v1.0.68`…", which this change rewrites to describe automatic releases. With no version left in the README, `prepare_release` doesn't touch it.
- **Rebase → merge** when `main` moved during the build (Review Focus 5).
- **Backfill skips versions that were never published** (v1.0.46, .48, .49, .51–.53, .57, .59 have no GitHub Release) and the v1.0.37 beta prerelease, whose only news was a secret reward and the same wardrobe that v1.0.38 shipped to everyone.

---

### Task 1: Release note rules (`scripts/release_notes.py`, part 1)

**Files:**
- Create: `scripts/release_notes.py`
- Test: `tests/test_release_notes.py`
- Modify: `scripts/run_ci_tests.py` (add `tests.test_release_notes`)

**Interfaces:**
- Produces:
  - `BUMPS = ("patch", "minor", "major")`; `bump_rank(bump: str | None) -> int` (None → 0, patch 1, minor 2, major 3)
  - `commit_bump(message: str) -> str | None`
  - `highest_bump(messages: Iterable[str]) -> str | None`
  - `@dataclass(frozen=True) ReleaseNote(lines: tuple[str, ...], points: tuple[str, ...])`; `NONE` sentinel for an explicit "none"
  - `pr_section(body: str) -> ReleaseNote | NONE | None` (None when the section is missing)
  - `commit_block(message: str) -> ReleaseNote | NONE | None`
  - `note_errors(note, bump: str) -> list[str]` (human-readable, says exactly what to fix)
  - `check_pull_request(body: str, messages: list[str]) -> list[str]`

- [ ] **Step 1: Write failing tests** for: `feat:`→minor, `feat(macos):`→minor, `fix:`/`perf:`→patch, `feat!:`/`fix(x)!:`/`BREAKING CHANGE:` footer→major, `docs:`/`release: prepare v1.0.68`/`Merge branch…`→None; section parsing ignores HTML comments, stops at the next `## ` heading, `none`/`None.` → NONE; lines starting `- ` become points; commit block stops at a `Co-Authored-By:` trailer and accepts text on the `Release-Note:` line itself; each limit in the table produces an error naming the field and the limit (e.g. `"headline is 61 characters; keep it to 60 or fewer"`); patch with points → error; minor with 0 or 4 points → error; `check_pull_request` requires a note for a `feat:` PR title with `chore:` commits, rejects "none" for a releasable PR, and accepts a missing section for a `docs:`-only PR.
- [ ] **Step 2:** `python -m unittest tests.test_release_notes` → fails (module missing).
- [ ] **Step 3:** Implement. Header regex `^(?P<type>\w+)(\([^)]*\))?(?P<bang>!)?: `; footer regex `^BREAKING[ -]CHANGE: ` (multiline). A trailer that ends a block is `^[A-Za-z]+(-[A-Za-z]+)+: ` (needs a hyphen, so prose like "Note: x" survives).
- [ ] **Step 4:** Tests pass.
- [ ] **Step 5:** Commit `build(release): parse and check release notes`.

### Task 2: Entries, markdown and the log (`scripts/release_notes.py`, part 2)

**Files:** Modify `scripts/release_notes.py`; Test `tests/test_release_notes.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `@dataclass(frozen=True) NoteSource(bump: str, note: ReleaseNote | NONE | None, subjects: tuple[str, ...], label: str)`: one PR or one direct commit, newest first in the list; `subjects` are the releasable commit subjects; `label` names it in warnings (`PR #12` / short sha).
  - `build_entry(version: str, bump: str, date: str, sources: list[NoteSource]) -> tuple[dict, list[str]]` (entry, warnings)
  - `entry_errors(entry: dict) -> list[str]` (validates shape and limits)
  - `entry_markdown(entry: dict) -> str`
  - `add_entry(log: list[dict], entry: dict) -> list[dict]` (newest first; replaces the same version)
  - CLI: `python -m scripts.release_notes markdown <version> [--log releases/log.json]`, `python -m scripts.release_notes check-pr` (reads `PR_BODY`, `PR_TITLE`, `PR_COMMITS_FILE`)

- [ ] **Step 1: Write failing tests:** patch with two patch notes keeps the newest summary; minor uses the `feat` note's headline and its points, then other notes' first lines, capped at 3; a minor release whose only note is a patch note gets `New in v1.1.0`, the patch summary as a point, plus stripped `feat` subjects (Review Focus 3); no notes → `Bug fixes and small improvements.` / `New in v{version}` with stripped subjects and warnings naming the sources; major fallback summary is the breaking subject; every built entry passes `entry_errors`; over-long fallback text is shortened at a word boundary with `…`; `entry_markdown` renders patch as the sentence, minor as `**headline**` + bullets, major with the summary between; `add_entry` replaces an existing version and keeps newest first.
- [ ] **Step 2:** Run → fail.
- [ ] **Step 3:** Implement. Order: sources sorted by bump rank (desc), then position (newest first); the first one whose own bump equals the release bump supplies headline/summary/points.
- [ ] **Step 4:** Tests pass.
- [ ] **Step 5:** Commit `build(release): combine release notes into a log entry`.

### Task 3: `scripts/prepare_release.py`

**Files:** Create `scripts/prepare_release.py`; Test `tests/test_prepare_release.py`; Modify `tests/test_release_version_check.py` (compare against `APP_VERSION`), `scripts/run_ci_tests.py`.

**Interfaces:**
- Consumes: `build_entry`, `add_entry`, `commit_bump`, `pr_section`, `commit_block` from Tasks 1–2; `metadata_mismatches` from `check_release_version`.
- Produces: `write_version(version: str, root: Path) -> None`; `collect_sources(commits: list[tuple[str, str]], find_pr: Callable[[str], dict | None]) -> list[NoteSource]` where `commits` is `(sha, full message)` newest first and `find_pr` returns `{"number", "body", "title"}`; CLI `python -m scripts.prepare_release <version> <type> [--date YYYY-MM-DD]` that prints warnings as `::warning::` lines.

- [ ] **Step 1: Write failing tests:** after `write_version("1.2.3", copy)` `metadata_mismatches("1.2.3", copy) == []`, and it's idempotent; `collect_sources` dedupes commits by PR, takes the PR's note from its body, falls back to the commit block when there is no PR, ignores non-releasable commits, and gives a PR the highest bump among its commits.
- [ ] **Step 2:** Run → fail.
- [ ] **Step 3:** Implement with anchored regex substitutions; the CLI reads commits with `git log --format=%H%x1f%B%x1e <last tag>..HEAD` (last tag from `git describe --tags --abbrev=0 --match "v[0-9]*"`), looks PRs up with `gh api repos/$GITHUB_REPOSITORY/commits/<sha>/pulls` (merged PRs only), and writes `releases/log.json` with 2-space indent and a trailing newline.
- [ ] **Step 4:** Tests pass, including `tests.test_release_version_check`.
- [ ] **Step 5:** Commit `build(release): prepare version files and the log entry`.

### Task 4: Making sure the note gets written

**Files:** Create `CLAUDE.md`, `.github/pull_request_template.md`, `.github/workflows/release-note.yml`.

- [ ] **Step 1:** The workflow runs on `pull_request` (`opened, edited, synchronize, reopened`), writes the PR's commit messages with `gh api …/pulls/N/commits --paginate --jq '[.[].commit.message]'` to a file and runs `python -m scripts.release_notes check-pr` with `PR_BODY`/`PR_TITLE` from the event through `env` (never inlined into the script).
- [ ] **Step 2:** `CLAUDE.md` states the rule, format, limits and voice, points to `CONTEXT.md`, and tells Claude which commit types release. The template carries the empty section and the format comment from the spec.
- [ ] **Step 3:** Run `check-pr` locally against this branch's own PR text and commits → passes with "none".
- [ ] **Step 4:** Commit `ci(release): require a release note on releasing pull requests`.

### Task 5: Release log data and page

**Files:** Create `releases/log.json`, `site/releases.html`; Modify `scripts/build_site.py`, `site/styles.css`, `site/index.html` + `site/help.html` + `site/privacy.html` footers, `.github/workflows/pages.yml`, `tests/test_site_build.py`.

**Interfaces:**
- Consumes: `entry_errors` (Task 2).
- Produces: `render_releases(entries: list[dict]) -> str` in `build_site.py`; `RELEASES_MARKER = "<!-- releases -->"`; `RELEASE_LOG = PROJECT_ROOT / "releases" / "log.json"`; `build_site(..., release_log: Path = RELEASE_LOG)`.

- [ ] **Step 1: Write failing tests:** `releases.html` is built and the marker is gone; a major entry renders the large card with a `Major` tag, a minor one the medium card with `Feature`, a patch one a one-line row; `<b>&` in text appears escaped; entries render newest first even if the file is out of order; each has `id="v1.2.3"`; the page links to GitHub Releases for older versions; index and help footers link `releases.html`; the real `releases/log.json` passes `entry_errors` and lists v1.0.68 first with v1.0.66 and v1.0.67 as `minor`; the page set now includes `releases.html`.
- [ ] **Step 2:** Run → fail.
- [ ] **Step 3:** Implement rendering (dates as `18 Dec 2026` in `<time datetime>`), the page template (help page header/footer), CSS (cards reuse `--card`, `--border`, `--shadow`; Butter Sun only on `.release-tag-major`; rows stack on narrow screens), the footer links ("What's new"), and `releases/**` in the Pages path filter plus `workflow_call` with a `ref` input.
- [ ] **Step 4:** Backfill `releases/log.json` from `docs/releases/*.md` and tag dates (published stable releases only, see deviations).
- [ ] **Step 5:** Tests pass. Commit `docs(site): add the release log page`.

### Task 6: Release pipeline

**Files:** Create `package.json`, `package-lock.json`, `.releaserc.json`, `scripts/plan_release.mjs`; Modify `.github/workflows/release.yml`, `.gitignore`, `README.md`, `docs/macos-release.md`.

- [ ] **Step 1:** `package.json` (private, devDependencies pinned exactly: `semantic-release` 25.0.9 and a `conventional-changelog-conventionalcommits` version that its bundled commit analyzer loads); `.releaserc.json`: `branches: ["main"]`, `tagFormat: "v${version}"`, plugins: commit analyzer only with `preset: "conventionalcommits"`.
- [ ] **Step 2:** `scripts/plan_release.mjs` calls semantic-release with `dryRun: true` and writes `version`, `type` and `last_tag` to `$GITHUB_OUTPUT` (empty when there's nothing to release).
- [ ] **Step 3:** Verify in a scratch clone: on `main` with a `feat:` commit after `v1.0.68` it prints `1.1.0 minor`; with only `docs:` it prints nothing.
- [ ] **Step 4:** Reshape `release.yml` into `plan` → `build` (matrix, steps unchanged except applying `release-files` and checking the planned version) → `publish` (commit, tag, merge into a moved `main`, atomic push, release with the entry markdown + generated notes, idempotent on re-run) → `site` (calls `pages.yml` with `ref: main`). Concurrency `release`, no cancel. Tag triggers and the beta prerelease path removed.
- [ ] **Step 5:** README "Build" section: releases are automatic, which commit types ship, the Release note, `IS_BETA_BUILD` stays off. Point `docs/macos-release.md` at the same flow.
- [ ] **Step 6:** Parse every workflow file as YAML. Commit `ci(release): release automatically from main with semantic-release`.

### Task 7: Verification

- [ ] Build the site, screenshot `releases.html` at 1280 and 375 widths and fix anything that breaks.
- [ ] `python -m unittest tests.test_site_build tests.test_release_version_check tests.test_release_notes tests.test_prepare_release` all pass.
- [ ] Push the branch, open the PR with a `## Release note` section saying `none`, and confirm the new check runs.
