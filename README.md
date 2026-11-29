# WebVault — v1.4.3

Standalone Spider-Man comic collection manager.

[Open WebVault](https://theparsifal21.github.io/Webvault/)

## Features
- Ownership tracking, storyline grouping, cover variants, original prices in HUF.
- Local browser storage, JSON backup and restore, installable PWA.
- Automatic Kingpin catalogue sync every six hours and manual refresh in Settings.

## Maintenance v1.4.3
- Covers are real image files in `covers/` (about 3 MB, loaded lazily) instead of 4.4 MB of base64 in `covers.js`, which is now a small path map. The first paint no longer waits on megabytes of script.
- The inline catalogue in `index.html` (used for first run and offline) is regenerated from `kingpin-catalog.json` by `update-catalog.py`; a test fails if the two drift apart.
- Hardcoded special cases are gone: original prices come from the catalogue's `originalPrice` field, and the issue 89/90 cover remap is baked into `covers.js`. Sync now backfills `originalPrice` and `release` on existing items without touching values you set.
- Updater drops duplicate cover URLs (ignoring cache-busting query strings), caps covers at 8 per issue, and with `--check-covers` removes URLs that return 404/410 (never on network errors, and never if most covers look dead).
- Service worker cache is named after the version (`webvault-v1.4.3`) and precaches `covers.js`; old `relic-*` caches are cleaned up.
- Installable icon: separate full-bleed maskable icon; duplicate `icon.svg` removed.
- New tests: Node harness running the real page script (ownership migration, sync, prices, covers) plus repository consistency checks.

## Maintenance v1.4.2
- Supports the current Kingpin webshop and legacy catalogue, including official Shoprenter CDN covers.
- Retries transient HTTP errors, logs source failures and preserves existing catalogue on empty results.
- Adds regression tests for parsing, variants and metadata preservation.
- Updates Actions runtimes; no changes to collection storage keys or visual design.

## Deployment
GitHub Pages serves main from the repository root. The catalogue workflow commits only `kingpin-catalog.json` and the regenerated catalogue block in `index.html`. GitHub's default Actions token may not trigger a branch-based Pages rebuild; verify deployment after automated commits and configure a dedicated Pages deployment if required.

## Tests
`pip install requests beautifulsoup4`
`python -m unittest -v test_catalog`
`node test_app.js` (Node 18+, no dependencies)

Release checklist: bump the version in `README.md` (title), `index.html` (Settings) and `sw.js` (`CACHE`); a test checks they agree.

## Issue IDs
Regular issues use `kingpin-ahp-<n>` (1–99+). Older records identified by release (`kingpin-ahp-2019/2`) and year-only specials (`kingpin-ahp-2013`) remain in the catalogue. Regular issue *n* maps to release `(2012 + floor((n-1)/6))/((n-1)%6+1)`, which is how the one-time ownership import in `index.html` matches legacy IDs to issue numbers. Do not rename IDs: collection data in browsers is keyed on them.

## Limitations
External sites can change markup or availability. No catalogue match is treated as failure rather than deleting existing records. Collection data is local; export backups regularly.
