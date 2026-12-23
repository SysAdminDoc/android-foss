#!/usr/bin/env python3
"""Generate optional activity data from GitHub, Codeberg and GitLab, and spot replaced repositories."""

from __future__ import annotations

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from http.client import HTTPException
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, Callable
from urllib.error import HTTPError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

from catalog_check import README, parse_entries


OUTPUT = Path("catalog-popularity.json")
USER_AGENT = "android-foss-popularity-metadata/0.2"
API_ROOTS = {
    "github.com": "https://api.github.com/repos/",
    "codeberg.org": "https://codeberg.org/api/v1/repos/",
    "gitlab.com": "https://gitlab.com/api/graphql",
}
# The repository isn't public any more: not found, gone, or taken down.
GONE_CODES = {404, 410, 451}
NETWORK_ERRORS = (OSError, HTTPException)
# What reading a reply raises when it isn't shaped the way the API documents.
UNREADABLE = (AttributeError, LookupError, TypeError, ValueError)
# Every public repository has these. Without them the reply was cut short.
REQUIRED = {"repositoryId": int, "archived": bool, "stars": int, "forks": int, "sourceCreated": str, "sourceUpdated": str}
LONGEST_WAIT = 90
GITHUB_GRAPHQL = "https://api.github.com/graphql"
GITHUB_BATCH = 25
GITHUB_FIELDS = """{
  url databaseId isArchived stargazerCount forkCount createdAt updatedAt pushedAt
  issues(states: OPEN) { totalCount } pullRequests(states: OPEN) { totalCount }
  latestRelease { tagName publishedAt releaseAssets(first: 100) { nodes { name } } }
}"""
# GitLab's REST API stops anonymous callers after a few dozen requests an hour. One GraphQL request covers 50 projects.
GITLAB_BATCH = 50
GITLAB_QUERY = """query($paths: [String!]) {
  projects(fullPaths: $paths, first: 50) {
    nodes {
      id fullPath webUrl archived starCount forksCount openIssuesCount createdAt lastActivityAt
      releases(first: 1, sort: RELEASED_AT_DESC) {
        nodes { tagName releasedAt assets { links { nodes { name url } } } }
      }
      repository { tree { lastCommit { committedDate } } }
    }
  }
}"""


@dataclass(frozen=True)
class SourceRepo:
    source_url: str
    host: str
    api_name: str

    @property
    def api_url(self) -> str:
        return API_ROOTS[self.host] + self.api_name


class RepoMissing(Exception):
    """The host answered, and the repository isn't public there any more."""


def github_token() -> str | None:
    """The GitHub CLI's token, or None to carry on signed out when the CLI isn't there or isn't signed in."""
    try:
        result = subprocess.run(["gh", "auth", "token"], check=False, capture_output=True, text=True)
    except OSError:
        return None
    if result.returncode != 0:
        return None
    token = result.stdout.strip()
    return token or None


def source_repo(source_url: str) -> SourceRepo | None:
    parsed = urlparse(source_url)
    host = parsed.netloc.lower()
    if host not in API_ROOTS:
        return None
    path = parsed.path.split("/-/")[0] if host == "gitlab.com" else parsed.path
    parts = [part for part in path.strip("/").split("/") if part]
    if len(parts) < 2:
        return None
    name = "/".join(parts if host == "gitlab.com" else parts[:2]).removesuffix(".git")
    return SourceRepo(source_url, host, name)


def error_message(error: HTTPError) -> str:
    """What the API said went wrong. The reply can only be read once, so it's kept on the error."""
    if not hasattr(error, "api_message"):
        try:
            reply = json.loads(error.read()) if error.fp else {}
        except NETWORK_ERRORS + (ValueError,):
            reply = {}
        error.api_message = str(reply.get("message") or "") if isinstance(reply, dict) else ""
    return error.api_message


def rate_limited(error: Exception) -> bool:
    if not isinstance(error, HTTPError) or error.code not in {403, 429}:
        return False
    if error.code == 429 or error.headers.get("X-RateLimit-Remaining") == "0" or "Retry-After" in error.headers:
        return True
    # GitHub's burst limit can answer 403 with hourly requests to spare, and only the message says so.
    return "rate limit" in error_message(error).lower()


def retry_delay(error: Exception) -> float | None:
    """Seconds to wait before one more try, or None when another try won't help."""
    if not isinstance(error, HTTPError) or error.code >= 499:
        return 2
    wait = str(error.headers.get("Retry-After") or "")
    return int(wait) + 1 if rate_limited(error) and wait.isdigit() and int(wait) <= LONGEST_WAIT else None


def send_twice(send: Callable[[], Any]) -> Any:
    try:
        return send()
    except NETWORK_ERRORS as error:
        delay = retry_delay(error)
        if delay is None:
            raise
        time.sleep(delay)
        return send()


def request_json(url: str, token: str | None, timeout: float, body: dict[str, Any] | None = None) -> tuple[int, Any]:
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")

    def send() -> tuple[int, Any]:
        with urlopen(Request(url, data=data, headers=headers), timeout=timeout) as response:
            return response.status, json.load(response)

    return send_twice(send)


def date_only(value: Any) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return None


def has_apk(files: list[dict[str, Any]]) -> bool:
    return any(str(file.get(key) or "").lower().endswith(".apk") for file in files for key in ("name", "url"))


def github_details(repos: list[SourceRepo], token: str, timeout: float) -> dict[str, dict[str, Any]]:
    """Records for up to GITHUB_BATCH repositories by source URL. One GitHub doesn't return is left out."""
    fields = "\n".join(
        f"r{index}: repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {GITHUB_FIELDS}"
        for index, (owner, name) in enumerate(repo.api_name.split("/") for repo in repos)
    )
    _, reply = request_json(GITHUB_GRAPHQL, token, timeout, {"query": f"query {{ {fields} }}"})
    if not reply.get("data"):
        raise ValueError(f"GitHub returned no data: {reply.get('errors') or reply.get('message')}")
    # A repository can come back in part, with an error that names it. An error that names none may be about any of them.
    failed = {error["path"][0] for error in reply.get("errors") or []}
    nodes = [None if f"r{index}" in failed else reply["data"].get(f"r{index}") for index in range(len(repos))]
    return {repo.source_url: github_record(node) for repo, node in zip(repos, nodes) if node}


def github_record(node: dict[str, Any]) -> dict[str, Any]:
    release = node.get("latestRelease") or {}
    return {
        "url": node["url"],
        "repositoryId": node["databaseId"],
        "archived": node["isArchived"],
        "stars": node["stargazerCount"],
        "forks": node["forkCount"],
        "openIssues": node["issues"]["totalCount"] + node["pullRequests"]["totalCount"],
        "sourceCreated": date_only(node["createdAt"]),
        "sourceUpdated": date_only(node["updatedAt"]),
        "sourcePushed": date_only(node["pushedAt"]),
        "latestReleaseTag": release.get("tagName"),
        "latestReleaseDate": date_only(release.get("publishedAt")),
        "releaseHasApk": has_apk((release.get("releaseAssets") or {}).get("nodes") or []),
    }


def gitlab_details(repos: list[SourceRepo], timeout: float) -> dict[str, dict[str, Any]]:
    """Records for up to GITLAB_BATCH projects by source URL. One GitLab doesn't return is left out."""
    query = {"query": GITLAB_QUERY, "variables": {"paths": [repo.api_name for repo in repos]}}
    _, reply = request_json(API_ROOTS["gitlab.com"], None, timeout, query)
    try:
        if reply.get("errors"):
            raise ValueError("it lists errors")
        nodes = {node["fullPath"].casefold(): node for node in reply["data"]["projects"]["nodes"]}
        records = {repo.source_url: nodes.get(repo.api_name.casefold()) for repo in repos}
        return {url: gitlab_record(node) for url, node in records.items() if node}
    except UNREADABLE as error:
        raise ValueError(f"GitLab sent an unreadable reply: {str(reply)[:200]}") from error


def gitlab_record(node: dict[str, Any]) -> dict[str, Any]:
    release = next(iter((node.get("releases") or {}).get("nodes") or []), {})
    tree = (node.get("repository") or {}).get("tree") or {}
    return {
        "url": node.get("webUrl"),
        "repositoryId": int(node["id"].rsplit("/", 1)[1]),
        "archived": node.get("archived"),
        "stars": node.get("starCount"),
        "forks": node.get("forksCount"),
        "openIssues": node.get("openIssuesCount"),
        "sourceCreated": date_only(node.get("createdAt")),
        "sourceUpdated": date_only(node.get("lastActivityAt")),
        "sourcePushed": date_only((tree.get("lastCommit") or {}).get("committedDate")),
        "latestReleaseTag": release.get("tagName"),
        "latestReleaseDate": date_only(release.get("releasedAt")),
        "releaseHasApk": has_apk(((release.get("assets") or {}).get("links") or {}).get("nodes") or []),
    }


def repo_details(repo: SourceRepo, token: str | None, timeout: float) -> dict[str, Any]:
    """The repository's own record, with each host's field names mapped to ours."""
    if repo.host == "gitlab.com":
        found = gitlab_details([repo], timeout)
        if repo.source_url not in found:
            raise RepoMissing("not found on GitLab")
        return found[repo.source_url]

    try:
        _, data = request_json(repo.api_url, token, timeout)
    except HTTPError as error:
        if error.code in GONE_CODES:
            raise RepoMissing(f"HTTP {error.code}") from error
        raise
    details = {
        "url": data.get("html_url"),
        "repositoryId": data.get("id"),
        "archived": data.get("archived"),
        "stars": data.get("stargazers_count" if repo.host == "github.com" else "stars_count"),
        "forks": data.get("forks_count"),
        "openIssues": data.get("open_issues_count"),
        "sourceCreated": date_only(data.get("created_at")),
        "sourceUpdated": date_only(data.get("updated_at")),
        "sourcePushed": date_only(data.get("pushed_at")),
    }
    if repo.host == "codeberg.org" and data.get("default_branch"):
        # Codeberg has no push date, so use the newest commit on the main branch.
        _, branch = request_json(f"{repo.api_url}/branches/{quote(data['default_branch'])}", None, timeout)
        details["sourcePushed"] = date_only(branch["commit"]["timestamp"])
    return details


def latest_release(repo: SourceRepo, token: str | None, timeout: float) -> dict[str, Any]:
    try:
        _, data = request_json(f"{repo.api_url}/releases/latest", token, timeout)
    except HTTPError as error:
        if error.code == 404:
            return {}
        raise
    return {
        "latestReleaseTag": data["tag_name"],
        "latestReleaseDate": date_only(data.get("published_at")),
        "releaseHasApk": has_apk(data.get("assets") or []),
    }


def fetch_repo_metadata(
    repo: SourceRepo,
    token: str | None,
    timeout: float,
    previous: dict[str, Any] | None = None,
    details: dict[str, Any] | HTTPError | None = None,
) -> tuple[dict[str, Any], str | None]:
    """Return the record to save and a problem to report, if any."""
    known_id = (previous or {}).get("repositoryId")
    empty: dict[str, Any] = {
        "sourceUrl": repo.source_url,
        "sourceHost": repo.host,
        "repository": repo.api_name,
        "repositoryId": known_id,
        "archived": None,
        "stars": None,
        "forks": None,
        "openIssues": None,
        "sourceCreated": None,
        "sourceUpdated": None,
        "sourcePushed": None,
        "latestReleaseTag": None,
        "latestReleaseDate": None,
        "releaseHasApk": None,
        "available": False,
    }
    try:
        if isinstance(details, HTTPError):
            raise details
        if details is None:
            details = repo_details(repo, token, timeout)
        absent = [field for field, kind in REQUIRED.items() if type(details[field]) is not kind]
        if absent:
            raise ValueError(f"the reply had no {', '.join(absent)}")
        if known_id is not None and details["repositoryId"] != known_id:
            # The old ID stays on record, so this is reported every time until someone checks the link.
            return empty, f"replaced: repository ID was {known_id}, is now {details['repositoryId']}"
        release = {} if "latestReleaseTag" in details else latest_release(repo, token, timeout)
    except RepoMissing as error:
        return empty, f"missing: {error}"
    except (*NETWORK_ERRORS, *UNREADABLE) as error:
        # A rate limit or an outage says nothing about the repository, so the last good record stays.
        return previous or empty, f"unchecked: {type(error).__name__}: {error}"
    found = {**details, **release, "available": True}
    record = {key: found.get(key, value) for key, value in empty.items()}
    return record, "archived" if record["archived"] else None


def load_repos(limit: int | None) -> list[SourceRepo]:
    entries, errors = parse_entries(README.read_text(encoding="utf-8").splitlines(keepends=True))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        raise SystemExit("catalog has structural errors; run python catalog_check.py first")

    repos: dict[tuple[str, str], SourceRepo] = {}
    for entry in entries:
        repo = source_repo(entry.source_url)
        if repo:
            repos.setdefault((repo.host, repo.api_name.casefold()), repo)
        if limit and len(repos) >= limit:
            break
    return list(repos.values())


def batch_details(
    repos: list[SourceRepo], token: str | None, timeout: float
) -> dict[str, dict[str, Any] | HTTPError]:
    """Ask GitHub and GitLab for many repositories at a time. Whatever is missing here gets its own request later,
    except after a rate limit. Then the error stands in for the record, because more requests make a limit last longer.
    """
    jobs = []
    by_host = {host: [repo for repo in repos if repo.host == host] for host in ("github.com", "gitlab.com")}
    if token:
        github = by_host["github.com"]
        jobs += [(github_details, (github[at : at + GITHUB_BATCH], token, timeout)) for at in range(0, len(github), GITHUB_BATCH)]
    gitlab = by_host["gitlab.com"]
    jobs += [(gitlab_details, (gitlab[at : at + GITLAB_BATCH], timeout)) for at in range(0, len(gitlab), GITLAB_BATCH)]

    found: dict[str, dict[str, Any] | HTTPError] = {}
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {executor.submit(job, *args): args[0] for job, args in jobs}
        for future in as_completed(futures):
            try:
                found.update(future.result())
            except (*NETWORK_ERRORS, *UNREADABLE) as error:
                limited = rate_limited(error)
                print(f"batch request failed{'' if limited else ', asking one by one'}: {error}", file=sys.stderr)
                if limited:
                    found.update({repo.source_url: error for repo in futures[future]})
    return found


def load_previous(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("sources", {})


def build_metadata(
    limit: int | None,
    workers: int,
    timeout: float,
    previous: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, str]]:
    token = github_token()
    repos = load_repos(limit)
    details = batch_details(repos, token, timeout)
    results: dict[str, dict[str, Any]] = {}
    problems: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        futures = {
            executor.submit(
                fetch_repo_metadata, repo, token, timeout, previous.get(repo.source_url), details.get(repo.source_url)
            ): repo.source_url
            for repo in repos
        }
        for future in as_completed(futures):
            url = futures[future]
            results[url], problem = future.result()
            if problem:
                problems[url] = problem
    metadata = {
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "source": "GitHub, Codeberg and GitLab APIs",
        "advisory": "Stars and release dates are discovery aids, not quality or safety guarantees.",
        "coverage": {
            "repositories": len(results),
            "available": sum(1 for item in results.values() if item.get("available") is True),
        },
        "sources": dict(sorted(results.items())),
    }
    return metadata, dict(sorted(problems.items()))


def main() -> int:
    parser = ArgumentParser(description="Generate stars, release dates and repository IDs for GitHub, Codeberg and GitLab.")
    parser.add_argument("--output", default=str(OUTPUT), help="JSON output path")
    parser.add_argument("--limit", type=int, default=None, help="only fetch the first N unique repositories")
    parser.add_argument("--workers", type=int, default=12, help="parallel request workers")
    parser.add_argument("--timeout", type=float, default=20.0, help="per-request timeout in seconds")
    args = parser.parse_args()

    metadata, problems = build_metadata(args.limit, args.workers, args.timeout, load_previous(OUTPUT))
    output = Path(args.output)
    output.write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    coverage = metadata["coverage"]
    print(f"wrote {output}: {coverage['available']} available of {coverage['repositories']} repositories")

    for url, problem in problems.items():
        print(f"{url}: {problem}", file=sys.stderr)
    replaced = [url for url, problem in problems.items() if problem.startswith("replaced")]
    if replaced:
        print("A different repository now answers at these addresses. Check each link before you trust it.", file=sys.stderr)
        print(f"If the new repository is right, delete its record from {OUTPUT} and run this again.", file=sys.stderr)
    return 1 if replaced else 0


if __name__ == "__main__":
    raise SystemExit(main())
