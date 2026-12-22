# Listing Presence on the Frappe Marketplace

The [Frappe Marketplace](https://github.com/frappe/marketplace) is a registry repository: an app is listed by a pull request that adds it there. Nothing in this folder is submitted on its own.

## What's ready

- `apps-entry.json`: the entry to add to the registry's `apps.json`.
- `pyproject.toml` declares the version (from `presence/__init__.py`) and `[tool.bench.frappe-dependencies]`, which the Marketplace check compares with the release.
- The logo in `presence/public/images/`, as a square SVG and a 512 px PNG.
- The Marketplace check's Semgrep rules run in this repository's CI, so a release shouldn't fail them there.

## Before the first listing

1. Make the repository public. The Marketplace only installs from public GitHub repositories, and `logo_url` points at the raw file on GitHub.
2. Merge the release branch, so the release commit is on `version-16`.
3. Open a pull request on frappe/marketplace that adds `apps-entry.json` to `apps.json` and an `apps/presence.json` releases file, for example with the registry's `tools/add_release.py` run from a checkout of this app. The check installs the release on a real bench and merges a new app on its own when it passes.

For later releases, open a pull request on frappe/marketplace that adds the new release to `apps/presence.json`, for example with the registry's `tools/add_release.py`.
