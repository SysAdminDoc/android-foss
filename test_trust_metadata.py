#!/usr/bin/env python3
"""Offline tests for trust metadata generation."""

from __future__ import annotations

import unittest

from catalog_check import AppEntry, StoreLink
from contributor_check import trust_packages
from trust_metadata import RepoIndex, build_catalog, manifest_permissions, missing_packages, normalize_index


class TrustMetadataTests(unittest.TestCase):
    def test_v1_index_extracts_anti_features_and_sensitive_permissions(self) -> None:
        data = {
            "repo": {"timestamp": 1234},
            "apps": [
                {
                    "packageName": "org.example.app",
                    "license": "GPL-3.0-only",
                    "lastUpdated": 1780528236000,
                    "antiFeatures": ["NonFreeNet"],
                    "sourceCode": "https://example.test/source",
                }
            ],
            "packages": {
                "org.example.app": [
                    {
                        "packageName": "org.example.app",
                        "versionCode": 4,
                        "uses-permission": [["android.permission.READ_SMS", None]],
                    },
                    {
                        "packageName": "org.example.app",
                        "versionCode": 5,
                        "srcname": "org.example.app_5_src.tar.gz",
                        "antiFeatures": ["KnownVuln"],
                        "uses-permission": [
                            ["android.permission.INTERNET", None],
                            ["android.permission.WRITE_EXTERNAL_STORAGE", 28],
                        ],
                        "uses-permission-sdk-23": [["android.permission.CAMERA", None]],
                    },
                ]
            },
        }
        fdroid = normalize_index("F-Droid", "fdroid.json", data)
        izzy = RepoIndex("IzzyOnDroid", "izzy.json", None, {}, {})
        entry = AppEntry(
            7,
            "Example",
            "https://example.test/source",
            (StoreLink("F-Droid", "https://f-droid.org/packages/org.example.app", "org.example.app", 7, "Example"),),
        )

        catalog = build_catalog([entry], fdroid, izzy, verify=False, timeout=1.0)
        package = catalog["entries"]["Example"]["packages"][0]

        self.assertEqual(["KnownVuln", "NonFreeNet"], package["antiFeatures"])
        self.assertEqual(3, package["permissionCount"])
        self.assertEqual(
            ["android.permission.CAMERA", "android.permission.WRITE_EXTERNAL_STORAGE"],
            package["sensitivePermissions"],
        )
        self.assertEqual("2026-06-03", package["lastUpdated"])
        self.assertTrue(package["sourceArchive"])

    def test_apps_sharing_a_name_keep_their_own_packages(self) -> None:
        apps = {name: {"packageName": name, "license": "MIT"} for name in ("org.one.messages", "org.two.messages")}
        fdroid = RepoIndex("F-Droid", "fdroid.json", None, apps, {})
        izzy = RepoIndex("IzzyOnDroid", "izzy.json", None, {}, {})
        entries = [
            AppEntry(
                line,
                "Messages",
                f"https://example.test/{name}",
                (StoreLink("F-Droid", f"https://f-droid.org/packages/{name}", name, line, "Messages"),),
            )
            for line, name in enumerate(apps, start=1)
        ]

        trust = build_catalog(entries, fdroid, izzy, verify=False, timeout=1.0)["entries"]

        self.assertEqual(
            [["org.one.messages"], ["org.two.messages"]],
            [[package["packageId"] for package in trust_packages(entry, trust)] for entry in entries],
        )

    def test_packages_that_left_their_store_are_reported(self) -> None:
        apps = {"org.example.app": {"packageName": "org.example.app"}}
        fdroid = RepoIndex("F-Droid", "fdroid.json", None, apps, {})
        izzy = RepoIndex("IzzyOnDroid", "izzy.json", None, {}, {})
        entry = AppEntry(
            7,
            "Example",
            "https://example.test/source",
            (
                StoreLink("F-Droid", "https://f-droid.org/packages/org.example.app", "org.example.app", 7, "Example"),
                StoreLink("IzzyOnDroid", "https://apt.izzysoft.de/packages/org.example.app", "org.example.app", 7, "Example"),
            ),
        )

        self.assertEqual([entry.store_links[1]], missing_packages([entry], fdroid, izzy))

    def test_v2_index_metadata_is_supported(self) -> None:
        data = {
            "repo": {"timestamp": 5678},
            "packages": {
                "org.example.app": {
                    "metadata": {
                        "license": "Apache-2.0",
                        "lastUpdated": 1780528236000,
                        "sourceCode": "https://example.test/source",
                    },
                    "versions": {
                        "abc": {
                            "manifest": {
                                "versionCode": 10,
                                "usesPermission": [{"name": "android.permission.RECORD_AUDIO"}],
                            },
                            "antiFeatures": {"Tracking": {}},
                        }
                    },
                }
            },
        }
        repo = normalize_index("F-Droid", "fdroid.json", data)

        self.assertIn("org.example.app", repo.apps)
        self.assertEqual(1, len(repo.versions["org.example.app"]))
        self.assertEqual(["android.permission.RECORD_AUDIO"], manifest_permissions(repo.versions["org.example.app"][0]))


if __name__ == "__main__":
    unittest.main()
