#!/usr/bin/env python3
"""Generate optional store trust metadata for the Android FOSS catalog."""

from __future__ import annotations

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from catalog_check import AppEntry, README, StoreLink, parse_entries


FDROID_INDEX = "https://f-droid.org/repo/index-v1.json"
IZZY_INDEX = "https://apt.izzysoft.de/fdroid/repo/index-v1.json"
OUTPUT = Path("catalog-trust.json")
USER_AGENT = "android-foss-trust-metadata/0.1"

# Permissions that open personal data, cost money or reach into other apps. Android asks for most of them at run time,
# and the rest need a special setting, root or a computer. Everything else an app asks for is named without a warning.
SENSITIVE_PERMISSIONS = {
    "android.permission.ACCESS_BACKGROUND_LOCATION",
    "android.permission.ACCESS_COARSE_LOCATION",
    "android.permission.ACCESS_FINE_LOCATION",
    "android.permission.ACCESS_MEDIA_LOCATION",
    "android.permission.ACCESS_SUPERUSER",
    "android.permission.ACTIVITY_RECOGNITION",
    "android.permission.ANSWER_PHONE_CALLS",
    "android.permission.BODY_SENSORS",
    "android.permission.BODY_SENSORS_BACKGROUND",
    "android.permission.CALL_PHONE",
    "android.permission.CAMERA",
    "android.permission.DELETE_PACKAGES",
    "android.permission.GET_ACCOUNTS",
    "android.permission.INSTALL_PACKAGES",
    "android.permission.MANAGE_EXTERNAL_STORAGE",
    "android.permission.PACKAGE_USAGE_STATS",
    "android.permission.PROCESS_OUTGOING_CALLS",
    "android.permission.QUERY_ALL_PACKAGES",
    "android.permission.READ_CALENDAR",
    "android.permission.READ_CALL_LOG",
    "android.permission.READ_CELL_BROADCASTS",
    "android.permission.READ_CONTACTS",
    "android.permission.READ_LOGS",
    "android.permission.READ_MEDIA_AUDIO",
    "android.permission.READ_MEDIA_IMAGES",
    "android.permission.READ_MEDIA_VIDEO",
    "android.permission.READ_PHONE_NUMBERS",
    "android.permission.READ_PHONE_STATE",
    "android.permission.READ_SMS",
    "android.permission.RECEIVE_MMS",
    "android.permission.RECEIVE_SMS",
    "android.permission.RECEIVE_WAP_PUSH",
    "android.permission.RECORD_AUDIO",
    "android.permission.REQUEST_INSTALL_PACKAGES",
    "android.permission.SEND_SMS",
    "android.permission.SYSTEM_ALERT_WINDOW",
    "android.permission.WRITE_CALENDAR",
    "android.permission.WRITE_CALL_LOG",
    "android.permission.WRITE_CONTACTS",
    "android.permission.WRITE_SECURE_SETTINGS",
    "android.permission.WRITE_SETTINGS",
    "com.android.permission.GET_INSTALLED_APPS",
}
HEALTH_DATA = "android.permission.health."
# Android's own and Google Play's. An app can start its own names with "com.android." too.
ANDROID_PERMISSIONS = re.compile(r"(android|com\.android(\.\w+)*)\.permission\.|com\.android\.vending\.")

# A permission whose maxSdkVersion is lower than this is never granted on Android 13 or newer.
OLDEST_COUNTED_SDK = 33
SUMMARY_LOCALES = {"en": ("en-US", "en-GB", "en"), "es": ("es-ES", "es", "es-419", "es-MX", "es-US")}


@dataclass(frozen=True)
class RepoIndex:
    name: str
    source: str
    timestamp: int | None
    apps: dict[str, dict[str, Any]]
    versions: dict[str, list[dict[str, Any]]]


def fetch_json(source: str, timeout: float) -> Any:
    parsed = urlparse(source)
    if parsed.scheme in {"http", "https"}:
        request = Request(source, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
        with urlopen(request, timeout=timeout) as response:
            return json.load(response)
    return json.loads(Path(source).read_text(encoding="utf-8"))


def index_versions(packages: Any) -> dict[str, list[dict[str, Any]]]:
    """Map each package to its versions: a list in index-v1, a "versions" object in index-v2."""
    by_package: dict[str, list[dict[str, Any]]] = {}
    if not isinstance(packages, dict):
        return by_package
    for package_name, package_data in packages.items():
        versions: Any = package_data
        if isinstance(package_data, dict):
            versions = list((package_data.get("versions") or {}).values())
        if isinstance(versions, list):
            by_package[package_name] = [version for version in versions if isinstance(version, dict)]
    return by_package


def normalize_index(name: str, source: str, data: Any) -> RepoIndex:
    if not isinstance(data, dict):
        raise ValueError(f"{name} index did not return a JSON object")

    apps: dict[str, dict[str, Any]] = {}
    if isinstance(data.get("apps"), list):
        for app in data["apps"]:
            if isinstance(app, dict) and isinstance(app.get("packageName"), str):
                apps[app["packageName"]] = app
    elif isinstance(data.get("packages"), dict):
        for package_name, package_data in data["packages"].items():
            if isinstance(package_data, dict) and isinstance(package_data.get("metadata"), dict):
                metadata = dict(package_data["metadata"])
                metadata["packageName"] = package_name
                apps[package_name] = metadata

    repo = data.get("repo", {})
    timestamp = repo.get("timestamp") if isinstance(repo, dict) else None
    return RepoIndex(name, source, timestamp if isinstance(timestamp, int) else None, apps, index_versions(data.get("packages")))


def whole_number(value: Any) -> int:
    return int(value) if str(value).isdecimal() else 0


def version_code(version: dict[str, Any]) -> int:
    return whole_number(version.get("versionCode") or (version.get("manifest") or {}).get("versionCode"))


def offered_version(app: dict[str, Any], versions: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The version the store installs. Newer test builds can sit next to it: index-v1 names the suggested version code,
    index-v2 puts the test builds in a release channel."""
    suggested = whole_number(app.get("suggestedVersionCode"))
    offered = [
        version for version in versions
        if not version.get("releaseChannels") and (not suggested or version_code(version) <= suggested)
    ]
    return max(offered or versions, key=version_code, default=None)


def anti_features(app: dict[str, Any], version: dict[str, Any] | None) -> list[str]:
    values: set[str] = set()
    for source in (app.get("antiFeatures"), version.get("antiFeatures") if version else None):
        if isinstance(source, list):
            values.update(str(item) for item in source)
        elif isinstance(source, dict):
            values.update(str(item) for item in source)
    return sorted(values, key=str.casefold)


def manifest_permissions(version: dict[str, Any] | None) -> list[str]:
    if not version:
        return []
    # index-v1 lists [name, maxSdkVersion] pairs on the version, index-v2 lists objects in its manifest.
    manifest = version.get("manifest") or {}
    declared: list[tuple[str, Any]] = []
    for key in ("uses-permission", "uses-permission-sdk-23"):
        declared.extend((permission[0], permission[1]) for permission in version.get(key) or [])
    for key in ("usesPermission", "usesPermissionSdk23"):
        declared.extend((permission["name"], permission.get("maxSdkVersion")) for permission in manifest.get(key) or [])
    active = {name for name, max_sdk in declared if max_sdk is None or int(max_sdk) >= OLDEST_COUNTED_SDK}
    return sorted(active, key=str.casefold)


def min_sdk(version: dict[str, Any] | None) -> int | None:
    if not version:
        return None
    uses_sdk = (version.get("manifest") or {}).get("usesSdk") or {}
    value = version.get("minSdkVersion") or uses_sdk.get("minSdkVersion")
    return int(value) if value else None


def summaries(app: dict[str, Any]) -> dict[str, str]:
    """English and Spanish store summaries: per locale in index-v1, one localized object in index-v2."""
    texts: dict[str, Any] = {
        locale: details.get("summary")
        for locale, details in (app.get("localized") or {}).items()
        if isinstance(details, dict)
    }
    if isinstance(app.get("summary"), dict):
        texts.update(app["summary"])
    elif app.get("summary"):
        texts.setdefault("en", app["summary"])

    found: dict[str, str] = {}
    for language, locales in SUMMARY_LOCALES.items():
        for locale in locales:
            text = " ".join(str(texts.get(locale) or "").split())
            if text:
                found[language] = text
                break
    return found


def millis_to_date(value: Any) -> str | None:
    if not isinstance(value, int):
        return None
    return datetime.fromtimestamp(value / 1000, tz=timezone.utc).date().isoformat()


def verify_reproducible(package_id: str, timeout: float) -> bool | None:
    url = f"https://verification.f-droid.org/{package_id}.json"
    try:
        data = fetch_json(url, timeout)
    except HTTPError as error:
        if error.code == 404:
            return None
        raise
    except (TimeoutError, URLError):
        return None
    if isinstance(data, dict) and isinstance(data.get("lastRunVerified"), bool):
        return data["lastRunVerified"]
    return None


def package_metadata(
    store: str,
    package_id: str,
    repo: RepoIndex,
    reproducible: bool | None = None,
) -> dict[str, Any] | None:
    app = repo.apps.get(package_id)
    if app is None:
        return None
    version = offered_version(app, repo.versions.get(package_id, []))
    permissions = manifest_permissions(version)
    sensitive = [name for name in permissions if name in SENSITIVE_PERMISSIONS or name.startswith(HEALTH_DATA)]
    source_available = bool(version and (version.get("srcname") or version.get("src")))

    return {
        "store": store,
        "packageId": package_id,
        "repository": repo.name,
        "license": app.get("license"),
        "sourceCode": app.get("sourceCode"),
        "lastUpdated": millis_to_date(app.get("lastUpdated")),
        "antiFeatures": anti_features(app, version),
        "permissionCount": len(permissions),
        "sensitivePermissions": sensitive,
        # Permissions that apps define for each other are only counted.
        "otherPermissions": [name for name in permissions if ANDROID_PERMISSIONS.match(name) and name not in sensitive],
        "minSdk": min_sdk(version),
        "summary": summaries(app),
        "sourceArchive": source_available,
        "reproducible": reproducible,
    }


def build_catalog(
    entries: list[AppEntry],
    fdroid: RepoIndex,
    izzy: RepoIndex,
    verify: bool,
    timeout: float,
    limit: int | None = None,
) -> dict[str, Any]:
    selected = entries[:limit] if limit else entries
    verified: dict[str, bool | None] = {}
    if verify:
        fdroid_packages = sorted({link.package_id for entry in selected for link in entry.store_links if link.store == "F-Droid"})
        with ThreadPoolExecutor(max_workers=8) as executor:
            results = executor.map(lambda package: verify_reproducible(package, timeout), fdroid_packages)
            verified = dict(zip(fdroid_packages, results))

    output_entries: dict[str, Any] = {}
    coverage = {"entries": 0, "packages": 0}

    for entry in selected:
        packages: list[dict[str, Any]] = []
        for link in entry.store_links:
            repo = fdroid if link.store == "F-Droid" else izzy
            reproducible = verified.get(link.package_id) if link.store == "F-Droid" else None
            metadata = package_metadata(link.store, link.package_id, repo, reproducible)
            if metadata is not None:
                packages.append(metadata)
        if packages:
            # Two different apps can share a name, so the later one is stored under its source URL.
            key = entry.source_url if entry.name in output_entries else entry.name
            output_entries[key] = {
                "line": entry.line_number,
                "sourceUrl": entry.source_url,
                "packages": packages,
            }
            coverage["entries"] += 1
            coverage["packages"] += len(packages)

    return {
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "sources": {
            "fdroid": {"url": fdroid.source, "timestamp": fdroid.timestamp},
            "izzy": {"url": izzy.source, "timestamp": izzy.timestamp},
        },
        "coverage": coverage,
        "entries": output_entries,
    }


def missing_packages(entries: list[AppEntry], fdroid: RepoIndex, izzy: RepoIndex) -> list[StoreLink]:
    """Store links whose package isn't in that store's index any more, so the link is dead."""
    return [
        link
        for entry in entries
        for link in entry.store_links
        if link.package_id not in (fdroid if link.store == "F-Droid" else izzy).apps
    ]


def load_entries() -> list[AppEntry]:
    entries, errors = parse_entries(README.read_text(encoding="utf-8").splitlines(keepends=True))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        raise SystemExit("catalog has structural errors; run python catalog_check.py first")
    return entries


def main() -> int:
    parser = ArgumentParser(description="Generate catalog-trust.json from F-Droid and IzzyOnDroid indexes.")
    parser.add_argument("--fdroid-index", default=FDROID_INDEX, help="F-Droid index URL or local JSON path")
    parser.add_argument("--izzy-index", default=IZZY_INDEX, help="IzzyOnDroid index URL or local JSON path")
    parser.add_argument("--output", default=str(OUTPUT), help="metadata JSON output path")
    parser.add_argument("--limit", type=int, default=None, help="only process the first N README entries")
    parser.add_argument("--timeout", type=float, default=45.0, help="network timeout in seconds")
    parser.add_argument("--verify-reproducible", action="store_true", help="query verification.f-droid.org for F-Droid packages")
    args = parser.parse_args()

    fdroid = normalize_index("F-Droid", args.fdroid_index, fetch_json(args.fdroid_index, args.timeout))
    izzy = normalize_index("IzzyOnDroid", args.izzy_index, fetch_json(args.izzy_index, args.timeout))
    entries = load_entries()
    catalog = build_catalog(entries, fdroid, izzy, args.verify_reproducible, args.timeout, args.limit)

    output = Path(args.output)
    output.write_text(
        json.dumps(catalog, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    coverage = catalog["coverage"]
    print(f"wrote {output}: {coverage['entries']} entries, {coverage['packages']} package metadata records")

    missing = missing_packages(entries, fdroid, izzy)
    for link in missing:
        print(
            f"README.md:{link.line_number}: {link.entry_name}: {link.package_id} is no longer in {link.store}",
            file=sys.stderr,
        )
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
