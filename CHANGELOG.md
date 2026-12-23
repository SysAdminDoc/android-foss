# Changelog

## Unreleased

- Fixed apps that share a name, such as the two called Messages, showing each other's permissions and flags.
- Updated about 70 source links that had moved to a new owner, name or host, so none of them depend on an old redirect. Syncthing-Lite and DroidFS were broken and work again.
- Pointed LibChecker, Tuner, UntrackMe and Fennec at the repositories they're developed in now.
- Fixed the store buttons for Canta and RUTMath, which had moved to new package names, and moved Metronome to its new version on F-Droid.
- Took off 12 store buttons that led to a missing page because the app had left that store. The apps stay listed with their source link.
- Renamed five apps to match the stores: Chocola (was CuteMusic), Vanilla (CuteCalc), Quinio (Quire), Flex (Flexify) and Stratum (AuthenticatorPro).
- Removed six apps whose projects are archived or gone: Aniyomi, Discreet Launcher, NekoBox, PrivacyBlur, ReTerminal and Trekarta.
- Removed OpenTune, whose source was taken down by a copyright notice, and another.im, which was replaced by a new app under a different name.
- Removed CryptoTracker, SpotiFlyer, OpenBoard and Manyverse, which are archived or haven't been worked on in over two years.
- Refreshed store details, stars and release dates for the whole catalog.
- Fixed the trust data so permissions, source archives and reproducible builds show up. The "Sensitive permissions", "Source archive" and "Reproducible verified" filters used to match nothing, and now cover 417, 630 and 516 apps.
- Fixed seven apps that were labeled "No listed anti-features" even though their current release is flagged by F-Droid or IzzyOnDroid.
- App cards now show the reproducible build badge next to the permission count instead of dropping it.
- Added 38 apps from the upstream list, including Delta Chat, openScale, Finamp, Gem Wallet and CallShield, plus a new category for music and radio streaming players.
- Removed 23 apps that were archived, abandoned or taken down upstream.
- New entries now need at least six months of active development before they're listed.
- Apps hosted on Codeberg and GitLab now show stars, forks and their latest release date, which only GitHub apps had before.
- The catalog now records each repository's ID, so a link that starts leading to somebody else's project gets caught.
- Reviewed the 18 apps that F-Droid or IzzyOnDroid flag for tracking or closed-source parts. Ten stay because you can turn the tracking off or the app needs it to work, and `contributor_check.py` lists the reason for each.
- Removed Money Manager Ex, Odysee, SystemUI Tuner and Wikipedia, which collect usage data you can't turn off or only ship with a closed-source library.
- Took the IzzyOnDroid button off ArchiveTune, Aves, NetGuard and Nova Video Player, because that build has closed-source parts or crash tracking. The last three keep their F-Droid button.
- New entries are now checked for a repository that's at least six months old.
- Fixed the whole app list disappearing when the store details or the star counts failed to load. The apps now stay, with a note saying what's missing.
- Fixed the page getting stuck on "Loading" in browsers that block site storage.
- Fixed the page breaking for a few minutes after an update, when the browser ran the new page with an old script.
- Opening the page no longer deletes the offline copies of other sites hosted at the same address.
- Made the store buttons and small gray text easier to read in the light theme.
- Screen readers now hear which app each source and store link belongs to.
- App cards now show the store's own summary, and search looks inside it, so "shopping" finds shopping lists whatever they're called. Search also ignores accents and word order.
- Cards name each anti-feature and list permissions in plain words, instead of only counting them. Notifications and old storage permissions no longer count as sensitive, and permissions that newer phones never grant are left out.
- Seeing which apps you have, installing other apps, reading system logs, health data and 16 other permissions now count as sensitive too.
- Fixed permissions and Android versions being read from a test build when the store offers an older one, as with Termux and Magisk.
- Cards now show the license with a one-sentence explanation, and the oldest Android version the app runs on.
- Added filters for license, your Android version, and hiding apps with a particular anti-feature.
- Every filter option shows how many apps it leaves, and options that would leave none are turned off.
- Filters and sorting are saved in the page address, so you can share or bookmark a filtered view. Each active filter has its own button to remove it.
- Apps without a store date now show their latest source release or update, and the "Updated" filter counts them.
- The "Reproducible verified" badge links to F-Droid's verification page for that app.
- Apps that aren't in either store but publish an APK have an "Add to Obtainium" link.
- The page says when its store details and star counts were last checked.
- The Spanish page is now fully in Spanish, including categories, permissions and error messages. It uses each app's Spanish summary when the store has one.
- Fixed the two guides in the list, which had a dead source button.
- Cut the logo the page loads from 326 KB to 11 KB.
- Searching no longer fills the browser's offline storage with a copy of the page for every search. The page still opens offline from any search address.
- The page now has a content security policy, so the browser refuses scripts, images and connections from anywhere else.
- "Read the full catalog" opens a proper page with every app by category, its summary and its links. It works without JavaScript too. The link used to open raw Markdown.
- Every app now has the date it joined the list, going back to 2017. Sort by "Recently added" to see what's new.
- Added an Atom feed with the 50 newest apps.
- Search for a proprietary app, like Google Maps or WhatsApp, to see what can replace it. 133 of them are covered, and each card names the apps it's an alternative to.
- Added `upstream_sync.py`, which lists the apps added, removed or changed in the upstream list since the last merge. It marks the ones left out here on purpose and doesn't edit anything.

## Android FOSS v0.0.16 (2026-09-12)

- Put the verified catalog marketing hero at the top of the README so GitHub visitors see the product immediately.
- Added a regression check that keeps the hero connected to the README in future releases.

## Android FOSS v0.0.15 (2026-09-07)

- Preserved the approved modular catalog mark, untouched source master, supporting composition, and alternate identity studies in a documented brand archive.
- Added automated archive and screenshot integrity checks, refreshed the verified product captures, and rebuilt the deterministic release package.

## Android FOSS v0.0.14 (2026-09-06)

- Rebuilt the browser around the 776-entry catalog data, with accurate counts and focused app cards instead of a rendered README wall.
- Added a new app-grid identity, installable web app icons, dark and light themes, responsive layouts, and offline caching.
- Improved search, sorting, trust filters, source actions, empty states, keyboard focus, and mobile behavior.
- Refreshed the README, research notes, installation guide, project screenshots, repository metadata, local validation, and release packaging.

## Android FOSS v0.0.13 (2026-06-28)

- Added optional GitHub popularity and recency metadata for source stars, source update dates, and latest release dates.
- Displayed advisory discovery badges and added a discovery-signal filter in the static browser view.

## Android FOSS v0.0.12 (2026-06-28)

- Added static renderer localization hooks for UI labels, placeholders, filter options, and result summaries.
- Added `?lang=` locale selection with English fallback and Spanish sample strings without duplicating README content.

## Android FOSS v0.0.11 (2026-06-28)

- Improved static browser accessibility with skip navigation, visible focus outlines, responsive media constraints, and a non-overlapping theme control.
- Rechecked desktop and mobile rendered catalog behavior with the local Playwright smoke.

## Android FOSS v0.0.10 (2026-06-28)

- Added a local identity report for duplicate names, duplicate source URLs, duplicate package IDs, and likely fork variants.
- Added offline unit coverage for identity report classifications.

## Android FOSS v0.0.9 (2026-06-28)

- Added a deterministic machine-readable catalog sidecar generated from `README.md`.
- Exported entry names, categories, source URLs, source hosts, store links, package IDs, and README line numbers.

## Android FOSS v0.0.8 (2026-06-28)

- Added a contributor-facing acceptance checker for changed README catalog entries.
- Checked source URL shape, trust metadata evidence, blocked anti-features, and live source-health signals before review.

## Android FOSS v0.0.7 (2026-06-28)

- Documented Android developer-verification timing, affected install paths, and F-Droid/IzzyOnDroid implications.
- Added contributor guidance for signing, release-channel, and developer-verification evidence.

## Android FOSS v0.0.6 (2026-06-28)

- Added local browser search over app names, categories, package IDs, source hosts, and store names.
- Added category, store, source-host, trust-flag, and update-recency filters to the static catalog view.

## Android FOSS v0.0.5 (2026-06-28)

- Added a generated F-Droid and IzzyOnDroid trust metadata sidecar for catalog entries.
- Displayed store, anti-feature, sensitive-permission, update, source-archive, and reproducible-build indicators in the static browser view when metadata is available.
- Added offline unit coverage for trust metadata extraction.

## Android FOSS v0.0.4 (2026-06-28)

- Added a local source-health reporter for archived, moved, stale, missing, active, and rate-limited source URLs.
- Routed the manual shell check through the source-health report with README line-numbered output.
- Added offline unit coverage for source-health classifier states.

## Android FOSS v0.0.3 (2026-06-28)

- Hardened the static browser renderer with local vendored assets and sanitized Markdown output.
- Added in-page catalog load errors and a labeled theme selector that works across desktop and mobile widths.

## Android FOSS v0.0.2 (2026-06-28)

- Added a cross-platform catalog checker for README entry markup, store URL formats, store-link order, and duplicate package IDs.
- Routed the legacy shell validation commands through the new local checker.
- Fixed malformed and stale F-Droid/IzzyOnDroid store links in the catalog.

## Android FOSS v0.0.1 (2026-06-27)

- Removed GitHub Actions and Dependabot configuration so checks and maintenance stay local.
- Added repository ignore rules for local working notes and editor files.
- Made the sorted-list validator read `README.md` as UTF-8 on Windows.
- Enforced LF line endings for shell scripts so local Bash checks run on Windows.

## Roadmap archive (2026-08-10, ROADMAP.md)

<details>
<summary>Original roadmap snapshot</summary>

```markdown
# Roadmap

## Research-Driven Additions

No active roadmap items.
```

</details>
