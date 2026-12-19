"""Assemble the static landing page from site/ and the app's own artwork."""

from __future__ import annotations

import datetime
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from cat_accessories import ACCESSORIES, ACCESSORY_BLURBS, ACCESSORY_BY_ID, Accessory  # noqa: E402
from cat_settings import CAT_VARIANTS  # noqa: E402
from scripts.release_notes import RELEASE_LOG, entry_errors, version_key  # noqa: E402


SHOWCASE_IDS = ("beanie", "frog-hat", "party-hat", "chef-hat", "balloon-bunch", "dragon-wings")
EQUIPPED_ID = "beanie"
# One pretend first-week user, oldest day first and today last. The Unlock
# and Track bands both read from it so their numbers always agree.
PRETEND_WEEK = (1180, 1620, 940, 1850, 1410, 2060, 1440)
ANALYTICS_MARKER = "<!-- analytics -->"
RELEASES_MARKER = "<!-- releases -->"
# A fixed version and fingerprint, published at goatcounter.com/help/countjs-versions.
# Browsers refuse the file if it ever changes, so a hacked copy can't touch the download links.
COUNT_JS = "https://gc.zgo.at/count.v5.js"
COUNT_JS_INTEGRITY = "sha384-atnOLvQb9t+jTSipvd75X2yginT4PjVbqDdlJAmxMm+wYElFmeR6EmLP5bYeoRVQ"
RELEASE_TAGS = {"major": "Major", "minor": "Feature"}


def analytics_tag(code: str) -> str:
    """GoatCounter's script for a site code, or nothing when no code is set."""
    if not code:
        return ""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,49}", code):
        raise ValueError(f"Invalid GoatCounter site code: {code!r}")
    return (f'<script data-goatcounter="https://{code}.goatcounter.com/count" '
            f'async src="{COUNT_JS}" integrity="{COUNT_JS_INTEGRITY}" crossorigin="anonymous"></script>')


def starter_items() -> tuple[Accessory, ...]:
    """Visible items earned within about a first week of ordinary use."""
    return tuple(
        item for item in ACCESSORIES
        if not item.hidden and (
            (item.metric == "keystrokes" and item.target <= 10_000)
            or (item.metric == "days" and item.target <= 7)
        )
    )


def _progress(item: Accessory, total: int) -> int:
    return min(100, total * 100 // item.target)


def catalog() -> dict:
    total = sum(PRETEND_WEEK)
    showcase = [ACCESSORY_BY_ID[item_id] for item_id in SHOWCASE_IDS]
    return {
        "cats": list(CAT_VARIANTS),
        "starters": [
            {"id": item.id, "name": item.name, "slot": item.slot}
            for item in starter_items()
        ],
        "showcase": [
            {
                "id": item.id,
                "name": item.name,
                "blurb": ACCESSORY_BLURBS[item.id],
                "target": item.target,
                "metric": item.metric,
                "progress": _progress(item, total),
                "equipped": item.id == EQUIPPED_ID,
            }
            for item in showcase
        ],
        "week": list(PRETEND_WEEK),
        "today": PRETEND_WEEK[-1],
        "last7": total,
        "allTime": total,
    }


def _release_html(entry: dict) -> str:
    version = html.escape(entry["version"])
    day = datetime.date.fromisoformat(entry["date"])
    size = entry["size"]
    meta = (f'<a class="release-version" href="#v{version}">v{version}</a>'
            f' <span aria-hidden="true">·</span> '
            f'<time datetime="{day.isoformat()}">{day.day} {day:%b %Y}</time>')
    if size == "patch":
        return (f'<article class="release release-patch" id="v{version}">\n'
                f'  <p class="release-meta">{meta}</p>\n'
                f'  <p class="release-summary">{html.escape(entry["summary"])}</p>\n'
                f'</article>')
    tag = f'<span class="release-tag release-tag-{size}">{RELEASE_TAGS[size]}</span>'
    parts = [
        f'<article class="release release-{size}" id="v{version}">',
        f'  <p class="release-meta">{meta}{tag}</p>',
        f'  <h2>{html.escape(entry["headline"])}</h2>',
    ]
    if size == "major":
        parts.append(f'  <p class="release-summary">{html.escape(entry["summary"])}</p>')
    parts.append("  <ul>" + "".join(f"<li>{html.escape(point)}</li>" for point in entry["points"]) + "</ul>")
    parts.append("</article>")
    return "\n".join(parts)


def render_releases(entries: list[dict]) -> str:
    """The release log as static HTML, newest first. Invalid entries raise."""
    errors = [error for entry in entries for error in entry_errors(entry)]
    if errors:
        raise ValueError("releases/log.json: " + "; ".join(errors))
    ordered = sorted(entries, key=lambda entry: version_key(entry["version"]), reverse=True)
    body = "\n".join(_release_html(entry) for entry in ordered)
    return f'<div class="release-list">\n{body}\n</div>'


def build_site(
    out_dir: Path = PROJECT_ROOT / "build" / "site",
    goatcounter_code: str | None = None,
    release_log: Path = RELEASE_LOG,
) -> Path:
    data = catalog()
    releases = render_releases(json.loads(release_log.read_text(encoding="utf-8")))
    if goatcounter_code is None:
        goatcounter_code = os.environ.get("GOATCOUNTER_CODE", "").strip()
    tag = analytics_tag(goatcounter_code)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    shutil.copytree(PROJECT_ROOT / "site", out_dir, ignore=shutil.ignore_patterns("tests"))
    cats = out_dir / "assets" / "cats"
    accessories = out_dir / "assets" / "accessories"
    cats.mkdir(parents=True)
    accessories.mkdir(parents=True)
    for variant in data["cats"]:
        shutil.copy2(PROJECT_ROOT / "assets" / "vector-cats" / f"{variant}.svg", cats)
    for item_id in [item["id"] for item in data["starters"]] + list(SHOWCASE_IDS):
        if ACCESSORY_BY_ID[item_id].hidden:
            raise ValueError(f"Secret accessory cannot be published: {item_id}")
        shutil.copy2(PROJECT_ROOT / "assets" / "accessories" / f"{item_id}.svg", accessories)
    for page in out_dir.glob("*.html"):
        text = page.read_text(encoding="utf-8").replace(ANALYTICS_MARKER, tag)
        page.write_text(text.replace(RELEASES_MARKER, releases), encoding="utf-8")
    (out_dir / "catalog.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return out_dir


if __name__ == "__main__":
    print(build_site())
