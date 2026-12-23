#!/usr/bin/env python3
"""Offline tests for popularity metadata helpers."""

from __future__ import annotations

from email.message import Message
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import popularity_metadata
from popularity_metadata import (
    batch_details,
    build_metadata,
    date_only,
    fetch_repo_metadata,
    github_token,
    latest_release,
    repo_details,
    send_twice,
    source_repo,
)


GITHUB_URL = "https://github.com/example/project"


def http_error(code: int, **headers: str) -> HTTPError:
    message = Message()
    for name, value in headers.items():
        message[name.replace("_", "-")] = value
    return HTTPError("https://api.example.test/", code, "error", message, None)


def details(**changes: object) -> dict[str, object]:
    record = {
        "url": GITHUB_URL,
        "repositoryId": 7,
        "archived": False,
        "stars": 5,
        "forks": 1,
        "openIssues": 2,
        "sourceCreated": "2020-01-02",
        "sourceUpdated": "2026-12-01",
        "sourcePushed": "2026-12-01",
        "latestReleaseTag": "v1",
        "latestReleaseDate": "2026-11-30",
    }
    return {**record, **changes}


class PopularityMetadataTests(unittest.TestCase):
    def test_github_repo_extracts_owner_and_name(self) -> None:
        repo = source_repo("https://github.com/example/project.git")

        self.assertIsNotNone(repo)
        self.assertEqual("example/project", repo.api_name)

    def test_date_only_normalizes_github_timestamp(self) -> None:
        self.assertEqual("2026-06-28", date_only("2026-06-28T12:34:56Z"))

    def test_source_repo_reads_codeberg_and_nested_gitlab_paths(self) -> None:
        self.assertEqual("group/sub/app", source_repo("https://gitlab.com/group/sub/app/-/tree/main").api_name)
        self.assertEqual("https://codeberg.org/api/v1/repos/owner/app", source_repo("https://codeberg.org/owner/app/src/branch/main").api_url)
        self.assertIsNone(source_repo("https://git.example.test/owner/app"))
        self.assertIsNone(source_repo("https://github.com/owner"))

    def test_codeberg_push_date_comes_from_the_main_branch(self) -> None:
        def answer(url: str, *_: object) -> tuple[int, dict[str, object]]:
            if url.endswith("/branches/main"):
                return 200, {"commit": {"timestamp": "2026-05-06T10:00:00+02:00"}}
            return 200, {
                "id": 9,
                "html_url": "https://codeberg.org/owner/app",
                "archived": True,
                "stars_count": 3,
                "created_at": "2021-01-01T00:00:00Z",
                "default_branch": "main",
            }

        with patch("popularity_metadata.request_json", side_effect=answer):
            record = repo_details(source_repo("https://codeberg.org/owner/app"), None, 1.0)

        self.assertEqual((9, True, 3), (record["repositoryId"], record["archived"], record["stars"]))
        self.assertEqual("2026-05-06", record["sourcePushed"])

    def test_gitlab_projects_are_matched_by_path_in_any_order(self) -> None:
        node = {
            "id": "gid://gitlab/Project/12",
            "fullPath": "Group/App",
            "webUrl": "https://gitlab.com/Group/App",
            "archived": False,
            "createdAt": "2022-02-03T00:00:00Z",
            "releases": {
                "nodes": [
                    {
                        "tagName": "v2",
                        "releasedAt": "2026-03-04T00:00:00Z",
                        "assets": {"links": {"nodes": [{"name": "Download", "url": "https://example.test/App.APK"}]}},
                    }
                ]
            },
        }
        repos = [source_repo("https://gitlab.com/group/gone"), source_repo("https://gitlab.com/group/app")]
        with patch("popularity_metadata.request_json", return_value=(200, {"data": {"projects": {"nodes": [node]}}})):
            found = batch_details(repos, None, 1.0)

        self.assertEqual(["https://gitlab.com/group/app"], list(found))
        record = found["https://gitlab.com/group/app"]
        self.assertEqual((12, "v2", "2026-03-04"), (record["repositoryId"], record["latestReleaseTag"], record["latestReleaseDate"]))
        self.assertTrue(record["releaseHasApk"])

    def test_batch_without_projects_falls_back_to_single_requests(self) -> None:
        repo = source_repo("https://gitlab.com/group/app")
        for reply in ({"data": {"projects": None}, "errors": ["timeout"]}, {"data": None}, {"data": {"projects": {"nodes": [None]}}},
                      {"data": {"projects": {"nodes": [{"fullPath": "group/app"}]}}}, None):
            with patch("popularity_metadata.request_json", return_value=(200, reply)), patch("builtins.print"):
                self.assertEqual({}, batch_details([repo], None, 1.0))

    def test_reply_cut_short_is_reported_and_keeps_the_last_good_record(self) -> None:
        previous = {"repositoryId": 12, "stars": 99, "available": True}
        project = {"id": "gid://gitlab/Project/12", "fullPath": "group/app"}
        gitlab = [{"data": {"projects": {"nodes": [node]}}} for node in (project, {**project, "id": "5"}, {**project, "id": ""})]
        gitlab.append({"data": {"projects": {"nodes": []}}, "errors": [{"message": "Timeout on validation of query"}]})
        whole = {"id": 12, "archived": False, "stargazers_count": 5, "stars_count": 5, "forks_count": 1,
                 "created_at": "2020-01-02T00:00:00Z", "updated_at": "2026-12-01T00:00:00Z", "default_branch": "main"}
        replies = {
            "https://gitlab.com/group/app": gitlab,
            "https://codeberg.org/group/app": [{"id": 12}, [], None, "busy", whole],
            GITHUB_URL: [{"id": 12}, [], None, "busy", whole, {**whole, "tag_name": "v1", "id": "12"}],
        }
        for url, bodies in replies.items():
            for body in bodies:
                with (
                    self.subTest(url=url, body=body),
                    patch("popularity_metadata.github_token", return_value="token"),
                    patch("popularity_metadata.load_repos", return_value=[source_repo(url)]),
                    patch("popularity_metadata.request_json", return_value=(200, body)),
                    patch("builtins.print"),
                ):
                    metadata, problems = build_metadata(None, 1, 1.0, {url: previous})
                    self.assertTrue(problems[url].startswith("unchecked"), problems)
                    self.assertEqual(previous, metadata["sources"][url])

    def test_github_batch_leaves_out_a_repository_named_in_an_error(self) -> None:
        node = {
            "url": GITHUB_URL, "databaseId": 7, "isArchived": False, "stargazerCount": 5, "forkCount": 1,
            "issues": {"totalCount": 1}, "pullRequests": {"totalCount": 1}, "latestRelease": None,
            "createdAt": "2020-01-02T00:00:00Z", "updatedAt": "2026-12-01T00:00:00Z", "pushedAt": "2026-12-01T00:00:00Z",
        }
        repos = [source_repo(GITHUB_URL), source_repo("https://github.com/example/other")]
        partial = {"data": {"r0": node, "r1": node}, "errors": [{"path": ["r1", "latestRelease"], "message": "timeout"}]}
        unnamed = {**partial, "errors": [{"message": "Something went wrong"}]}
        for reply, expected in ((partial, [GITHUB_URL]), (unnamed, []), ({"data": partial["data"]}, [repo.source_url for repo in repos])):
            with self.subTest(errors=reply.get("errors")), patch("popularity_metadata.request_json", return_value=(200, reply)), patch("builtins.print"):
                self.assertEqual(expected, list(batch_details(repos, "token", 1.0)))

    def test_missing_github_cli_means_signed_out(self) -> None:
        with patch("popularity_metadata.subprocess.run", side_effect=FileNotFoundError):
            self.assertIsNone(github_token())

    def test_release_without_an_apk_is_not_an_android_download(self) -> None:
        release = {"tag_name": "v3", "assets": [{"name": "tool.jar"}, {"name": "tool.apk.sig"}]}
        with patch("popularity_metadata.request_json", return_value=(200, release)):
            self.assertFalse(latest_release(source_repo(GITHUB_URL), None, 1.0)["releaseHasApk"])

    def test_changed_repository_id_is_reported_and_the_old_one_kept(self) -> None:
        record, problem = fetch_repo_metadata(source_repo(GITHUB_URL), None, 1.0, {"repositoryId": 6}, details())

        self.assertEqual("replaced: repository ID was 6, is now 7", problem)
        self.assertEqual(6, record["repositoryId"])
        self.assertFalse(record["available"])
        self.assertIsNone(record["stars"])

    def test_replaced_repository_fails_the_run(self) -> None:
        with (
            patch("sys.argv", ["popularity_metadata.py", "--output", "unused.json"]),
            patch("popularity_metadata.build_metadata", return_value=({"coverage": {"available": 0, "repositories": 1}}, {GITHUB_URL: "replaced: x"})),
            patch("pathlib.Path.write_text"),
            patch("builtins.print"),
        ):
            self.assertEqual(1, popularity_metadata.main())

    def test_archived_repository_is_recorded_and_reported(self) -> None:
        record, problem = fetch_repo_metadata(source_repo(GITHUB_URL), None, 1.0, None, details(archived=True))

        self.assertEqual("archived", problem)
        self.assertTrue(record["archived"])
        self.assertTrue(record["available"])
        self.assertNotIn("url", record)

    def test_missing_repository_is_not_an_outage(self) -> None:
        previous = {"repositoryId": 7, "stars": 5, "available": True}
        repo = source_repo(GITHUB_URL)
        with patch("popularity_metadata.request_json", side_effect=http_error(404)):
            missing, missing_problem = fetch_repo_metadata(repo, None, 1.0, previous)
        with patch("popularity_metadata.request_json", side_effect=http_error(429)):
            limited, limited_problem = fetch_repo_metadata(repo, None, 1.0, previous)

        self.assertEqual("missing: HTTP 404", missing_problem)
        self.assertFalse(missing["available"])
        self.assertTrue(limited_problem.startswith("unchecked"))
        self.assertEqual(previous, limited)

    def test_rate_limited_batch_sends_no_single_requests(self) -> None:
        repo = source_repo(GITHUB_URL)
        with patch("popularity_metadata.request_json", side_effect=http_error(403, Retry_After="600")) as request, patch("builtins.print"):
            found = batch_details([repo], "token", 1.0)
            record, problem = fetch_repo_metadata(repo, "token", 1.0, {"repositoryId": 7}, found[repo.source_url])

        self.assertEqual(1, request.call_count)
        self.assertTrue(problem.startswith("unchecked"))
        self.assertEqual({"repositoryId": 7}, record)

    def test_dropped_connection_is_tried_again_and_a_404_is_not(self) -> None:
        tries: list[int] = []

        def dropped_once() -> str:
            tries.append(1)
            if len(tries) == 1:
                raise ConnectionResetError
            return "answer"

        def gone() -> None:
            tries.append(1)
            raise http_error(404)

        with patch("popularity_metadata.time.sleep"):
            self.assertEqual("answer", send_twice(dropped_once))
            tries.clear()
            with self.assertRaises(HTTPError):
                send_twice(gone)
        self.assertEqual(1, len(tries))

    def test_metadata_says_when_it_was_generated(self) -> None:
        repo = source_repo(GITHUB_URL)
        with (
            patch("popularity_metadata.github_token", return_value=None),
            patch("popularity_metadata.load_repos", return_value=[repo]),
            patch("popularity_metadata.batch_details", return_value={GITHUB_URL: details()}),
        ):
            metadata, problems = build_metadata(None, 1, 1.0, {})

        self.assertRegex(metadata["generatedAt"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual({}, problems)
        self.assertEqual(7, metadata["sources"][GITHUB_URL]["repositoryId"])


if __name__ == "__main__":
    unittest.main()
