"""Write a planned release into the version files and the release log.

    python -m scripts.prepare_release 1.1.0 minor

semantic-release decides the version and its size (see release.yml). This
writes that version into every file check_release_version.py reads, collects
the release notes for the commits since the last tag and adds the combined
entry to releases/log.json. Missing notes never stop a release: they are
replaced with fallback text and reported as workflow warnings.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.release_notes import (  # noqa: E402
    BUMPS, NoteSource, RELEASE_LOG, add_entry, bump_rank, build_entry, commit_block,
    commit_bump, entry_errors, pr_section, read_log, write_log,
)


def _version_patterns(version: str) -> dict[str, list[tuple[str, str]]]:
    major, minor, patch = version.split(".")
    tuple_text = f"({major}, {minor}, {patch}, 0)"
    return {
        "app_version.py": [(r'^(APP_VERSION: str = ")[^"]*(")', rf"\g<1>{version}\g<2>")],
        "CatType.spec": [(r'^(\s*version=")\d+\.\d+\.\d+(",)', rf"\g<1>{version}\g<2>")],
        "packaging/CatType.iss": [(r'^(#define MyAppVersion ")[^"]*(")', rf"\g<1>{version}\g<2>")],
        "packaging/version_info.txt": [
            (r"^(\s*filevers=)\(\d+, \d+, \d+, 0\)", rf"\g<1>{tuple_text}"),
            (r"^(\s*prodvers=)\(\d+, \d+, \d+, 0\)", rf"\g<1>{tuple_text}"),
            (r"(StringStruct\('FileVersion', ')[^']*(')", rf"\g<1>{version}\g<2>"),
            (r"(StringStruct\('ProductVersion', ')[^']*(')", rf"\g<1>{version}\g<2>"),
        ],
    }


def write_version(version: str, root: Path = PROJECT_ROOT) -> None:
    """Put *version* into every file that check_release_version.py checks."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"invalid version: {version!r}")
    for relative, patterns in _version_patterns(version).items():
        path = root / relative
        text = path.read_text(encoding="utf-8")
        for pattern, replacement in patterns:
            text, count = re.subn(pattern, replacement, text, count=1, flags=re.MULTILINE)
            if count != 1:
                raise ValueError(f"{relative}: no version found for {pattern!r}")
        path.write_text(text, encoding="utf-8")


def collect_sources(
    commits: list[tuple[str, str]],
    find_pr: Callable[[str], dict | None],
) -> list[NoteSource]:
    """One source per merged PR or direct commit, newest first.

    *commits* are ``(sha, full message)`` pairs since the last tag, newest
    first; only commits that release on their own count, as in
    semantic-release. *find_pr* returns the merged PR for a sha, or None.
    """
    sources: dict[str, dict] = {}
    for sha, message in commits:
        bump = commit_bump(message)
        if bump is None:
            continue
        pr = find_pr(sha)
        key = f"PR #{pr['number']}" if pr else sha[:7]
        source = sources.setdefault(key, {
            "bump": None,
            "note": pr_section(pr.get("body")) if pr else commit_block(message),
            "messages": [],
        })
        source["messages"].append(message)
        if bump_rank(bump) > bump_rank(source["bump"]):
            source["bump"] = bump
    return [
        NoteSource(bump=value["bump"], note=value["note"], messages=tuple(value["messages"]), label=key)
        for key, value in sources.items()
    ]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=PROJECT_ROOT, check=True, capture_output=True, text=True).stdout


def commits_since_last_tag(last_tag: str | None = None) -> list[tuple[str, str]]:
    if not last_tag:
        last_tag = _git("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*", "HEAD").strip()
    output = _git("log", "--format=%H%x1f%B%x1e", f"{last_tag}..HEAD")
    commits = []
    for record in output.split("\x1e"):
        if record.strip():
            sha, message = record.strip("\n").split("\x1f", 1)
            commits.append((sha, message.strip()))
    return commits


def github_pr_finder(repository: str) -> Callable[[str], dict | None]:
    """Look up the merged pull request a commit came from, with the gh CLI."""
    def find_pr(sha: str) -> dict | None:
        result = subprocess.run(
            ["gh", "api", f"repos/{repository}/commits/{sha}/pulls"],
            capture_output=True, text=True, check=False,
        )
        if result.returncode != 0:
            print(f"::warning::Could not look up the pull request for {sha[:7]}: {result.stderr.strip()}")
            return None
        merged = [pr for pr in json.loads(result.stdout) if pr.get("merged_at")]
        return merged[0] if merged else None
    return find_pr


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write a planned release into the version files and release log.")
    parser.add_argument("version")
    parser.add_argument("type", choices=BUMPS)
    parser.add_argument("--date", default=datetime.datetime.now(datetime.timezone.utc).date().isoformat())
    parser.add_argument("--log", type=Path, default=RELEASE_LOG)
    parser.add_argument("--since", help="the last release tag (default: the nearest v* tag)")
    args = parser.parse_args(argv)
    version = args.version.removeprefix("v")

    write_version(version)
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    find_pr = github_pr_finder(repository) if repository else (lambda sha: None)
    sources = collect_sources(commits_since_last_tag(args.since), find_pr)
    entry, warnings = build_entry(version, args.type, args.date, sources)
    errors = entry_errors(entry)
    if errors:
        raise SystemExit("release log entry is invalid: " + "; ".join(errors))
    write_log(add_entry(read_log(args.log), entry), args.log)
    for warning in warnings:
        print(f"::warning title=Release note::{warning}; the release log uses fallback text.")
    print(json.dumps(entry, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
