# Research — Android FOSS

Date: 2026-12-22 — replaces all prior research.

The findings below describe the site before the work they led to. All of that work was finished the same day and is listed under Unreleased in `CHANGELOG.md`.

Confidence labels: **Verified** (measured here or read on the cited page), **Likely** (follows from verified facts), **Assumption**, **Needs live validation**.

## Executive Summary

Android FOSS is a hand-curated list of 784 open-source Android apps in 86 categories, published as a README and as a searchable site with F-Droid and IzzyOnDroid trust data. Its strengths are curation, source-first links, no tracking and no runtime dependencies. Its weak spots are reliability and explanation. The site shows nothing at all when one optional data file fails, and the cards carry filler text and bare counts even though the store data behind them holds real descriptions, licenses and permission names. F-Droid 2.0 raised the bar in September 2026 with description search and combinable filters, so plain name search is no longer enough. The best direction is to fix the failure cases first, make the trust signals accurate and readable, then use the store data that's already being downloaded.

Top opportunities, in order:

1. Keep the app list working when trust or popularity data doesn't load (Verified: one 503 leaves zero cards).
2. Load the catalog when the browser blocks site storage (Verified: endless "Loading").
3. Test the page's behavior, since no current test runs `assets/app.js` (Verified).
4. Report store links whose package has left the store, and repair the 17 found (Verified: all 17 return 404).
5. Name permissions and anti-features, and stop flagging routine or expired permissions (Verified: 177 of 550 flags are routine only).
6. Settle the 19 listed apps that break the repo's own anti-feature rule (Verified).
7. Notice when a GitHub repository has been replaced by a different one at the same address (Likely risk, documented by GitHub).
8. Put real store summaries on the cards and in search (Verified: 692 apps have one in English).
9. Make filters shareable and removable one at a time (Verified gap, supported by Baymard's research).
10. Automate the six-month age rule that upstream agreed on in October 2026 (Verified request).

## Product Map

**Core workflows**

- Search or filter the catalog, compare signals on a card, then open the source or a store page.
- Browse the README by category on GitHub.
- Add or correct a README entry, then run the local checks.
- Regenerate `catalog.json`, `catalog-trust.json` and `catalog-popularity.json`, then push. GitHub Pages serves the result.

**Personas:** people replacing proprietary apps, privacy-minded users who want evidence before installing, contributors, and the maintainer keeping links and data current.

**Platforms and distribution:** static site on GitHub Pages, installable as a web app with offline support, plus a release ZIP with a SHA-256 file. The README is the second front end. No accounts, no server, no analytics.

**Integrations and data flow:** `README.md` → `catalog_export.py` → `catalog.json`. The F-Droid and IzzyOnDroid index-v1 files and `verification.f-droid.org` → `trust_metadata.py` → `catalog-trust.json`. The GitHub REST API → `popularity_metadata.py` → `catalog-popularity.json`. `assets/app.js` joins the three in the browser.

## Competitive Landscape

Star counts are from the GitHub API on 2026-12-22.

| Project | Does well | Learn | Avoid |
| --- | --- | --- | --- |
| F-Droid 2.0 | Searches descriptions and translated text, combines filters for category, device and anti-features. The 2.1 alpha adds permissions to app details and update dates to search results. | Description search, and filtering by a named anti-feature | Rebuilding a store client |
| IzzyOnDroid repo browser | 1,406 apps with license, dates, tracker and changelog links, plus a visible "last updated" stamp | Show the license and the age of the data | Dense rows that show every fact at once |
| awesome-fdroid (209 stars) | Generated table with summary, license, archived state, minimum Android version and per-host request budgets | Record the archived state and respect rate limits | A sortable table as the only view |
| Obtainium's app catalog (658 stars) | 514 apps, category counts, one-tap add through `obtainium://app/` links | An install route for apps with no store listing | Its redirect page, which carries analytics and ads |
| OpenAPK (1,239 stars) | One-line summaries, trending and "new" sections, daily updates | A summary on every tile and a "new" view | Rehosting APKs, and keeping discontinued apps listed |
| Awesome Android Apps by fiedri (132 stars, continues a 1,248-star list) | "Recently added" page, "Alternatives to Google" page, one JSON record per app | Both pages, and structured records if editing outgrows the README | Splitting into many pages before search needs it |
| LibreFind (840 stars) | Scans installed apps on the phone and pairs proprietary ones with free replacements. Its launch thread drew 328 points. | "Alternative to" is how people ask | Points and badges, and a lookup that lives only in an Android app |
| AAA (3,228 stars) | Hands-on testing, with separate pages for its rules and reasons | State why an app is listed | A README has no filters |
| awesome-selfhosted (348,875 stars) | YAML data builds both a site and a list. The HTML version is the recommended one. Anti-features are marked on the entry. | A readable HTML list built from the data | A data migration before contributors need it |
| Fossdroid | New, trending and popular tabs with summaries | Time-based browsing | Its core repository is archived |
| AlternativeTo and AppBrain | AlternativeTo browses by replacement with license and platform filters. AppBrain lists the SDKs inside an app. | Replacement search, and naming what's inside an app | Putting useful data behind a paid plan, as AppBrain does |

## Reported Issues

This fork has issues and discussions turned off, so the evidence comes from upstream `offa/android-foss` (12 open issues, 41 open pull requests, nearly all app additions).

- **#533**, website too outdated (2025-06-07). The upstream maintainer wants the list synced from the repository. This fork's site already does that.
- **#787**, repository age limit (closed). Six months was agreed on 2026-10-08, and the maintainer wrote that the check would ideally be automated. The rule is in `CONTRIBUTING.md`, but nothing checks it.
- **#307**, Magisk module list. The outcome was to link existing lists rather than keep another one.

Pull requests are almost entirely additions and removals, so the maintainer's cost is reviewing and re-checking entries. None of the 12 open issues describes a security or data-loss problem.

## Security, Privacy, and Reliability

- **Optional data is mandatory in practice (Verified).** `loadCatalog` in `assets/app.js:447` awaits all three files with `Promise.all`. A 503 on either optional file shows the error message and no cards. `Promise.allSettled` fits this case.
- **Blocked storage stops startup (Verified).** `assets/app.js:482` reads `localStorage` before the catalog loads, and `applyTheme` writes to it at line 418. Neither is guarded. Browsers throw `SecurityError` when a user blocks site data, and the page then stays on "Loading".
- **Replaced repositories go unnoticed (Likely).** GitHub drops a rename redirect when someone reuses the old name, and it protects only names above a usage threshold. Neither metadata script stores the numeric repository ID that would reveal the swap. Boost Security found three awesome-go entries pointing at deleted accounts, two of them open to registration.
- **Departed store packages are skipped silently (Verified).** `trust_metadata.py` drops a package that isn't in the index, so the card loses its warnings and keeps a dead button. Seventeen links are in this state.
- **Permission warnings are noisy (Verified).** `manifest_permissions` in `trust_metadata.py` discards the `maxSdkVersion` value. Android doesn't grant a permission above that version, yet the site still counts it. Of the 550 flagged apps, 177 are flagged only for notifications or legacy storage.
- **The blocked anti-feature rule isn't applied (Verified).** `contributor_check.py` rejects Tracking, NonFreeComp and KnownVuln on changed lines. Nineteen existing entries carry one of the first two.
- **No content security policy (Verified).** The page builds its cards with `textContent` and vets external URLs, so exposure is low today. It becomes more useful once store-written summaries are shown.
- **Health checks run anonymously (Verified).** `source_health.py` sends no token, so GitHub allows 60 requests an hour for 648 repositories. `popularity_metadata.py` already uses a token.
- **Offline cache grows with searches (Verified).** `sw.js` stores every same-origin GET, including each `?q=` address.

## Architecture Assessment

- **Data model.** The README as the source works for contributors and for merging upstream. JSON or YAML records would make summaries, "alternative to" data and dates easier to hold, but every upstream merge would then need a converter. Keep the README for now and put extra fields in a side file keyed by source URL.
- **Index format.** fdroidserver still signs and generates index-v1, and its changelog lists no removal. `trust_metadata.py` already parses both formats, so index-v2 can wait until v1 is deprecated (Likely a small change, not tried here).
- **Page code.** `assets/app.js` is one file of about 490 lines with no dependencies, and filtering takes about 2 ms. It doesn't need a framework. English strings are spread through `createCard`, `cardDescription` and `showError`, which is why the Spanish page is half translated.
- **Tests.** There are seven unittest modules. Six cover the Python tools, and `test_frontend.py` reads files and never runs the page, so both startup failures passed every check.
- **Weight.** The three JSON files total about 115 KB compressed. The logo is a 326 KB PNG drawn at 42 pixels and preloaded, so it's the largest thing on the page.
- **Accessibility.** The dark theme has no axe-core violations. The light theme's store buttons measure 4.09:1 against a 4.5:1 minimum, and every card repeats the same link names.
- **Coverage of other areas.** Mobile layout and offline use were checked and hold up. Multi-user features, telemetry and a plugin system don't fit a static, tracking-free list. Upgrades reach users through the network-first service worker without a version bump.

## Rejected Ideas

- **Host APK files.** OpenAPK does. It adds signing and malware duties, and F-Droid and IzzyOnDroid already do it properly. Source: openapk.net.
- **Popularity from site analytics.** Conflicts with the no-tracking promise. GitHub stars and release dates already help. Source: apps.obtainium.imranr.dev.
- **Accounts, ratings and reviews.** Needs a server and moderation. Hacker News readers asked for quality signals, which dates and repository activity can supply. Source: Hacker News 42798108.
- **A Magisk module section.** Upstream discussed it and chose to link existing lists. Source: offa/android-foss #307.
- **Loading app icons from the stores.** Every page view would tell a third party what's being browsed, and copying about 675 icons adds weight for little information. Source: Fossdroid's tiles.
- **A yes-or-no safety badge.** IzzyOnDroid says a failed reproducible build doesn't necessarily mean danger, and F-Droid advises linking a badge to its evidence. Source: IzzyOnDroid and F-Droid reproducible-build pages.
- **Rebuilding the site with a framework.** Nothing measured here is slow because of the current code. Source: local timing.

## Sources

**Open-source catalogs and clients**

- https://f-droid.org/2026/09/24/f-droid-2.0-a-new-chapter-for-android-freedom.html
- https://f-droid.org/2026/12/21/twif.html
- https://apt.izzysoft.de/fdroid/
- https://github.com/moneytoo/awesome-fdroid
- https://fossdroid.com/
- https://apps.obtainium.imranr.dev/
- https://github.com/ImranR98/apps.obtainium.imranr.dev
- https://wiki.obtainium.imranr.dev/
- https://www.openapk.net/
- https://github.com/mobilenetworkltd/openapk
- https://fiedri.github.io/awesome-android-apps/
- https://github.com/librefind/librefind

**Curated lists**

- https://github.com/offa/android-foss
- https://github.com/Psyhackological/AAA
- https://github.com/theel0ja/foss-android
- https://awesome-selfhosted.net/
- https://github.com/awesome-selfhosted/awesome-selfhosted-data

**Adjacent and commercial**

- https://docs.flathub.org/docs/for-app-authors/verification
- https://reports.exodus-privacy.eu.org/en/
- https://alternativeto.net/software/f-droid/
- https://www.appbrain.com/

**Community and press**

- https://github.com/offa/android-foss/issues/307
- https://github.com/offa/android-foss/issues/533
- https://github.com/offa/android-foss/issues/787
- https://old.reddit.com/r/fossdroid/comments/1qg96ji/librefind_foss_alternatives_to_proprietary_apps/
- https://old.reddit.com/r/fossdroid/top/?sort=top&t=year
- https://news.ycombinator.com/item?id=42798108
- https://news.ycombinator.com/item?id=44326546
- https://forum.f-droid.org/t/filter-out-apps-in-client-by-time-since-update/29919
- https://www.androidpolice.com/f-droid-20-fixed-all-my-issues-with-finding-installing-and-updating-open-source-apps/
- https://www.androidpolice.com/i-found-a-better-way-to-discover-android-apps/
- https://www.makeuseof.com/open-source-android-apps-you-didnt-know-existed/

**Design research**

- https://baymard.com/blog/ecommerce-filter-ui
- https://baymard.com/research-articles/how-to-design-applied-filters

**Standards and platform documentation**

- https://f-droid.org/en/docs/Anti-Features/
- https://f-droid.org/en/docs/All_our_APIs/
- https://f-droid.org/en/docs/Inclusion_Policy/
- https://izzyondroid.org/about/resources/apis/
- https://izzyondroid.org/about/security/ReproducibleBuilds/
- https://f-droid.org/en/2025/05/21/making-reproducible-builds-visible.html
- https://developer.android.com/guide/topics/manifest/uses-permission-element
- https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html
- https://www.w3.org/WAI/WCAG22/Understanding/link-purpose-in-context.html
- https://www.w3.org/WAI/WCAG22/Understanding/language-of-parts.html
- https://developer.mozilla.org/en-US/docs/Web/API/Window/localStorage
- https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Promise/allSettled
- https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CSP
- https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
- https://docs.github.com/en/repositories/creating-and-managing-repositories/renaming-a-repository

**Changelogs**

- https://gitlab.com/fdroid/fdroidserver/-/raw/master/CHANGELOG.md
- https://github.com/dequelabs/axe-core/releases
- https://devguide.python.org/versions/

**Security and academic**

- https://blog.github.com/security/supply-chain-security/how-to-stay-safe-from-repo-jacking/
- https://labs.boostsecurity.io/articles/dont-go-with-the-flaw/
- https://labs.itresit.es/2026/02/18/supply-chain-necromancy-reborn-namespaces-in-jitpack-coordinates/
- https://arxiv.org/abs/2607.01890

## Open Questions

None that block work. The one policy choice, what to do with the 19 apps that carry a blocked anti-feature, has a recommendation in its roadmap item.
