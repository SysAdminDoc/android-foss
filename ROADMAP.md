# Roadmap

Actionable work only. Historical and completed roadmap material is archived in CHANGELOG.md; blocked work is kept in Roadmap_Blocked.md.

## Research-Driven Additions

Evidence for each item is in RESEARCH.md. "Measured" means it was reproduced against the current site or data on 2026-12-22.

### P0

- [ ] P0 — Keep the app list working when trust or popularity data fails to load
  Why: one failed optional file hides all 784 apps.
  Evidence: measured, a 503 on `catalog-trust.json` or `catalog-popularity.json` gives zero cards; MDN `Promise.allSettled`
  Touches: `assets/app.js` (`loadCatalog`, `showError`)
  Acceptance: with either optional file blocked, all apps are listed and searchable and a visible note says which signals are missing; with `catalog.json` blocked, the error message still shows.
  Complexity: S

- [ ] P0 — Load the catalog when the browser blocks site storage
  Why: an uncaught storage error stops startup before the catalog is requested.
  Evidence: measured, a throwing `localStorage` leaves "Loading" on screen for good; MDN `Window.localStorage` (`SecurityError`)
  Touches: `assets/app.js` (`applyTheme`, startup lines)
  Acceptance: with `localStorage` throwing on read and write, the catalog loads and the theme menu still changes the theme for that visit.
  Complexity: S

### P1

- [ ] P1 — Run the real page in the frontend tests
  Why: `test_frontend.py` only reads files, so both P0 failures passed every check.
  Evidence: measured, no test executes `assets/app.js`
  Touches: `test_frontend.py` or a new `test_app_behavior.py`, `CLAUDE.md` check list
  Acceptance: a test loads the page and covers normal load, a failed optional file, blocked storage, a search and one filter; undoing either P0 fix makes it fail.
  Complexity: M

- [ ] P1 — Report store links whose package has left the store, and repair the 17 found
  Why: `trust_metadata.py` skips missing packages without a word, so users get a dead button and no warnings.
  Evidence: measured, 17 links return 404 and are absent from the live indexes: Infinity for Reddit, Openlib, SpotiFlyer, File Manager, OpenBoard, blabber.im, Manyverse, My Brain, PocketDhamma, Atomic: Periodic Table, Canta (now `io.github.samolego.canta`), Orgzly, Granular Volume, UpVPN, RadarWeather, RUTMath, APatch (F-Droid link only)
  Touches: `trust_metadata.py`, `test_trust_metadata.py`, `README.md`, generated JSON
  Acceptance: `python trust_metadata.py` lists every catalog package missing from its store index and exits non-zero; after the repairs it lists none.
  Complexity: M

- [ ] P1 — Name permissions and anti-features on cards, and stop flagging routine or expired ones
  Why: a bare count can't be judged, and 177 of the 550 permission warnings are only for notifications or legacy storage.
  Evidence: measured; Android `uses-permission` documentation (`maxSdkVersion`); F-Droid 2.1 alpha shows permissions in app details
  Touches: `trust_metadata.py` (`manifest_permissions`, `SENSITIVE_PERMISSIONS`), `assets/app.js` (`prepareItem`, `createCard`), `test_trust_metadata.py`
  Acceptance: permissions capped below Android 13 aren't counted; notifications and legacy storage alone don't trigger the warning; each card can show the plain names of its permissions and anti-features by mouse, touch and keyboard.
  Complexity: M

- [ ] P1 — Settle the 19 listed apps that carry a blocked anti-feature
  Why: `contributor_check.py` rejects Tracking and NonFreeComp on new edits while 19 existing entries have them.
  Evidence: measured: Aurora Store, Florid, Fennec, Odysee, Sharik, Money Manager Ex, NetGuard, Aves, OsmAnd~, Xtra, RustDesk, ArchiveTune, Omni-Notes, AirGuard, Wikipedia, SystemUI Tuner, Nova Video Player, ProtonVPN, Tailscale; `CONTRIBUTING.md` criteria 3 and 4
  Recommend: keep each app that passes a manual review in a short exceptions list with a one-line reason, because the label also covers behavior a user can turn off and removing all 19 would drop well-known privacy tools. Remove any app that fails the review. If exceptions aren't wanted, remove all 19.
  Touches: `contributor_check.py`, `test_contributor_check.py`, `README.md`, `CONTRIBUTING.md`
  Acceptance: `python contributor_check.py --all --skip-network` reports zero errors, and each exception has a written reason.
  Complexity: M

- [ ] P1 — Detect archived and replaced GitHub repositories
  Why: a reused repository name can send users to a stranger's code, and nothing would notice.
  Evidence: GitHub's repo-jacking guide; Boost Security's awesome-go findings; `popularity_metadata.py` stores neither the repository ID nor the archived flag
  Touches: `popularity_metadata.py`, `source_health.py`, `catalog-popularity.json`, their tests
  Acceptance: the JSON holds each repository's numeric ID and archived state; a changed ID at the same URL is reported as `replaced` and fails the run.
  Complexity: M

- [ ] P1 — Use the GitHub token in `source_health.py` and report archived before moved
  Why: 648 GitHub repositories can't be checked at 60 anonymous requests an hour, and a moved repository hides that it's archived.
  Evidence: GitHub REST rate-limit documentation; `classify_github` returns `moved` before it reads `archived`
  Touches: `source_health.py`, `test_source_health.py`
  Acceptance: a full run finishes with no GitHub rate-limit results when `gh` is signed in, still works signed out, and an archived repository that also moved is reported as archived with its new address.
  Complexity: S

- [ ] P1 — Check the six-month age rule automatically
  Why: the rule is written down but every submission is checked by hand.
  Evidence: offa/android-foss #787, where the maintainer asked for automation; `CONTRIBUTING.md` criterion 9
  Touches: `contributor_check.py`, `test_contributor_check.py`, `CONTRIBUTING.md`
  Acceptance: a changed entry whose GitHub, GitLab or Codeberg repository is under six months old gets an error with its creation date; a host with no date gets a warning.
  Complexity: M

- [ ] P1 — Fix store-button contrast in the light theme
  Why: the button text is harder to read than the accessibility minimum allows.
  Evidence: measured, 4.09:1 on 33 elements with axe-core 4.14.1; WCAG 1.4.3 requires 4.5:1. White text on the same color measures 4.66:1.
  Touches: `assets/styles.css` (`.card-actions .store-button`)
  Acceptance: axe-core reports zero contrast violations in both themes at desktop and 360-pixel widths, including the hover state.
  Complexity: S

- [ ] P1 — Give each card link a name that includes the app
  Why: a screen reader's link list reads "View source" 24 times with no way to tell them apart.
  Evidence: measured; WCAG 2.4.4
  Touches: `assets/app.js` (`createCard`)
  Acceptance: every card link's accessible name starts with its visible text and includes the app name, and axe-core reports no label mismatch.
  Complexity: S

### P2

- [ ] P2 — Show real store summaries on cards and search them
  Why: cards carry generated filler, and an app's name often doesn't say what it does.
  Evidence: measured, 692 of 784 apps have an English summary in the store indexes (about 37 KB of text); F-Droid 2.0 search; Android Police review, 2026-10-03
  Touches: `trust_metadata.py`, `catalog-trust.json`, `assets/app.js` (`cardDescription`, `searchText`)
  Acceptance: cards show the store summary when there is one, and searching a word found only in a summary returns that app.
  Complexity: M

- [ ] P2 — Keep filters in the address and show them as removable chips
  Why: a filtered view can't be shared or bookmarked, and the page says only "N active filters".
  Evidence: measured, only `q` is written to the URL; Baymard's filter and applied-filter research
  Touches: `assets/app.js` (`updateSearchUrl`, `loadCatalog`, `renderResults`), `index.html`, `assets/styles.css`
  Acceptance: opening a copied address restores the search, every filter and the sort; each active filter has its own remove button.
  Complexity: M

- [ ] P2 — Show each app's license and filter by it
  Why: the license is already in the trust data and never displayed.
  Evidence: `catalog-trust.json`; IzzyOnDroid's license filter; r/fossdroid LibreFind thread, where a reader couldn't tell what "gpl-2.0" means
  Touches: `assets/app.js`, `index.html`
  Acceptance: cards with license data show it, a filter groups licenses by family, and each family has a one-sentence plain explanation.
  Complexity: M

- [ ] P2 — Filter by a specific anti-feature
  Why: the only choices are any anti-feature or none, and 87 of the 144 flagged apps are flagged only for using a non-free network service.
  Evidence: `catalog-trust.json` (NonFreeNet on 115 apps, Tracking on 15); F-Droid 2.0's "non-free network services" filter
  Touches: `assets/app.js` (`matchesTrust`), `index.html`
  Acceptance: users can exclude one or more named anti-features, and the result count matches the data.
  Complexity: S

- [ ] P2 — Use the source release date when a store date is missing
  Why: 90 apps show no update date, and the "Updated" filter treats them as unknown.
  Evidence: measured, 66 of the 90 have a GitHub push date and 58 have a release date; F-Droid forum topic 29919; Hacker News 42798108
  Touches: `assets/app.js` (`prepareItem`, `matchesRecency`, `createCard`)
  Acceptance: those apps show "Source release" or "Source updated" with the date and answer to the filter; store dates still win when present.
  Complexity: S

- [ ] P2 — Show how old the trust and popularity data is
  Why: users can't tell whether a warning is from today or last year.
  Evidence: `generatedAt` exists in `catalog-trust.json` but isn't displayed, and `catalog-popularity.json` has none; IzzyOnDroid shows a last-updated stamp
  Touches: `popularity_metadata.py`, `assets/app.js`, `index.html`
  Acceptance: the page shows both dates, and both JSON files carry `generatedAt`.
  Complexity: S

- [ ] P2 — Link the reproducible badge to its evidence
  Why: "Reproducible verified" means little without a way to check it.
  Evidence: F-Droid's 2025-05-21 post recommends linking badges to more information; `https://verification.f-droid.org/packages/<package>/` serves the per-app page
  Touches: `assets/app.js` (`createCard`)
  Acceptance: the badge is a link that opens the app's verification page and has a name that includes the app.
  Complexity: S

- [ ] P2 — Finish the Spanish page
  Why: the page declares itself Spanish while headings, cards and errors stay in English, so screen readers mispronounce them.
  Evidence: measured with `?lang=es`; WCAG 3.1.2; 298 apps have a Spanish store summary
  Touches: `assets/app.js` (`copy`, `applyLocale`, `createCard`, `showError`), `index.html`
  Acceptance: no English interface text remains with `?lang=es`, and any English summary shown there is marked `lang="en"`.
  Complexity: M

- [ ] P2 — Publish the full list as a readable page
  Why: "Read the full catalog" and the no-JavaScript link open raw Markdown.
  Evidence: measured, GitHub Pages serves `README.md` as `text/markdown`; awesome-selfhosted recommends its HTML version over Markdown
  Touches: `catalog_export.py`, new `catalog.html`, `index.html`, `sw.js`, `build_release.py`
  Acceptance: both links open a styled page listing every app by category that works with JavaScript off, and a test keeps it in step with `catalog.json`.
  Complexity: M

- [ ] P2 — Replace the preloaded 326 KB logo with a small one
  Why: a 42-pixel logo outweighs the three compressed data files together.
  Evidence: measured on the live site, 326 KB against about 115 KB
  Touches: `assets/brand/`, `index.html`, `sw.js`
  Acceptance: the header image is under 15 KB, stays sharp on high-density screens, and the master artwork is still in the repository.
  Complexity: S

- [ ] P2 — Stop caching a copy of the page for every search
  Why: the service worker stores each `?q=` address, so searches pile up on the device.
  Evidence: `sw.js` caches every same-origin GET
  Touches: `sw.js`
  Acceptance: ten different searches leave one cached copy of the page, and any `?q=` address still opens offline.
  Complexity: S

- [ ] P2 — Add a content security policy
  Why: it limits the damage if store-written text is ever rendered unsafely.
  Evidence: MDN's CSP guide covers the meta tag for static pages; the site loads nothing from other hosts
  Touches: `index.html`
  Acceptance: a policy limited to the site's own files is in place, with no console violations on load, search, theme change or offline use.
  Complexity: S

### P3

- [ ] P3 — Show result counts beside filter options
  Why: users can pick combinations that return nothing.
  Evidence: Baymard's filter research; Obtainium's catalog shows category counts
  Touches: `assets/app.js` (`fillSelect`, `applyFilters`)
  Acceptance: each option shows its count under the other active filters, and options with no results are disabled.
  Complexity: M

- [ ] P3 — Filter by minimum Android version
  Why: people with older phones can't tell what will install.
  Evidence: measured, 694 apps have `minSdkVersion` in the store indexes; F-Droid 2.0's device filter
  Touches: `trust_metadata.py`, `assets/app.js`, `index.html`
  Acceptance: choosing an Android version hides apps that need a newer one, and cards show the requirement.
  Complexity: M

- [ ] P3 — Add activity data for Codeberg and GitLab apps
  Why: 76 apps on those hosts show no stars, release or source date, so they rank lower in the default sort.
  Evidence: measured, 39 Codeberg and 37 GitLab entries; `popularity_metadata.py` handles only github.com
  Touches: `popularity_metadata.py`, `test_popularity_metadata.py`, `assets/app.js`
  Acceptance: public repositories on both hosts have stars, release and last-activity dates, and a rate limit on one host doesn't fail the run.
  Complexity: M

- [ ] P3 — Offer an Obtainium link for apps with no store listing
  Why: 46 apps have GitHub releases but no install route on the site.
  Evidence: measured; Obtainium's `BADGING.md` documents `obtainium://app/` links. Its web redirect carries analytics, so use the direct link.
  Touches: `assets/app.js` (`createCard`)
  Acceptance: those cards show an "Add to Obtainium" link that opens the app on a phone with Obtainium installed, with a note that Obtainium is required.
  Complexity: M

- [ ] P3 — Add a "recently added" view and feed
  Why: returning visitors can't see what's new.
  Evidence: fiedri's "Recently Added" page; OpenAPK and Fossdroid's "new" sections
  Touches: `catalog_export.py`, `catalog.json`, `assets/app.js`, new `feed.xml`
  Acceptance: each entry has the date it joined the list taken from git history, a sort uses it, and the Atom feed validates.
  Complexity: M

- [ ] P3 — Find apps by the proprietary app they replace
  Why: people ask for "an alternative to X" more than for a category.
  Evidence: r/fossdroid LibreFind thread (328 points); AlternativeTo; fiedri's "Alternatives to Google" page
  Touches: new data file keyed by source URL, `catalog_export.py`, `assets/app.js`, `CONTRIBUTING.md`
  Acceptance: searching the names of at least 50 common proprietary apps returns hand-checked replacements, labeled as such.
  Complexity: L

- [ ] P3 — Script the upstream sync
  Why: the fork had fallen 65 commits behind, and merging meant re-checking every change by hand.
  Evidence: measured during the 2026-12-22 merge
  Touches: new `upstream_sync.py`, a test, `CLAUDE.md`
  Acceptance: one command lists apps added, removed or changed upstream since the last merge, marks entries this fork left out on purpose, and changes nothing by itself.
  Complexity: M
