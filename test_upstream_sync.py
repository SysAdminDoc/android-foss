#!/usr/bin/env python3
"""Offline tests for the upstream comparison."""

from __future__ import annotations

import unittest

from upstream_sync import compare


def line(name: str, repository: str, package: str = "", izzy: str = "") -> str:
    links = [f"[[F-Droid](https://f-droid.org/packages/{package})]"] if package else []
    links += [f"[[IzzyOnDroid](https://apt.izzysoft.de/fdroid/index/apk/{izzy})]"] if izzy else []
    store = f" <sup>**{' '.join(links)}**</sup>" if links else ""
    return f"* [**{name}**](https://github.com/{repository}){store}"


BASE = "\n".join([
    line("Steady", "steady/app", "org.steady"),
    line("Dropped", "dropped/app"),
    line("Retired", "retired/app"),
    line("Also Retired", "also/retired"),
    line("Mover", "old/mover", "org.mover"),
    line("Renamed", "renamed/app", "org.renamed"),
    line("Unwanted", "unwanted/app"),
    line("Trimmed", "old/trimmed", "org.trimmed", "org.trimmed"),
    line("Guides \u2013 Privacy", "guides/privacy"),
])
UPSTREAM = "\n".join([
    line("Steady", "steady/app", "org.steady"),
    line("Dropped", "dropped/app"),
    line("Mover", "new/mover", "org.mover"),
    line("Better Name", "renamed/app", "org.renamed"),
    line("Unwanted", "unwanted/app", "org.unwanted"),
    line("Fresh", "fresh/app"),
    line("Early", "early/app"),
    line("Trimmed", "new/trimmed", "org.trimmed", "org.trimmed"),
    line("Guides \u2013 Privacy", "guides/privacy"),
])
FORK = "\n".join([
    line("Steady", "steady/app", "org.steady"),
    line("Retired", "retired/app"),
    line("Mover", "old/mover", "org.mover"),
    line("Better Name", "renamed/app", "org.renamed"),
    line("Early", "early/app"),
    line("Trimmed", "new/trimmed", "org.trimmed"),
    line("Guides: Privacy", "elsewhere/privacy"),
])


class UpstreamSyncTests(unittest.TestCase):
    def test_every_change_says_where_this_list_stands(self) -> None:
        self.assertEqual({
            "Added upstream": [
                "Fresh <https://github.com/fresh/app>: NEW",
                "Early <https://github.com/early/app>: already here",
            ],
            "Removed upstream": [
                "Retired <https://github.com/retired/app>: STILL HERE",
                "Also Retired <https://github.com/also/retired>: already gone here",
            ],
            "Changed upstream": [
                "Mover: source https://github.com/old/mover -> https://github.com/new/mover: NOT APPLIED (source)",
                "Better Name: name Renamed -> Better Name: already the same here",
                "Unwanted: F-Droid none -> org.unwanted: left out here on purpose",
                "Trimmed: source https://github.com/old/trimmed -> https://github.com/new/trimmed: already the same here",
            ],
            "Left out here on purpose": ["Dropped", "Unwanted"],
        }, compare(BASE, UPSTREAM, FORK))


if __name__ == "__main__":
    unittest.main()
