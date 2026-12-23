#!/usr/bin/env python3
"""Find the day each app joined the list, from the git history of README.md."""

from __future__ import annotations

from collections import Counter
from datetime import date
import re
import subprocess


# Older versions of the list used "-" bullets and other F-Droid address formats.
ENTRY_RE = re.compile(r"^\s*[*-] \[\*\*(?P<name>.+?)\*\*\]\((?P<source>[^)\s]+)\)(?P<rest>.*)$", re.MULTILINE)
PACKAGE_RE = re.compile(r"(?:f-droid\.org|apt\.izzysoft\.de)/[^)\s]*?(?:/|fdid=)(?P<id>[\w-]+(?:\.[\w-]+)+)/?\)")

Identity = tuple[str, str]


def app_identities(name: str, source: str, packages: list[str]) -> list[Identity]:
    """The ways to recognize an app after a rename or a move, most reliable first."""
    return [
        *(("package", package) for package in packages),
        ("source", source.rstrip("/").casefold()),
        ("name", name.casefold()),
    ]


def shared_identities(apps: list[list[Identity]]) -> set[Identity]:
    """Identities that don't tell two apps apart. The same app listed twice doesn't count."""
    counts = Counter(identity for app in {tuple(app) for app in apps} for identity in set(app))
    return {identity for identity, count in counts.items() if count > 1}


def carry_dates(apps: list[list[Identity]], known: dict[Identity, str], default: str | None) -> list[str | None]:
    """Give each app the date of the earlier app it matches."""
    shared = shared_identities(apps)
    return [
        next((known[identity] for identity in app if identity in known and identity not in shared), default)
        for app in apps
    ]


def dates_by_identity(apps: list[list[Identity]], dates: list[str]) -> dict[Identity, str]:
    shared = shared_identities(apps)
    return {identity: date for app, date in zip(apps, dates) for identity in app if identity not in shared}


def readme_versions() -> list[tuple[str, str]]:
    """Every version of README.md on this branch as (date, text), oldest first."""
    log = subprocess.run(
        ["git", "log", "--first-parent", "-m", "--reverse", "--format=@%cs", "--raw", "--no-abbrev", "--", "README.md"],
        capture_output=True, check=True, encoding="utf-8",
    ).stdout
    versions = []
    for line in log.splitlines():
        if line.startswith("@"):
            day = line[1:]
        elif line.startswith(":") and line.split()[4] != "D":
            versions.append((day, line.split()[3]))
    blobs = subprocess.run(
        ["git", "cat-file", "--batch"],
        input="".join(f"{blob}\n" for _, blob in versions).encode(), capture_output=True, check=True,
    ).stdout
    texts, start = [], 0
    for day, _ in versions:
        header_end = blobs.index(b"\n", start)
        end = header_end + 1 + int(blobs[start:header_end].split()[2])
        texts.append((day, blobs[header_end + 1 : end].decode("utf-8", "replace")))
        start = end + 1
    return texts


def dates_from_versions(versions: list[tuple[str, str]]) -> dict[Identity, str]:
    """An app that left the list and came back counts from the day it came back."""
    known: dict[Identity, str] = {}
    for day, text in versions:
        apps = [
            app_identities(match["name"], match["source"], PACKAGE_RE.findall(match["rest"]))
            for match in ENTRY_RE.finditer(text)
        ]
        known = dates_by_identity(apps, carry_dates(apps, known, day))
    return known


def join_dates(apps: list[list[Identity]], known: dict[Identity, str]) -> list[str]:
    """Known dates first, then the git history, then today for an app that isn't committed yet."""
    dates = carry_dates(apps, known, None)
    if None not in dates:
        return dates
    try:
        history = dates_from_versions(readme_versions())
    except (OSError, subprocess.CalledProcessError):
        history = {}
    found = carry_dates(apps, history, date.today().isoformat())
    return [known_date or found_date for known_date, found_date in zip(dates, found)]
