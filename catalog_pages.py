#!/usr/bin/env python3
"""Render the full list as plain HTML and the newest apps as an Atom feed."""

from __future__ import annotations

from datetime import timedelta
from hashlib import sha256
from html import escape
from pathlib import Path
import re
from urllib.parse import quote
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parent
SITE = "https://sysadmindoc.github.io/android-foss/"
# The guides in doc/ are listed by path, and GitHub renders them.
REPOSITORY_FILES = "https://github.com/SysAdminDoc/android-foss/blob/master/"
ATOM = "http://www.w3.org/2005/Atom"
FEED_LENGTH = 50
# XML can't hold these at all, not even escaped.
NOT_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")

PAGE = """<!doctype html>
<html lang="en" data-theme="dark">
<head>
	<meta charset="utf-8">
	<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'">
	<meta name="viewport" content="width=device-width, initial-scale=1">
	<meta name="description" content="Every app in the Android FOSS catalog on one page, sorted by category, with source and store links.">
	<title>All {count} apps | Android FOSS</title>
	<link rel="canonical" href="{site}catalog.html">
	<link rel="manifest" href="manifest.webmanifest">
	<link rel="icon" href="assets/icons/favicon-32.png" sizes="32x32" type="image/png">
	<link rel="alternate" href="feed.xml" type="application/atom+xml" title="New apps in Android FOSS">
	<link rel="stylesheet" href="assets/styles.css">
	<script src="assets/saved-theme.js"></script>
</head>
<body>
	<a class="skip-link" href="#list">Skip to the list</a>
	<header class="site-header">
		<div class="shell header-inner">
			<a class="brand" href="./">
				<img src="assets/brand/android-foss-mark-126.png" alt="" width="42" height="42">
				<span>Android FOSS</span>
			</a>
			<a href="./">Search and filter</a>
		</div>
	</header>
	<main class="shell full-list">
		<h1>All {count} apps</h1>
		<p>Every app in the catalog, sorted by category. App names link to their source code.</p>
		<nav aria-label="Categories">
			<ul class="list-contents">
{contents}
			</ul>
		</nav>
		<div id="list">
{sections}
		</div>
	</main>
</body>
</html>
"""


def stamp_assets(page: str) -> str:
    """Add each script's and stylesheet's hash to its address. Browsers keep files for a few minutes, and without this
    a page that just changed can run with yesterday's script."""
    def stamp(match: re.Match[str]) -> str:
        content = (ROOT / match["path"]).read_text(encoding="utf-8")
        return f'{match["name"]}="{match["path"]}?v={sha256(content.encode("utf-8")).hexdigest()[:8]}"'

    return re.sub(r'(?P<name>src|href)="(?P<path>assets/[\w/-]+\.(?:js|css))(?:\?v=\w+)?"', stamp, page)


def slug(category: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", category.casefold()).strip("-")


def source_address(entry: dict) -> str:
    url = entry["sourceUrl"]
    return url if "://" in url else REPOSITORY_FILES + url


def store_summary(entry: dict, summaries: dict[tuple[str, str], str]) -> str:
    found = (summaries.get((link["store"], link["packageId"])) for link in entry["storeLinks"])
    return next((summary for summary in found if summary), "")


def render_app(entry: dict, summaries: dict[tuple[str, str], str]) -> str:
    links = [f'<a class="list-name" href="{escape(source_address(entry))}">{escape(entry["name"])}</a>']
    links.extend(
        f'<a href="{escape(link["url"])}">{link["store"]}<span class="sr-only"> for {escape(entry["name"])}</span></a>'
        for link in entry["storeLinks"]
    )
    notes = [store_summary(entry, summaries)]
    if entry.get("replaces"):
        notes.append(f"Alternative to {', '.join(entry['replaces'])}")
    return "\t\t\t\t<li>" + " ".join(links) + "".join(f"<p>{escape(note)}</p>" for note in notes if note) + "</li>"


def render_page(entries: list[dict], summaries: dict[tuple[str, str], str]) -> str:
    # Some categories, such as Music, appear under more than one README heading.
    categories: dict[str, list[dict]] = {}
    for entry in entries:
        categories.setdefault(entry["category"], []).append(entry)

    contents, sections = [], []
    for category, apps in categories.items():
        contents.append(f'\t\t\t\t<li><a href="#{slug(category)}">{escape(category)}</a> {len(apps)}</li>')
        sections.append("\n".join([
            f'\t\t\t<section id="{slug(category)}">',
            f"\t\t\t\t<h2>{escape(category)}</h2>",
            "\t\t\t\t<ul>",
            *(render_app(entry, summaries) for entry in apps),
            "\t\t\t\t</ul>",
            "\t\t\t</section>",
        ]))
    page = PAGE.format(site=SITE, count=len(entries), contents="\n".join(contents), sections="\n".join(sections))
    return stamp_assets(page)


def card_address(entry: dict) -> str:
    """The search that shows this app's card. Package IDs are unique, names nearly so."""
    links = entry["storeLinks"]
    return f"{SITE}?q={quote(links[0]['packageId'] if links else entry['name'])}"


def feed_times(entries: list[dict]) -> list[tuple[str, dict]]:
    """Newest first. Apps from the same day sit a second apart, since readers sort by time."""
    days: dict[str, list[dict]] = {}
    for entry in entries:
        days.setdefault(entry["added"], []).append(entry)
    return [
        (f"{day}T{timedelta(seconds=len(apps) - 1 - position)!s:0>8}Z", entry)
        for day, apps in sorted(days.items(), reverse=True)
        for position, entry in enumerate(apps)
    ]


def render_feed(entries: list[dict], summaries: dict[tuple[str, str], str]) -> str:
    newest = feed_times(entries)[:FEED_LENGTH]
    ET.register_namespace("", ATOM)
    feed = ET.Element(f"{{{ATOM}}}feed")

    def add(parent: ET.Element, name: str, text: str | None = None, **attributes: str) -> ET.Element:
        node = ET.SubElement(parent, f"{{{ATOM}}}{name}", attributes)
        node.text = text
        return node

    add(feed, "id", SITE)
    add(feed, "title", "New apps in Android FOSS")
    add(feed, "updated", newest[0][0])
    add(feed, "link", rel="self", type="application/atom+xml", href=f"{SITE}feed.xml")
    add(feed, "link", rel="alternate", type="text/html", href=f"{SITE}?sort=added")
    add(add(feed, "author"), "name", "Android FOSS")
    for time, entry in newest:
        item = add(feed, "entry")
        add(item, "id", card_address(entry))
        add(item, "title", entry["name"])
        add(item, "updated", time)
        add(item, "link", rel="alternate", type="text/html", href=card_address(entry))
        add(item, "link", rel="related", href=source_address(entry), title="Source code")
        add(item, "category", term=entry["category"])
        add(item, "summary", store_summary(entry, summaries) or f"Listed under {entry['category']}.")
    ET.indent(feed)
    body = NOT_XML.sub("", ET.tostring(feed, encoding="unicode"))
    return f'<?xml version="1.0" encoding="utf-8"?>\n{body}\n'
