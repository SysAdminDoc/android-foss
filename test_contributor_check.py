#!/usr/bin/env python3
"""Offline tests for contributor acceptance checks."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from catalog_check import AppEntry, StoreLink
from contributor_check import REVIEWED_ANTI_FEATURES, check_age, check_entries, check_source_url
from source_health import HealthResult


def days_ago(days: int) -> str:
    return (datetime.now(timezone.utc).date() - timedelta(days=days)).isoformat()


class ContributorCheckTests(unittest.TestCase):
    def test_blocked_anti_feature_is_error(self) -> None:
        entry = AppEntry(
            12,
            "Example",
            "https://example.test/source",
            (StoreLink("F-Droid", "https://f-droid.org/packages/org.example", "org.example", 12, "Example"),),
        )
        trust = {
            "Example": {
                "packages": [
                    {
                        "packageId": "org.example",
                        "license": "GPL-3.0-only",
                        "lastUpdated": "2026-06-28",
                        "antiFeatures": ["Tracking"],
                    }
                ]
            }
        }

        findings = check_entries([entry], trust, skip_network=True, timeout=1.0, stale_days=730)

        self.assertEqual(1, len(findings))
        self.assertEqual("ERROR", findings[0].level)

    def test_http_source_is_warning(self) -> None:
        entry = AppEntry(8, "Example", "http://example.test/source", ())

        findings = check_source_url(entry)

        self.assertEqual("WARN", findings[0].level)

    def test_own_guides_are_accepted_only_when_they_exist(self) -> None:
        self.assertEqual([], check_source_url(AppEntry(8, "Guide", "doc/OpenAndroidProjects.md", ())))
        self.assertEqual("ERROR", check_source_url(AppEntry(8, "Guide", "doc/Missing.md", ()))[0].level)
        self.assertEqual("ERROR", check_source_url(AppEntry(8, "Guide", "README.md", ()))[0].level)

    def test_reviewed_app_keeps_its_reason_and_covers_nothing_else(self) -> None:
        entry = AppEntry(12, "Tailscale", "https://example.test/source", ())
        package = {"packageId": "com.tailscale.ipn", "license": "BSD-3-Clause", "lastUpdated": "2026-06-28"}

        def levels(*anti_features: str) -> list[tuple[str, str]]:
            trust = {"Tailscale": {"packages": [{**package, "antiFeatures": list(anti_features)}]}}
            findings = check_entries([entry], trust, skip_network=True, timeout=1.0, stale_days=730)
            return [(finding.level, finding.message) for finding in findings]

        [(level, message)] = levels("Tracking")
        self.assertEqual("WARN", level)
        self.assertIn("client logging can be turned off", message)
        [(level, message)] = levels("KnownVuln", "Tracking")
        self.assertEqual("ERROR", level)
        self.assertTrue(message.endswith("blocked anti-features: KnownVuln"))

    def test_every_exception_has_a_reason(self) -> None:
        for package_id, (anti_features, reason) in REVIEWED_ANTI_FEATURES.items():
            with self.subTest(package=package_id):
                self.assertTrue(anti_features)
                self.assertGreater(len(reason), 20)

    def test_repository_under_six_months_is_an_error_with_its_date(self) -> None:
        entry = AppEntry(8, "Example", "https://github.com/example/project", ())
        young = days_ago(100)

        [finding] = check_age(entry, young)
        self.assertEqual("ERROR", finding.level)
        self.assertIn(young, finding.message)
        self.assertEqual([], check_age(entry, days_ago(200)))
        self.assertEqual("WARN", check_age(entry, None)[0].level)

    def test_live_checks_report_age_and_source_problems(self) -> None:
        url = "https://github.com/example/project"
        entry = AppEntry(8, "Example", url, ())
        cases = {
            "active": [],
            "archived": ["ERROR"],
            "replaced": ["ERROR"],
            "stale": ["WARN"],
            "unreachable": ["WARN"],
        }
        for status, expected in cases.items():
            result = HealthResult(url, status, "detail", ("Example",), (8,), created=days_ago(400))
            with self.subTest(status=status), patch("contributor_check.classify_all", return_value=[result]):
                findings = check_entries([entry], {}, skip_network=False, timeout=1.0, stale_days=730)
                self.assertEqual(expected, [finding.level for finding in findings])


if __name__ == "__main__":
    unittest.main()
