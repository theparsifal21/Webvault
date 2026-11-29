# WebVault — v1.4.2

Standalone Spider-Man comic collection manager.

[Open WebVault](https://theparsifal21.github.io/Webvault/)

## Features
- Ownership tracking, storyline grouping, cover variants, original prices in HUF.
- Local browser storage, JSON backup and restore, installable PWA.
- Automatic Kingpin catalogue sync every six hours and manual refresh in Settings.

## Maintenance v1.4.2
- Supports the current Kingpin webshop and legacy catalogue, including official Shoprenter CDN covers.
- Retries transient HTTP errors, logs source failures and preserves existing catalogue on empty results.
- Adds regression tests for parsing, variants and metadata preservation.
- Updates Actions runtimes; no changes to collection storage keys or visual design.

## Deployment
GitHub Pages serves main from the repository root. The catalogue workflow commits changed JSON only. GitHub's default Actions token may not trigger a branch-based Pages rebuild; verify deployment after automated commits and configure a dedicated Pages deployment if required.

## Tests
`pip install requests beautifulsoup4`
`python -m unittest -v test_catalog`

## Limitations
External sites can change markup or availability. No catalogue match is treated as failure rather than deleting existing records. Collection data is local; export backups regularly.
