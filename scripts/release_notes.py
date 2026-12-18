"""Release notes: which commits release, the note Claude writes, and the log entry.

A release note is a short, user-facing text written with the change: a
``## Release note`` section in a pull request, or a ``Release-Note:`` block
at the end of a commit pushed straight to ``main``. This module parses and
checks those notes, combines them into one entry for ``releases/log.json``
and renders that entry as markdown for the GitHub Release. Standard library
only, so the Pages and pull request jobs need no installs.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Union


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RELEASE_LOG = PROJECT_ROOT / "releases" / "log.json"

BUMPS = ("patch", "minor", "major")
BUMP_WORDS = {"patch": "fix", "minor": "feature", "major": "breaking-change"}

HEADLINE_LIMIT = 60
PATCH_SUMMARY_LIMIT = 100
MAJOR_SUMMARY_LIMIT = 240
POINT_LIMIT = 90
POINT_RANGE = {"minor": (1, 3), "major": (2, 5)}

PATCH_FALLBACK = "Bug fixes and small improvements."

_HEADER = re.compile(r"^(?P<type>[A-Za-z]+)(?:\([^)]*\))?(?P<bang>!)?: ")
_BREAKING_FOOTER = re.compile(r"^BREAKING[ -]CHANGE: ", re.MULTILINE)
_TYPE_BUMPS = {"feat": "minor", "fix": "patch", "perf": "patch"}
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_SECTION_HEADING = re.compile(r"^#{2,3}\s+release\s+notes?\s*$", re.IGNORECASE)
_ANY_HEADING = re.compile(r"^#{1,6}\s")
_BLOCK_MARKER = re.compile(r"^Release-Note:[ \t]*(?P<rest>.*)$", re.IGNORECASE)
# Git trailers that end a Release-Note block. A hyphenated token is required
# so prose such as "Heads up: ..." stays part of the note.
_TRAILER = re.compile(r"^[A-Za-z]+(?:-[A-Za-z]+)+: ")
_POINT = re.compile(r"^[-*]\s+")
_NONE = re.compile(r"^[_*]*none[.!]?[_*]*$", re.IGNORECASE)


def bump_rank(bump: str | None) -> int:
    return 0 if bump is None else BUMPS.index(bump) + 1


def commit_bump(message: str) -> str | None:
    """The release a single commit asks for, by the conventionalcommits rules."""
    subject = message.split("\n", 1)[0].strip()
    header = _HEADER.match(subject)
    if (header and header.group("bang")) or _BREAKING_FOOTER.search(message):
        return "major"
    if header:
        return _TYPE_BUMPS.get(header.group("type").lower())
    return None


def highest_bump(messages: Iterable[str]) -> str | None:
    best = None
    for message in messages:
        bump = commit_bump(message)
        if bump_rank(bump) > bump_rank(best):
            best = bump
    return best


def strip_type(subject: str) -> str:
    """'feat(macos): native settings' -> 'Native settings'."""
    text = _HEADER.sub("", subject.split("\n", 1)[0].strip(), count=1).strip()
    return text[:1].upper() + text[1:]


@dataclass(frozen=True)
class ReleaseNote:
    """Prose lines (headline, summary) and "- " points, in order."""

    lines: tuple[str, ...]
    points: tuple[str, ...]


class _NoneNote:
    """An explicit "none": nothing changes for people using Cat Type."""

    def __repr__(self) -> str:
        return "NONE"


NONE = _NoneNote()
Note = Union[ReleaseNote, _NoneNote, None]


def _parse_text(lines: Iterable[str]) -> Note:
    prose: list[str] = []
    points: list[str] = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if _POINT.match(line):
            points.append(_POINT.sub("", line, count=1).strip())
        else:
            prose.append(line)
    if not prose and not points:
        return None
    if not points and len(prose) == 1 and _NONE.match(prose[0]):
        return NONE
    return ReleaseNote(tuple(prose), tuple(points))


def pr_section(body: str | None) -> Note:
    """The ``## Release note`` section of a pull request description."""
    if not body:
        return None
    lines = _COMMENT.sub("", body.replace("\r\n", "\n")).split("\n")
    for index, line in enumerate(lines):
        if _SECTION_HEADING.match(line.strip()):
            section = []
            for following in lines[index + 1:]:
                if _ANY_HEADING.match(following.strip()):
                    break
                section.append(following)
            return _parse_text(section)
    return None


def commit_block(message: str | None) -> Note:
    """The ``Release-Note:`` block at the end of a commit message."""
    if not message:
        return None
    lines = message.replace("\r\n", "\n").split("\n")
    for index, line in enumerate(lines):
        marker = _BLOCK_MARKER.match(line.strip())
        if marker:
            block = [marker.group("rest")]
            for following in lines[index + 1:]:
                if _TRAILER.match(following.strip()):
                    break
                block.append(following)
            return _parse_text(block)
    return None


def _length_error(field: str, text: str, limit: int) -> list[str]:
    if not text:
        return [f"{field} is empty"]
    if len(text) > limit:
        return [f"{field} is {len(text)} characters; keep it to {limit} or fewer"]
    return []


def _points_errors(points: Iterable[str], bump: str) -> list[str]:
    points = list(points)
    low, high = POINT_RANGE[bump]
    errors = []
    if not low <= len(points) <= high:
        errors.append(f'a {BUMP_WORDS[bump]} note needs {low} to {high} "- " points; it has {len(points)}')
    for number, point in enumerate(points, 1):
        errors += _length_error(f"point {number}", point, POINT_LIMIT)
    return errors


def note_errors(note: ReleaseNote, bump: str) -> list[str]:
    """What is wrong with *note* for a release of size *bump*; empty when it fits."""
    errors: list[str] = []
    if bump == "patch":
        if len(note.lines) != 1:
            errors.append(f"a fix note is one sentence on one line; it has {len(note.lines)} lines")
        if note.points:
            errors.append(f'a fix note is one sentence with no points; remove the {len(note.points)} "- " point'
                          + ("s" if len(note.points) > 1 else ""))
        if note.lines:
            errors += _length_error("summary", note.lines[0], PATCH_SUMMARY_LIMIT)
        return errors
    if bump == "minor":
        if len(note.lines) != 1:
            errors.append(f'a feature note is one headline line, then "- " points; it has {len(note.lines)} lines before the points')
        if note.lines:
            errors += _length_error("headline", note.lines[0], HEADLINE_LIMIT)
        return errors + _points_errors(note.points, bump)
    if bump == "major":
        if len(note.lines) != 2:
            errors.append('a breaking-change note needs a headline line, then one summary line, then "- " points')
        if note.lines:
            errors += _length_error("headline", note.lines[0], HEADLINE_LIMIT)
        if len(note.lines) > 1:
            errors += _length_error("summary", note.lines[1], MAJOR_SUMMARY_LIMIT)
        return errors + _points_errors(note.points, bump)
    raise ValueError(f"unknown bump: {bump!r}")


FORMAT_HELP = {
    "patch": "Write one sentence of 100 characters at most.",
    "minor": 'Write a headline of 60 characters at most, then 1 to 3 "- " points of 90 at most.',
    "major": ('Write a headline of 60 characters at most, one summary line of 240 at most, '
              'then 2 to 5 "- " points of 90 at most.'),
}


def check_pull_request(body: str | None, messages: list[str], title: str = "") -> list[str]:
    """Errors for a pull request's Release note; empty when it may merge."""
    bump = highest_bump([*messages, title])
    if bump is None:
        return []
    word = BUMP_WORDS[bump]
    note = pr_section(body)
    if note is None:
        return [f"This pull request releases a {bump} version ({word}), so its description needs a "
                f"\"## Release note\" section for people using Cat Type. {FORMAT_HELP[bump]}"]
    if note is NONE:
        return [f"The Release note says \"none\", but this pull request releases a {bump} version "
                f"({word}). Describe what changes for people using Cat Type. {FORMAT_HELP[bump]}"]
    errors = note_errors(note, bump)
    return [f"Release note ({word}): {error}. {FORMAT_HELP[bump]}" for error in errors]


@dataclass(frozen=True)
class NoteSource:
    """One merged pull request, or one commit pushed straight to main.

    *messages* are its releasable commit messages; *label* names it in
    warnings ("PR #12" or a short sha).
    """

    bump: str
    note: Note
    messages: tuple[str, ...]
    label: str


def shorten(text: str, limit: int) -> str:
    """Fit generated text into *limit* characters, cutting at a word."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:.-")
    return cut + "…"


def _first_line(note: ReleaseNote) -> str:
    return note.lines[0] if note.lines else note.points[0]


def build_entry(version: str, bump: str, date: str, sources: list[NoteSource]) -> tuple[dict, list[str]]:
    """Combine the notes for one release into a ``releases/log.json`` entry.

    *sources* are newest first. Never fails: missing or over-long notes give
    way to fallback text, and every warning names the source it is about.
    """
    if bump not in BUMPS:
        raise ValueError(f"unknown bump: {bump!r}")
    warnings = [f"{source.label} has no release note" for source in sources if source.note is None]
    noted = [
        (position, source) for position, source in enumerate(sources)
        if isinstance(source.note, ReleaseNote)
    ]
    noted.sort(key=lambda pair: (-bump_rank(pair[1].bump), pair[0]))
    primary = next((source for _, source in noted if source.bump == bump), None)
    entry: dict = {"version": version, "date": date, "size": bump}

    if bump == "patch":
        summary = _first_line(primary.note) if primary else ""
        if primary and _length_error("summary", summary, PATCH_SUMMARY_LIMIT):
            warnings.append(f"{primary.label}'s release note is longer than {PATCH_SUMMARY_LIMIT} characters")
            summary = ""
        entry["summary"] = summary or PATCH_FALLBACK
        return entry, warnings

    headline = ""
    summary = ""
    points: list[str] = []
    if primary:
        headline = primary.note.lines[0] if primary.note.lines else ""
        if _length_error("headline", headline, HEADLINE_LIMIT):
            warnings.append(f"{primary.label}'s release note headline is missing or too long")
            headline = ""
        if bump == "major" and len(primary.note.lines) > 1:
            summary = primary.note.lines[1]
            if _length_error("summary", summary, MAJOR_SUMMARY_LIMIT):
                warnings.append(f"{primary.label}'s release note summary is too long")
                summary = ""
        points += primary.note.points
    points += [_first_line(source.note) for _, source in noted if source is not primary]
    points = [point for point in points if point and len(point) <= POINT_LIMIT]

    def subjects(bumps: tuple[str, ...], unnoted_only: bool) -> list[str]:
        return [
            shorten(strip_type(message), POINT_LIMIT)
            for source in sources
            if not (unnoted_only and isinstance(source.note, ReleaseNote))
            for message in source.messages
            if commit_bump(message) in bumps
        ]

    # Sources without a note speak through their feature commit subjects.
    points += subjects(("minor", "major"), unnoted_only=True)
    low, high = POINT_RANGE[bump]
    unique: list[str] = []
    for point in points:
        if point not in unique:
            unique.append(point)
    if len(unique) < low:
        for point in [*subjects(BUMPS, unnoted_only=False), PATCH_FALLBACK]:
            if point not in unique:
                unique.append(point)
            if len(unique) >= low:
                break

    entry["headline"] = headline or f"New in v{version}"
    if bump == "major":
        breaking = [
            strip_type(message) for source in sources for message in source.messages
            if commit_bump(message) == "major"
        ]
        entry["summary"] = summary or shorten(breaking[0] if breaking else PATCH_FALLBACK, MAJOR_SUMMARY_LIMIT)
    entry["points"] = unique[:high]
    return entry, warnings


_VERSION = re.compile(r"\d+\.\d+\.\d+")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_FIELDS = {"patch": {"summary"}, "minor": {"headline", "points"}, "major": {"headline", "summary", "points"}}


def entry_errors(entry: dict) -> list[str]:
    """Shape and length problems in one log entry; empty when it is valid."""
    errors = []
    version = entry.get("version")
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        errors.append(f"version {version!r} is not MAJOR.MINOR.PATCH")
    if not isinstance(entry.get("date"), str) or not _DATE.fullmatch(entry["date"]):
        errors.append(f"{version}: date {entry.get('date')!r} is not YYYY-MM-DD")
    size = entry.get("size")
    if size not in BUMPS:
        return errors + [f"{version}: size {size!r} is not one of {', '.join(BUMPS)}"]
    fields = set(entry) - {"version", "date", "size"}
    if fields != _FIELDS[size]:
        return errors + [f"{version}: a {size} entry has exactly {sorted(_FIELDS[size])}, not {sorted(fields)}"]
    points = entry.get("points", [])
    if not isinstance(points, list) or not all(isinstance(point, str) for point in points):
        return errors + [f"{version}: points must be a list of strings"]
    lines = [entry.get("headline"), entry.get("summary")]
    note = ReleaseNote(tuple(line for line in lines if line is not None), tuple(points))
    return errors + [f"{version}: {error}" for error in note_errors(note, size)]


def entry_markdown(entry: dict) -> str:
    """The entry as markdown, for the top of the GitHub Release."""
    if entry["size"] == "patch":
        return entry["summary"] + "\n"
    parts = [f"**{entry['headline']}**"]
    if entry["size"] == "major":
        parts.append(entry["summary"])
    parts.append("\n".join(f"- {point}" for point in entry["points"]))
    return "\n\n".join(parts) + "\n"


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def add_entry(log: list[dict], entry: dict) -> list[dict]:
    """*log* with *entry* in it, replacing the same version, newest first."""
    entries = [existing for existing in log if existing.get("version") != entry["version"]]
    entries.append(entry)
    return sorted(entries, key=lambda item: version_key(item["version"]), reverse=True)


def read_log(path: Path = RELEASE_LOG) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def write_log(log: list[dict], path: Path = RELEASE_LOG) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(log, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    commands = parser.add_subparsers(dest="command", required=True)
    markdown = commands.add_parser("markdown", help="print a log entry as markdown")
    markdown.add_argument("version")
    markdown.add_argument("--log", type=Path, default=RELEASE_LOG)
    commands.add_parser("check-pr", help="check PR_BODY and PR_TITLE against the commits in PR_COMMITS_FILE")
    args = parser.parse_args(argv)

    if args.command == "markdown":
        version = args.version.removeprefix("v")
        for entry in read_log(args.log):
            if entry["version"] == version:
                sys.stdout.write(entry_markdown(entry))
                return 0
        print(f"no release log entry for {version}", file=sys.stderr)
        return 1

    messages = json.loads(Path(os.environ["PR_COMMITS_FILE"]).read_text(encoding="utf-8"))
    errors = check_pull_request(os.environ.get("PR_BODY", ""), messages, os.environ.get("PR_TITLE", ""))
    for error in errors:
        print(f"::error title=Release note::{error}")
    if not errors:
        bump = highest_bump([*messages, os.environ.get("PR_TITLE", "")])
        print(f"Release note OK ({bump or 'no release'}).")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
