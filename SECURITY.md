# Security Policy

## Threat model

Codebase Tutor reads repositories you point it at, which may be unfamiliar or untrusted.

- **Static commands** (`scan`, `overview`, `search`, `trace`, `report`, `explain`, `diagram`, ...) parse files and never execute repository code. `.env` files are never read, and obvious secrets are redacted from excerpts and reports.
- **Execution commands** (`tests run`, `runtime`, the simulation lab) run the repository's own code with your permissions, network and files. They refuse to start without `--yes`, and the agent skill must show the exact command and ask you first. Only approve them for code you trust, or run them in a container or VM.
- The HTML report is a local file with vendored assets; it makes no network requests.

## Reporting a vulnerability

Please do **not** open a public issue. Use GitHub's [private vulnerability reporting](https://github.com/Gauravkkaushal/codebase-tutor/security/advisories/new) or email **Gaurav457th@gmail.com**. Examples of what we want to hear about: a static command that executes repository code, a path outside the repository being written, secrets appearing in a report, or script injection through repository content into the HTML report.

You can expect an acknowledgement within 3 days and a fix or a plan within 14 days for confirmed issues.

## Supported versions

Only the latest release receives security fixes.
