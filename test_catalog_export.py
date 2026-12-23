#!/usr/bin/env python3
"""Offline tests for catalog JSON export."""

from __future__ import annotations

import unittest
import xml.etree.ElementTree as ET

from catalog_export import add_replaced_apps, export_catalog
from catalog_pages import FEED_LENGTH, render_feed


class CatalogExportTests(unittest.TestCase):
    def test_exports_category_source_host_and_package_ids(self) -> None:
        lines = [
            "# Android FOSS\n",
            "## - Apps -\n",
            "### - Browser\n",
            "* [**Example**](https://github.com/example/app) <sup>**[[F-Droid](https://f-droid.org/packages/org.example.app)]**</sup>\n",
        ]

        catalog = export_catalog(lines)
        entry = catalog["entries"][0]

        self.assertEqual(1, catalog["entryCount"])
        self.assertEqual("Example", entry["name"])
        self.assertEqual("Browser", entry["category"])
        self.assertEqual("github.com", entry["sourceHost"])
        self.assertEqual("org.example.app", entry["storeLinks"][0]["packageId"])

    def test_alternatives_must_name_listed_apps(self) -> None:
        entries = [{"name": "Maps"}, {"name": "Notes"}]
        add_replaced_apps(entries, {"Big Maps": ["Maps"], "Other Maps": ["Maps"]})
        self.assertEqual([{"name": "Maps", "replaces": ["Big Maps", "Other Maps"]}, {"name": "Notes"}], entries)

        with self.assertRaisesRegex(SystemExit, "aren't in the list: Gone"):
            add_replaced_apps(entries, {"Big Maps": ["Maps", "Gone"]})

    def test_feed_stays_valid_when_a_summary_holds_a_control_character(self) -> None:
        entry = {"name": "App", "category": "Tools", "sourceUrl": "https://example.test/app", "added": "2026-01-02",
                 "storeLinks": [{"store": "F-Droid", "url": "https://example.test", "packageId": "org.app"}]}
        feed = render_feed([entry], {("F-Droid", "org.app"): "Bad\x08\ud83d & good"})
        self.assertIn("Bad & good", [node.text for node in ET.fromstring(feed.encode()).iter()])

    def test_feed_lists_the_newest_apps_with_distinct_times_and_addresses(self) -> None:
        entries = [
            {
                "name": f"App {number}",
                "category": "Tools & More",
                "sourceUrl": f"https://github.com/example/{number}",
                "storeLinks": [{"store": "F-Droid", "packageId": f"org.example.app{number}"}] if number % 2 else [],
                "added": "2026-12-22" if number < 40 else "2026-09-06",
            }
            for number in range(80)
        ]
        atom = "{http://www.w3.org/2005/Atom}"
        items = ET.fromstring(render_feed(entries, {("F-Droid", "org.example.app1"): "Counts <things>"})).findall(f"{atom}entry")
        times = [item.findtext(f"{atom}updated") for item in items]

        self.assertEqual([entry["name"] for entry in entries[:FEED_LENGTH]], [item.findtext(f"{atom}title") for item in items])
        self.assertEqual(sorted(set(times), reverse=True), times)
        self.assertEqual(("2026-12-22T00:00:39Z", "2026-09-06T00:00:39Z"), (times[0], times[40]))
        self.assertTrue(items[0].findtext(f"{atom}id").endswith("?q=App%200"))
        self.assertTrue(items[1].findtext(f"{atom}id").endswith("?q=org.example.app1"))
        self.assertEqual("Counts <things>", items[1].findtext(f"{atom}summary"))


if __name__ == "__main__":
    unittest.main()
