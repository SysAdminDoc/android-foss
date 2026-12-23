# Roadmap

Actionable work only. Historical and completed roadmap material is archived in CHANGELOG.md; blocked work is kept in Roadmap_Blocked.md.

## Research-Driven Additions

Evidence for each item is in RESEARCH.md. "Measured" means it was reproduced against the current site or data on 2026-12-22.

### P3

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
