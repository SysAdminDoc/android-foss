#!/usr/bin/env python3
"""Offline tests for trust metadata generation."""

from __future__ import annotations

import unittest

from catalog_check import AppEntry, StoreLink
from contributor_check import trust_packages
from trust_metadata import (
    RepoIndex,
    build_catalog,
    manifest_permissions,
    missing_packages,
    normalize_index,
    offered_version,
    ANDROID_PERMISSIONS,
    package_metadata,
)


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
                    "suggestedVersionCode": "5",
                    "sourceCode": "https://example.test/source",
                    "localized": {
                        "de": {"summary": "Beispiel"},
                        "en-US": {"summary": "An example\n app"},
                        "es": {"summary": "Una app de ejemplo"},
                    },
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
                        "minSdkVersion": 26,
                        "srcname": "org.example.app_5_src.tar.gz",
                        "antiFeatures": ["KnownVuln"],
                        "uses-permission": [
                            ["android.permission.INTERNET", None],
                            ["android.permission.POST_NOTIFICATIONS", None],
                            ["android.permission.READ_EXTERNAL_STORAGE", 33],
                            ["android.permission.ACCESS_FINE_LOCATION", 32],
                            ["android.permission.WRITE_EXTERNAL_STORAGE", 28],
                            ["android.permission.health.READ_STEPS", None],
                            ["org.example.app.INTERNAL", None],
                        ],
                        "uses-permission-sdk-23": [["android.permission.CAMERA", None]],
                    },
                    {
                        # A test build that the store doesn't offer.
                        "packageName": "org.example.app",
                        "versionCode": 6,
                        "minSdkVersion": 34,
                        "uses-permission": [["android.permission.RECORD_AUDIO", None]],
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
        # Permissions capped below Android 13 (API 33) are never granted there, so they don't count.
        self.assertEqual(6, package["permissionCount"])
        self.assertEqual(["android.permission.CAMERA", "android.permission.health.READ_STEPS"], package["sensitivePermissions"])
        self.assertEqual(
            ["android.permission.INTERNET", "android.permission.POST_NOTIFICATIONS", "android.permission.READ_EXTERNAL_STORAGE"],
            package["otherPermissions"],
        )
        self.assertEqual(26, package["minSdk"])
        self.assertEqual({"en": "An example app", "es": "Una app de ejemplo"}, package["summary"])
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

    def test_store_version_wins_over_a_test_build(self) -> None:
        old, new = {"versionCode": 3}, {"versionCode": 9}
        self.assertEqual(old, offered_version({"suggestedVersionCode": "3"}, [new, old]))
        self.assertEqual(old, offered_version({}, [{**new, "releaseChannels": ["Beta"]}, old]))
        # A store can suggest a version it hasn't built yet, or name one that's gone. The closest one counts then.
        self.assertEqual(new, offered_version({"suggestedVersionCode": "12"}, [new, old]))
        self.assertEqual(new, offered_version({"suggestedVersionCode": "2"}, [new, old]))
        self.assertIsNone(offered_version({}, []))
        odd = {"versionCode": None, "manifest": None}
        self.assertEqual(new, offered_version({"suggestedVersionCode": "latest"}, [odd, new, old]))

    def test_an_app_that_borrows_the_android_name_is_not_android(self) -> None:
        for name in ("android.permission.INTERNET", "com.android.launcher.permission.INSTALL_SHORTCUT", "com.android.vending.BILLING"):
            self.assertTrue(ANDROID_PERMISSIONS.match(name), name)
        self.assertFalse(ANDROID_PERMISSIONS.match("com.android.geto.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"))

    def test_v2_index_metadata_is_supported(self) -> None:
        data = {
            "repo": {"timestamp": 5678},
            "packages": {
                "org.example.app": {
                    "metadata": {
                        "license": "Apache-2.0",
                        "lastUpdated": 1780528236000,
                        "sourceCode": "https://example.test/source",
                        "summary": {"en-US": "An example app"},
                    },
                    "versions": {
                        "abc": {
                            "manifest": {
                                "versionCode": 10,
                                "usesSdk": {"minSdkVersion": 24, "targetSdkVersion": 35},
                                "usesPermission": [
                                    {"name": "android.permission.RECORD_AUDIO"},
                                    {"name": "android.permission.READ_CONTACTS", "maxSdkVersion": 32},
                                ],
                            },
                            "src": {"name": "/org.example.app_10_src.tar.gz"},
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

        package = package_metadata("F-Droid", "org.example.app", repo)
        self.assertEqual(24, package["minSdk"])
        self.assertEqual({"en": "An example app"}, package["summary"])
        self.assertEqual(["Tracking"], package["antiFeatures"])
        self.assertTrue(package["sourceArchive"])


if __name__ == "__main__":
    unittest.main()
