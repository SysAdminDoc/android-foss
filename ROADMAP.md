# Roadmap

Actionable work only. Historical and completed roadmap material is archived in CHANGELOG.md; blocked work is kept in Roadmap_Blocked.md.

## Research-Driven Additions

Evidence for each item is in RESEARCH.md. "Measured" means it was reproduced against the current site or data on 2026-12-22.

### P2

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
