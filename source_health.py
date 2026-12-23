#!/usr/bin/env python3
"""Report source URL health for the Android FOSS catalog."""

from __future__ import annotations

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
import sys
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from catalog_check import README, parse_entries
from popularity_metadata import (
    GONE_CODES,
    NETWORK_ERRORS,
    OUTPUT as POPULARITY,
    RepoMissing,
    SourceRepo,
    batch_details,
    date_only,
    error_message,
    github_token,
    load_previous,
    rate_limited,
    repo_details,
    send_twice,
    source_repo,
)


USER_AGENT = "android-foss-source-health/0.1"


@dataclass(frozen=True)
class SourceTarget:
    url: str
    names: tuple[str, ...]
    lines: tuple[int, ...]
    repository_id: int | None = None


@dataclass(frozen=True)
class HealthResult:
    url: str
    status: str
    detail: str
    names: tuple[str, ...]
    lines: tuple[int, ...]
    final_url: str | None = None
    created: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "status": self.status,
            "detail": self.detail,
            "names": self.names,
            "lines": self.lines,
            "final_url": self.final_url,
            "created": self.created,
        }


def known_repository_ids() -> dict[str, int | None]:
    """The repository IDs catalog-popularity.json recorded, by source URL."""
    return {url: record.get("repositoryId") for url, record in load_previous(POPULARITY).items()}


def load_targets(limit: int | None, host: str | None) -> list[SourceTarget]:
    entries, errors = parse_entries(README.read_text(encoding="utf-8").splitlines(keepends=True))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        raise SystemExit("catalog has structural errors; run python catalog_check.py first")

    grouped: dict[str, tuple[list[str], list[int]]] = {}
    for entry in entries:
        parsed = urlparse(entry.source_url)
        if parsed.scheme not in {"http", "https"}:
            continue
        names, lines = grouped.setdefault(entry.source_url, ([], []))
        names.append(entry.name)
        lines.append(entry.line_number)

    known_ids = known_repository_ids()
    targets = [
        SourceTarget(url=url, names=tuple(names), lines=tuple(lines), repository_id=known_ids.get(url))
        for url, (names, lines) in sorted(grouped.items(), key=lambda item: item[0].casefold())
    ]
    if host:
        targets = [target for target in targets if urlparse(target.url).netloc.lower() == host.lower()]
    return targets[:limit] if limit else targets


def request_json(url: str, timeout: float, token: str | None = None) -> tuple[int, str, dict[str, str], Any]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    def send() -> tuple[int, str, dict[str, str], Any]:
        with urlopen(Request(url, headers=headers), timeout=timeout) as response:
            return response.status, response.geturl(), dict(response.headers), json.load(response)

    return send_twice(send)


def request_url(url: str, timeout: float, method: str) -> tuple[int, str, dict[str, str]]:
    def send() -> tuple[int, str, dict[str, str]]:
        request = Request(url, method=method, headers={"User-Agent": USER_AGENT})
        with urlopen(request, timeout=timeout) as response:
            return response.status, response.geturl(), dict(response.headers)

    return send_twice(send)


def classify_error(target: SourceTarget, error: Exception, service: str) -> HealthResult:
    """Only an answer from the host makes a source missing. An outage or a rate limit says nothing about it."""
    if not isinstance(error, HTTPError):
        return HealthResult(target.url, "unreachable", f"{service} request failed: {error}", target.names, target.lines)
    if rate_limited(error):
        status = "rate-limited"
    elif error.code in GONE_CODES or (error.code == 403 and "access blocked" in error_message(error).lower()):
        status = "missing"
    else:
        status = "unreachable"
    return HealthResult(target.url, status, f"{service} HTTP {error.code}", target.names, target.lines)


def github_api_url(source_url: str) -> str | None:
    parsed = urlparse(source_url)
    if parsed.netloc.lower() != "github.com":
        return None
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) < 2:
        return None
    owner, repo = parts[0], parts[1].removesuffix(".git")
    return f"https://api.github.com/repos/{owner}/{repo}"


def classify_github(
    target: SourceTarget,
    timeout: float,
    stale_days: int,
    token: str | None = None,
) -> HealthResult | None:
    api_url = github_api_url(target.url)
    if api_url is None:
        return None

    try:
        _, final_url, _, data = request_json(api_url, timeout, token)
    except NETWORK_ERRORS as error:
        return classify_error(target, error, "GitHub API")

    html_url = str(data.get("html_url", "")).rstrip("/")
    moved = None
    if html_url and html_url.casefold() != target.url.rstrip("/").casefold():
        moved = html_url
    elif final_url.rstrip("/").casefold() != api_url.rstrip("/").casefold():
        moved = final_url
    result = judge(target, stale_days, data.get("id"), data.get("archived"), data.get("pushed_at"), moved)
    return replace(result, created=date_only(data.get("created_at")))


def classify_forge(target: SourceTarget, repo: SourceRepo, timeout: float, stale_days: int) -> HealthResult:
    """Codeberg and GitLab, asked through their APIs because GitLab limits plain page requests."""
    try:
        return judge_details(target, stale_days, repo_details(repo, None, timeout))
    except RepoMissing:
        # GitLab doesn't list a renamed project under its old name, but the old page still redirects.
        return classify_http(target, timeout)
    except (*NETWORK_ERRORS, ValueError) as error:
        return classify_error(target, error, repo.host)


def judge_details(target: SourceTarget, stale_days: int, details: dict[str, Any]) -> HealthResult:
    """Judge a record from popularity_metadata's repository lookups."""
    old, new = source_repo(target.url), source_repo(details["url"])
    moved = details["url"] if old and new and new.api_name.casefold() != old.api_name.casefold() else None
    result = judge(target, stale_days, details["repositoryId"], details["archived"], details["sourcePushed"], moved)
    return replace(result, created=details["sourceCreated"])


def judge(
    target: SourceTarget,
    stale_days: int,
    repository_id: int | None,
    archived: bool | None,
    pushed_at: str | None,
    moved: str | None,
) -> HealthResult:
    def result(status: str, detail: str) -> HealthResult:
        return HealthResult(target.url, status, detail, target.names, target.lines, moved or target.url)

    if target.repository_id is not None and repository_id is not None and repository_id != target.repository_id:
        return result("replaced", f"repository ID was {target.repository_id}, is now {repository_id}")
    # Archived comes first: a moved repository that's archived needs replacing, not a new link.
    if archived is True:
        return result("archived", "repository is archived" + (f" and moved to {moved}" if moved else ""))
    if moved:
        return result("moved", f"now at {moved}")
    if not pushed_at:
        return result("active", "repository reachable")

    pushed = datetime.fromisoformat(pushed_at.replace("Z", "+00:00"))
    if pushed.tzinfo is None:
        pushed = pushed.replace(tzinfo=timezone.utc)
    age_days = (datetime.now(timezone.utc) - pushed).days
    return result("stale" if age_days >= stale_days else "active", f"last pushed {age_days} days ago")


def classify_http(target: SourceTarget, timeout: float) -> HealthResult:
    try:
        status, final_url, _ = request_url(target.url, timeout, "HEAD")
    except HTTPError as error:
        if error.code in {405, 501}:
            return classify_http_get(target, timeout)
        if error.code in {301, 302, 303, 307, 308}:
            location = error.headers.get("Location")
            return HealthResult(target.url, "moved", f"HTTP {error.code} to {location}", target.names, target.lines, location)
        return classify_error(target, error, "source")
    except NETWORK_ERRORS as error:
        return classify_error(target, error, "source")

    if status == 429:
        return HealthResult(target.url, "rate-limited", "HTTP 429", target.names, target.lines, final_url)
    if status >= 400:
        return HealthResult(target.url, "missing", f"HTTP {status}", target.names, target.lines, final_url)
    if final_url.rstrip("/") != target.url.rstrip("/"):
        return HealthResult(target.url, "moved", f"redirected to {final_url}", target.names, target.lines, final_url)
    return HealthResult(target.url, "active", f"HTTP {status}", target.names, target.lines, final_url)


def classify_http_get(target: SourceTarget, timeout: float) -> HealthResult:
    try:
        status, final_url, _ = request_url(target.url, timeout, "GET")
    except NETWORK_ERRORS as error:
        return classify_error(target, error, "source")

    if final_url.rstrip("/") != target.url.rstrip("/"):
        return HealthResult(target.url, "moved", f"redirected to {final_url}", target.names, target.lines, final_url)
    return HealthResult(target.url, "active", f"HTTP {status}", target.names, target.lines, final_url)


def classify(
    target: SourceTarget,
    timeout: float,
    stale_days: int,
    token: str | None = None,
    details: dict[str, Any] | HTTPError | None = None,
) -> HealthResult:
    if isinstance(details, HTTPError):
        return classify_error(target, details, "batch request")
    if details is not None:
        return judge_details(target, stale_days, details)
    github = classify_github(target, timeout, stale_days, token)
    if github is not None:
        return github
    repo = source_repo(target.url)
    if repo is not None:
        return classify_forge(target, repo, timeout, stale_days)
    return classify_http(target, timeout)


def classify_all(targets: list[SourceTarget], timeout: float, stale_days: int, workers: int = 8) -> list[HealthResult]:
    token = github_token()
    # Hundreds of single requests trip GitHub's burst limit, even signed in.
    known = batch_details([repo for target in targets if (repo := source_repo(target.url))], token, timeout)
    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        return list(
            executor.map(lambda target: classify(target, timeout, stale_days, token, known.get(target.url)), targets)
        )


def print_text(results: list[HealthResult]) -> None:
    counts: dict[str, int] = {}
    for result in results:
        counts[result.status] = counts.get(result.status, 0) + 1

    summary = ", ".join(f"{status}={count}" for status, count in sorted(counts.items()))
    print(f"source health checked {len(results)} URL(s): {summary}")
    for result in results:
        lines = ",".join(str(line) for line in result.lines)
        names = "; ".join(result.names[:3])
        if len(result.names) > 3:
            names += "; ..."
        print(f"{result.status.upper():12} README.md:{lines} {result.url} | {names} | {result.detail}")


def main() -> int:
    parser = ArgumentParser(description="Classify source URL health without editing README.md.")
    parser.add_argument("--limit", type=int, default=None, help="check only the first N unique source URLs")
    parser.add_argument("--timeout", type=float, default=12.0, help="per-request timeout in seconds")
    parser.add_argument("--workers", type=int, default=8, help="parallel request workers")
    parser.add_argument("--stale-days", type=int, default=730, help="GitHub pushed_at age that counts as stale")
    parser.add_argument("--host", default=None, help="check only source URLs from this host")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of text")
    args = parser.parse_args()

    targets = load_targets(args.limit, args.host)
    results = classify_all(targets, args.timeout, args.stale_days, args.workers)
    results.sort(key=lambda result: (result.status, result.url.casefold()))
    if args.json:
        print(json.dumps([result.as_dict() for result in results], indent=2))
    else:
        print_text(results)

    return 1 if any(result.status == "replaced" for result in results) else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
