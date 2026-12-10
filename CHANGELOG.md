# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- GitHub Actions CI: Linux, macOS and Windows on Python 3.9 and 3.13; oldest supported and no-Tree-sitter runs; real-browser report test; npm launcher and package-contents check
- CodeQL scanning and Dependabot for pip and Actions
- Versioned knowledge-base schema (`PRAGMA user_version`) with append-only migrations; an index from a newer version is refused with a clear message instead of failing later
- `requirements-dev.txt` and `requirements-min.txt`; Ruff configuration
- CONTRIBUTING, SECURITY, issue and PR templates

### Changed
- Tree-sitter dependencies have upper bounds, tested at both ends
- Planning documents moved to `docs/planning/` and left out of the npm package and installed skill
- README warns clearly that runtime tracing executes repository code

### Fixed
- History, dirty-file and change detection work when the project is a subfolder of a git repository or has non-ASCII file names; a second edit to a dirty file there no longer leaves the index stale
- `ct tests plan` suggests `go test ./<package>` for Go code, and ignores later commands in a chained `scripts.test`
- Commands no longer crash with `UnicodeEncodeError` on Windows consoles and pipes that use a legacy code page; output is always UTF-8
- A closure in the Go route parser now binds its loop variable explicitly
- Small lint fixes (unused loop variables, keyword `maxsplit`, SQL placeholders built with f-strings)

## [0.4.1]

- NestJS, Django class-based views / DRF routers and FastAPI `include_router` prefixes.

## [0.4.0]

- Project on one screen, Mermaid diagrams, `ct why` from git history, quizzes and spaced repetition, code tours, Go and Java support.
