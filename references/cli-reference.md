# CLI reference

`python <skill>/scripts/ct.py [-C REPO] [--no-refresh] <command> [...]` — output is JSON. `scan`, `overview`, `search`, `symbol`, `evidence`, `callers`, `callees`, `routes`, `tests-for`, `trace`, `context` and `changes` also take `--text` for a readable version.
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
| `report [--lang L] [--out DIR]` | report.md + interactive index.html. |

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
```
Exit codes: 0 ok · 2 no knowledge base / usage · 3 target not found · 4 evidence error.
