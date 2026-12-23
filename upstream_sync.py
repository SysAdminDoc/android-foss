#!/usr/bin/env python3
"""List what changed in the upstream catalog since the last merge. It only reports, so the README stays as it is."""

from __future__ import annotations

from argparse import ArgumentParser
import subprocess
import sys

from catalog_check import README, AppEntry, parse_entries
from catalog_dates import app_identities, index_by_identity, look_up


UPSTREAM_URL = "https://github.com/offa/android-foss.git"
UPSTREAM = "upstream/master"
STORES = ("F-Droid", "IzzyOnDroid")


def git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], capture_output=True, check=True, encoding="utf-8").stdout


def counterparts(entries: list[AppEntry], others: list[AppEntry]) -> list[AppEntry | None]:
    """The matching entry in another version of the list for each entry, even after a rename or a move."""
    def identities(items: list[AppEntry]) -> list:
        return [app_identities(item.name, item.source_url, [link.package_id for link in item.store_links]) for item in items]

    return look_up(identities(entries), index_by_identity(identities(others), others))


def details(entry: AppEntry) -> dict[str, str]:
    """Each store counts on its own, so a dead link dropped here doesn't hide a change to the other one."""
    packages = {store: [link.package_id for link in entry.store_links if link.store == store] for store in STORES}
    return {
        "name": entry.name,
        "source": entry.source_url,
        **{store: ", ".join(found) or "none" for store, found in packages.items()},
    }


def differences(old: AppEntry, new: AppEntry) -> dict[str, str]:
    """The fields upstream changed, with their new values."""
    before, after = details(old), details(new)
    return {field: after[field] for field in before if before[field] != after[field]}


def compare(base_text: str, upstream_text: str, fork_text: str) -> dict[str, list[str]]:
    base, upstream, fork = (parse_entries(text.splitlines())[0] for text in (base_text, upstream_text, fork_text))
    report: dict[str, list[str]] = {"Added upstream": [], "Removed upstream": [], "Changed upstream": [], "Left out here on purpose": []}

    for new, old, here in zip(upstream, counterparts(upstream, base), counterparts(upstream, fork)):
        if not old:
            report["Added upstream"].append(f"{new.name} <{new.source_url}>: {'already here' if here else 'NEW'}")
            continue
        # The last merge brought this app in, so its absence is this list's own decision.
        if not here:
            report["Left out here on purpose"].append(new.name)
        changes = differences(old, new)
        if changes:
            before, ours = details(old), details(here) if here else {}
            waiting = [field for field, value in changes.items() if ours.get(field) != value]
            status = "left out here on purpose" if not here else f"NOT APPLIED ({', '.join(waiting)})" if waiting else "already the same here"
            shown = "; ".join(f"{field} {before[field]} -> {value}" for field, value in changes.items())
            report["Changed upstream"].append(f"{new.name}: {shown}: {status}")

    for old, new, here in zip(base, counterparts(base, upstream), counterparts(base, fork)):
        if not new:
            report["Removed upstream"].append(f"{old.name} <{old.source_url}>: {'STILL HERE' if here else 'already gone here'}")
    return report


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--no-fetch", action="store_true", help="compare with the upstream copy already on this computer")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if "upstream" not in git("remote").split():
        print(f"Add the upstream list first: git remote add upstream {UPSTREAM_URL}", file=sys.stderr)
        return 1
    if not args.no_fetch:
        git("fetch", "--quiet", "upstream")
    base = git("merge-base", "HEAD", UPSTREAM).strip()
    commits = git("log", "--reverse", "--format=%h %cs %s", f"{base}..{UPSTREAM}").splitlines()
    print(f"Last merged: {git('log', '-1', '--format=%h %cs %s', base).strip()}")
    print(f"New upstream commits: {len(commits)}")
    for commit in commits:
        print(f"  {commit}")

    report = compare(git("show", f"{base}:README.md"), git("show", f"{UPSTREAM}:README.md"), README.read_text(encoding="utf-8"))
    for title, lines in report.items():
        print(f"\n{title}: {len(lines)}")
        for line in lines:
            print(f"  {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
