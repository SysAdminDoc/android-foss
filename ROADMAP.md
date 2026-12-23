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
