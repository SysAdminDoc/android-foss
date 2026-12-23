# Roadmap

Actionable work only. Historical and completed roadmap material is archived in CHANGELOG.md; blocked work is kept in Roadmap_Blocked.md.

## Research-Driven Additions

Evidence for each item is in RESEARCH.md. "Measured" means it was reproduced against the current site or data on 2026-12-22.

### P1

- [ ] P1 — Name permissions and anti-features on cards, and stop flagging routine or expired ones
  Why: a bare count can't be judged, and 177 of the 550 permission warnings are only for notifications or legacy storage.
  Evidence: measured; Android `uses-permission` documentation (`maxSdkVersion`); F-Droid 2.1 alpha shows permissions in app details
  Touches: `trust_metadata.py` (`manifest_permissions`, `SENSITIVE_PERMISSIONS`), `assets/app.js` (`prepareItem`, `createCard`), `test_trust_metadata.py`
  Acceptance: permissions capped below Android 13 aren't counted; notifications and legacy storage alone don't trigger the warning; each card can show the plain names of its permissions and anti-features by mouse, touch and keyboard.
  Complexity: M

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
