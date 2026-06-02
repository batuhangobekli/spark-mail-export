# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.0.2] - 2026-06-03

### Changed
- Renamed PyPI package to `spark-mail-export` to match GitHub repository name

## [0.0.1] - 2026-06-02

### Added
- Initial release
- **Interactive UI** with arrow-key navigation (↑/↓), Space to toggle, Enter to confirm
  - Multi-select account picker with "Select All" option
  - Single-select menus for export format and options
  - Automatic fallback to plain text input when terminal doesn't support curses
- Auto-detect Spark Classic and Spark Desktop installations
- Reliable email address extraction from Spark's `additionalInfo` JSON field
- Accounts sorted by email count (highest first)
- Export to EML files (one per email, per-folder organization)
- Export to MBOX archives (one per folder)
- CSV index with searchable email metadata
- HTML body extraction from Spark's local cache
- Attachment extraction from locally cached files
- **CLI arguments** for non-interactive/automated usage:
  - `--account EMAIL` — export a specific account
  - `--all` — export all accounts
  - `--output, -o DIR` — custom output directory
  - `--format, -f {eml,mbox,both}` — export format
  - `--folder NAME` — filter by folder
  - `--date-from`, `--date-to` — date range filters
  - `--dry-run` — preview without writing files
  - `--list-accounts` — show all accounts and exit
  - `--list-folders EMAIL` — show folders for an account and exit
  - `--include-no-body` — include emails without cached body
  - `--quiet, -q` — suppress progress output
- Any CLI argument automatically triggers non-interactive mode
- Clear error messages when required arguments are missing
- Progress bar with export statistics
- "Press Enter to continue" pause before interactive selection UI
- Read-only database access (cannot modify Spark's data)
- Neutral export file wording (no app-specific branding in exported files)
- Comprehensive error handling and edge case coverage
- Zero external dependencies (Python 3.8+ stdlib only)
