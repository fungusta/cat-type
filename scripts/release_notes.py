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


FORMAT_HELP = (
    "fix: one sentence (100 characters at most). "
    "feat: a headline (60 at most), then 1 to 3 \"- \" points (90 each). "
    "breaking: a headline, one summary line (240 at most), then 2 to 5 points."
)


def check_pull_request(body: str | None, messages: list[str], title: str = "") -> list[str]:
    """Errors for a pull request's Release note; empty when it may merge."""
    bump = highest_bump([*messages, title])
    if bump is None:
        return []
    word = BUMP_WORDS[bump]
    note = pr_section(body)
    if note is None:
        return [f"This pull request releases a {bump} version ({word}), so its description needs a "
                f"\"## Release note\" section for people using Cat Type. {FORMAT_HELP}"]
    if note is NONE:
        return [f"The Release note says \"none\", but this pull request releases a {bump} version "
                f"({word}). Describe what changes for people using Cat Type. {FORMAT_HELP}"]
    return [f"Release note: {error}." for error in note_errors(note, bump)]
