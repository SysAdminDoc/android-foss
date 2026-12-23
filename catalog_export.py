#!/usr/bin/env python3
"""Export the README catalog as catalog.json, the full list page and the feed of new apps, and update the search page's
script addresses."""

from __future__ import annotations

from argparse import ArgumentParser
import json
import re
from pathlib import Path
import sys
from urllib.parse import urlparse

from catalog_check import README, AppEntry, parse_entries, validate_duplicate_packages
from catalog_dates import app_identities, index_by_identity, join_dates
from catalog_pages import render_feed, render_page, stamp_assets


OUTPUT = Path("catalog.json")
SEARCH_PAGE = Path("index.html")
TRUST = Path("catalog-trust.json")
ALTERNATIVES = Path("alternatives.json")
HEADING_RE = re.compile(r"^(?P<level>#{2,3})\s+(?P<text>.+?)\s*$")


def clean_heading(text: str) -> str:
    return text.replace("&amp;", "&").strip(" -–•\t")


def source_host(url: str) -> str:
    return urlparse(url).netloc.lower()


def entry_to_json(entry: AppEntry, category: str) -> dict[str, object]:
    return {
        "line": entry.line_number,
        "name": entry.name,
        "category": category,
        "sourceUrl": entry.source_url,
        "sourceHost": source_host(entry.source_url),
        "storeLinks": [
            {
                "store": link.store,
                "url": link.url,
                "packageId": link.package_id,
            }
            for link in entry.store_links
        ],
    }


def export_catalog(lines: list[str]) -> dict[str, object]:
    entries, errors = parse_entries(lines)
    validate_duplicate_packages(entries, errors)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        raise SystemExit("catalog has structural errors; run python catalog_check.py first")

    by_line = {entry.line_number: entry for entry in entries}
    exported: list[dict[str, object]] = []
    section = "Catalog"
    category = section

    for line_number, line in enumerate(lines, start=1):
        heading = HEADING_RE.match(line.strip())
        if heading:
            text = clean_heading(heading.group("text"))
            if heading.group("level") == "##":
                section = text
                category = section
            else:
                category = text

        entry = by_line.get(line_number)
        if entry:
            exported.append(entry_to_json(entry, category))

    return {
        "schemaVersion": 1,
        "source": str(README),
        "entryCount": len(exported),
        "entries": exported,
    }


def english_summaries(trust: dict) -> dict[tuple[str, str], str]:
    return {
        (package["store"], package["packageId"]): package.get("summary", {}).get("en", "")
        for entry in trust["entries"].values()
        for package in entry["packages"]
    }


def add_join_dates(entries: list[dict], previous: list[dict]) -> None:
    def identities(items: list[dict]) -> list:
        return [
            app_identities(item["name"], item["sourceUrl"], [link["packageId"] for link in item["storeLinks"]])
            for item in items
        ]

    dated = [item for item in previous if "added" in item]
    known = index_by_identity(identities(dated), [item["added"] for item in dated])
    for entry, day in zip(entries, join_dates(identities(entries), known)):
        entry["added"] = day


def add_replaced_apps(entries: list[dict], alternatives: dict[str, list[str]]) -> None:
    """Turn {proprietary app: [listed apps]} into a "replaces" list on each entry."""
    unknown = sorted({name for names in alternatives.values() for name in names} - {entry["name"] for entry in entries})
    if unknown:
        raise SystemExit(f"{ALTERNATIVES} names apps that aren't in the list: {', '.join(unknown)}")
    for entry in entries:
        replaces = [proprietary for proprietary, names in alternatives.items() if entry["name"] in names]
        if replaces:
            entry["replaces"] = replaces


def build_files() -> dict[str, str]:
    """Every file this script writes, by name. Join dates carry over from the current catalog.json."""
    catalog = export_catalog(README.read_text(encoding="utf-8").splitlines(keepends=True))
    previous = json.loads(OUTPUT.read_text(encoding="utf-8"))["entries"] if OUTPUT.exists() else []
    add_join_dates(catalog["entries"], previous)
    add_replaced_apps(catalog["entries"], json.loads(ALTERNATIVES.read_text(encoding="utf-8")))
    summaries = english_summaries(json.loads(TRUST.read_text(encoding="utf-8")))
    return {
        OUTPUT.name: json.dumps(catalog, indent=2, sort_keys=True) + "\n",
        "catalog.html": render_page(catalog["entries"], summaries),
        "feed.xml": render_feed(catalog["entries"], summaries),
        SEARCH_PAGE.name: stamp_assets(SEARCH_PAGE.read_text(encoding="utf-8")),
    }


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("."), help="folder to write to")
    args = parser.parse_args()

    for name, text in build_files().items():
        (args.output / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {args.output / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
