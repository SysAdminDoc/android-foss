#!/usr/bin/env python3
"""Offline tests for source health classification."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import source_health
from popularity_metadata import RepoMissing
from source_health import HealthResult, SourceTarget, classify, classify_github, classify_http


def target(url: str = "https://github.com/example/project", repository_id: int | None = None) -> SourceTarget:
    return SourceTarget(url=url, names=("Example",), lines=(42,), repository_id=repository_id)


def details(url: str, **changes: object) -> dict[str, object]:
    today = datetime.now(timezone.utc).date().isoformat()
    record = {"url": url, "repositoryId": 7, "archived": False, "sourceCreated": "2020-01-02", "sourcePushed": today}
    return {**record, **changes}


class SourceHealthTests(unittest.TestCase):
    def test_github_archived_repository_is_reported(self) -> None:
        data = {
            "html_url": "https://github.com/example/project",
            "archived": True,
            "pushed_at": "2026-01-01T00:00:00Z",
        }
        with patch("source_health.request_json", return_value=(200, "https://api.github.com/repos/example/project", {}, data)):
            result = classify_github(target(), timeout=1.0, stale_days=730)

        self.assertIsNotNone(result)
        self.assertEqual("archived", result.status)

    def test_github_canonical_url_change_is_moved(self) -> None:
        data = {
            "html_url": "https://github.com/new-owner/project",
            "archived": False,
            "pushed_at": "2026-01-01T00:00:00Z",
        }
        with patch("source_health.request_json", return_value=(200, "https://api.github.com/repos/example/project", {}, data)):
            result = classify_github(target(), timeout=1.0, stale_days=730)

        self.assertIsNotNone(result)
        self.assertEqual("moved", result.status)
        self.assertEqual("https://github.com/new-owner/project", result.final_url)

    def test_github_old_push_is_stale(self) -> None:
        pushed_at = datetime.now(timezone.utc) - timedelta(days=731)
        data = {
            "html_url": "https://github.com/example/project",
            "archived": False,
            "pushed_at": pushed_at.isoformat().replace("+00:00", "Z"),
        }
        with patch("source_health.request_json", return_value=(200, "https://api.github.com/repos/example/project", {}, data)):
            result = classify_github(target(), timeout=1.0, stale_days=730)

        self.assertIsNotNone(result)
        self.assertEqual("stale", result.status)

    def test_http_redirect_is_moved(self) -> None:
        with patch("source_health.request_url", return_value=(200, "https://new.example/project", {})):
            result = classify_http(target("https://old.example/project"), timeout=1.0)

        self.assertEqual("moved", result.status)
        self.assertEqual("https://new.example/project", result.final_url)

    def test_http_404_is_missing(self) -> None:
        error = HTTPError("https://old.example/project", 404, "Not Found", {}, None)
        with patch("source_health.request_url", side_effect=error):
            result = classify_http(target("https://old.example/project"), timeout=1.0)

        self.assertEqual("missing", result.status)

    def test_archived_repository_that_moved_is_reported_as_archived(self) -> None:
        data = {"id": 7, "html_url": "https://github.com/new-owner/project", "archived": True}
        with patch("source_health.request_json", return_value=(200, "https://api.github.com/repositories/7", {}, data)):
            alone = classify_github(target(), timeout=1.0, stale_days=730)
        batched = classify(target(), 1.0, 730, "token", details("https://github.com/new-owner/project", archived=True))

        for result in (alone, batched):
            self.assertEqual("archived", result.status)
            self.assertIn("https://github.com/new-owner/project", result.detail)
            self.assertEqual("https://github.com/new-owner/project", result.final_url)

    def test_different_repository_id_is_replaced_on_every_host(self) -> None:
        for url in ("https://github.com/example/project", "https://codeberg.org/example/project", "https://gitlab.com/example/project"):
            with self.subTest(url=url):
                self.assertEqual("replaced", classify(target(url, 6), 1.0, 730, None, details(url)).status)
                self.assertEqual("active", classify(target(url, 7), 1.0, 730, None, details(url)).status)

    def test_replaced_repository_fails_the_run(self) -> None:
        result = HealthResult("https://github.com/example/project", "replaced", "", ("Example",), (42,))
        with (
            patch("sys.argv", ["source_health.py"]),
            patch("source_health.load_targets", return_value=[target()]),
            patch("source_health.classify_all", return_value=[result]),
            patch("builtins.print"),
        ):
            self.assertEqual(1, source_health.main())

    def test_token_is_sent_only_when_there_is_one(self) -> None:
        for token, expected in (("secret", "Bearer secret"), (None, None)):
            with patch("source_health.urlopen", side_effect=HTTPError("", 404, "Not Found", {}, None)) as opened:
                result = classify_github(target(), timeout=1.0, stale_days=730, token=token)
            self.assertEqual("missing", result.status)
            self.assertEqual(expected, opened.call_args.args[0].get_header("Authorization"))

    def test_outages_and_rate_limits_are_not_missing(self) -> None:
        def refused(message: str) -> HTTPError:
            return HTTPError("", 403, "Forbidden", {"X-RateLimit-Remaining": "4990"}, BytesIO(json.dumps({"message": message}).encode()))

        cases = {
            refused("You have exceeded a secondary rate limit."): "rate-limited",
            refused("Repository access blocked"): "missing",
            refused("Something else"): "unreachable",
            HTTPError("", 403, "Forbidden", {"X-RateLimit-Remaining": "0"}, None): "rate-limited",
            HTTPError("", 403, "Forbidden", {"Retry-After": "600"}, None): "rate-limited",
            HTTPError("", 451, "Unavailable", {}, None): "missing",
            HTTPError("", 502, "Bad Gateway", {}, None): "unreachable",
            ConnectionResetError("dropped"): "unreachable",
        }
        for error, status in cases.items():
            with self.subTest(status=status), patch("source_health.request_json", side_effect=error):
                self.assertEqual(status, classify_github(target(), timeout=1.0, stale_days=730).status)

    def test_renamed_gitlab_project_is_found_through_its_old_page(self) -> None:
        with (
            patch("source_health.repo_details", side_effect=RepoMissing("not found")),
            patch("source_health.request_url", return_value=(200, "https://gitlab.com/new/project", {})),
        ):
            result = classify(target("https://gitlab.com/old/project"), 1.0, 730)

        self.assertEqual("moved", result.status)


if __name__ == "__main__":
    unittest.main()
