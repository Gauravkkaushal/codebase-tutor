# CLI reference

`python <skill>/scripts/ct.py [-C REPO] [--no-refresh] <command> [...]` — output is JSON. `scan`, `overview`, `search`, `symbol`, `evidence`, `callers`, `callees`, `routes`, `tests-for`, `trace`, `context`, `changes`, `brief`, `rank`, `hotspots`, `why`, `diagram`, `tour`, `quiz` and `progress` also take `--text` for a readable version.
Query commands auto-run an incremental scan if the git working tree changed since the last scan.

| Command | Purpose |
|---|---|
| `init` | Create `.codebase-tutor/` (config, folders, its own `.gitignore`). |
| `scan [--full] [--jobs N] [--quiet] [--note T] [--text]` | Incremental index + resolution + detection + snapshot. Prints coverage and changes since last scan. |
| `status` | Unscanned changes, last snapshot, evidence status. |
| `overview [--section a,b] [--text]` | Stack, structure, entry points, hubs, routes, env names, learning path, coverage, limitations. |
| `search WORDS… [--limit N] [--text]` | Symbols, files, routes. Each meaningful word is matched separately (question words in English/Hinglish are ignored, `install skill` finds `install_skill.py`, `sign token` finds `signToken`, `POST /login` filters routes by method); results are ranked by how many words match. Quoting is optional. |
| `symbol TARGET [--text]` | Definition excerpt, callers, callees, control points, routes, ranked tests. TARGET: name, qualname, id, `file#name`, `file:line`. |
| `evidence PATH N[-M] [--highlight a,b-c] [--context K] [--register] [--text]` | Exact excerpt with line numbers and highlights; `--register` tracks it for staleness. |
| `callers TARGET [--text]` / `callees TARGET [--text]` | Resolved call edges with resolution labels. |
| `deps PATH` | Imports and importers of a file. |
| `routes [--text]` | All routes, mounts, middleware with handler ids and full paths. |
| `tests-for TARGET [--text]` | Ranked related tests with explicit signals. |
| `graph [--depth N] [--include-tests]` | Module graph, cycles, orphans. |
| `trace TARGET [--depth N] [--title T] [--no-save] [--text]` | Static flow (Level 1). |
| `context TARGET [--task T] [--text]` | Contribution context + coverage table. |
| `changes [--since last\|SNAP\|git:REF] [--text]` | Change intelligence (code, behaviour, contracts, routes affected, impact, risks). |
| `snapshots` | List snapshots. |
| `tests detect` / `tests plan TARGET` / `tests run --yes -- CMD…` / `tests list` | Test-backed verification (Level 2). |
| `runtime --yes [--lang python\|node] -- CMD…` | Runtime tracing (Level 3, experimental). |
| `explain add FILE` / `explain validate FILE` / `explain list` | Agent-authored explanations, validated against source. |
| `verify [--file MD\|-]` | Re-check evidence refs, explanations, and citations in Markdown. |
| `report [--lang L] [--out DIR]` | report.md + interactive index.html (lands on *Start here*; *Practice & tours* tab). |
| `brief [--text]` | The project on one screen: purpose (cited), how to run (install/dev/test, ports, env names — nothing executed), layers, read-first files in top-down order with reasons, features by resource, first request to trace, domain words, hotspots, next questions. Scans on first use. |
| `rank [--limit N] [--all] [--text]` | File importance: weighted PageRank over imports + resolved calls, examples/docs/tests down-weighted (`--all` includes them), with the signals behind each score. |
| `diagram architecture [--max N] [--text]` | Mermaid system map (client → layered modules → storages; dotted = HTTP, thick = data access) or, for small/single-package projects, the core-file dependency graph. |
| `diagram flow TARGET [--depth N] [--text]` | Mermaid sequence diagram of a route, symbol or saved flow id (guards as `alt`, ✓/✗ outcomes, unresolved calls as notes). |
| `why TARGET [--limit N] [--text]` | Git history of a symbol, `file:START-END` or file: commits (`git log -L`), messages, linked PR/issue numbers + URLs, current line owners. Label `history-observed`. |
| `hotspots [--commits N] [--limit N] [--text]` | Files that change most × size (bots/merges excluded), author counts, single-owner flags. |
| `tour onboarding \| flow TARGET [--notes JSON] [--out PATH] [--text]` | CodeTour `.tour` walkthrough saved in `.codebase-tutor/tours/`; `--out .tours/x.tour` copies it into the repo (ask first). |
| `tour validate FILE` | Re-check every tour anchor: missing files/lines are problems, changed lines are `stale`. |
| `quiz [--n N] [--topic T] [--seed S] [--reveal] [--text]` | Fact-checked practice questions (predict, where, handler, caller, order), each with evidence. Answers hidden in `--text` unless `--reveal`. |
| `quiz check QUIZ Q ANSWER` | Grade one answer (index, or comma list for `order`), update the learner's Leitner box. |
| `progress [--text]` / `progress record TOPIC EVENT [DETAIL]` | Learner model: studied core files, weak/due topics, suggested next. EVENT: explained, studied, correct, wrong. |

## Data layout (`<repo>/.codebase-tutor/`)

```
config.json                 user settings (language, include/exclude, budgets)
knowledge/index.db          SQLite: files, symbols, imports, exports, calls, routes, control, env_vars, test_links, evidence, snapshots, meta
knowledge/flows/*.json      saved static flows
knowledge/explanations/*.json  agent-authored, validated explanations (commit these if the team wants)
knowledge/contexts/*.json   contribution contexts
knowledge/changes/*.json    change analyses (+ latest.json)
snapshots/manifests/*.json.gz, snapshots/blobs/   repository states
runs/tests/<id>/            test runs (result.json, logs)
runs/runtime/<id>/          runtime traces
reports/                    generated report
tours/*.tour                CodeTour walkthroughs (ct tour)
learning/quiz-*.json, learning/progress.json   practice questions and the learner model
```
Exit codes: 0 ok · 2 no knowledge base / usage · 3 target not found · 4 evidence error.
