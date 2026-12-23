#!/usr/bin/env python3
"""Render the catalog as a plain HTML list that works without JavaScript."""

from __future__ import annotations

from html import escape
import re


SITE = "https://sysadmindoc.github.io/android-foss/"
# The guides in doc/ are listed by path, and GitHub renders them.
REPOSITORY_FILES = "https://github.com/SysAdminDoc/android-foss/blob/master/"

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
    summary = store_summary(entry, summaries)
    return "\t\t\t\t<li>" + " ".join(links) + (f"<p>{escape(summary)}</p>" if summary else "") + "</li>"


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
    return PAGE.format(site=SITE, count=len(entries), contents="\n".join(contents), sections="\n".join(sections))
