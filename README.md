# Codebase Tutor

[![CI](https://github.com/Gauravkkaushal/codebase-tutor/actions/workflows/ci.yml/badge.svg)](https://github.com/Gauravkkaushal/codebase-tutor/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Gauravkkaushal/codebase-tutor/actions/workflows/codeql.yml/badge.svg)](https://github.com/Gauravkkaushal/codebase-tutor/actions/workflows/codeql.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776ab?logo=python&logoColor=white)
![Platforms](https://img.shields.io/badge/tested%20on-Linux%20%7C%20macOS%20%7C%20Windows-555)

An evidence-driven AI agent skill for understanding unfamiliar — including very large — repositories, preparing safe
contributions, and verifying what a change actually did. Works in Claude Code, OpenAI Codex,
Google Antigravity, OpenCode and with DeepSeek models (Agent Skills format): type `/codebase-tutor <task>`.

**Understand → Explore → Trace → Learn → Modify → Simulate → Verify → Compare → Understand again.**

**New in v0.4 — least effort, most understanding**
- `/codebase-tutor` alone → **the project on one screen**: what it is, how to run it, the layers, the 5 files to read
  first *in the right order* (PageRank + top-down), the first request to trace, domain words, where the team works.
- **Pictures in chat**: Mermaid architecture and request sequence diagrams (`ct diagram`).
- **"Why is this code like this?"** from git history: the commits, PRs and owners behind exact lines (`ct why`).
- **Practice that sticks**: fact-checked quizzes (predict / locate / who-calls / order-the-steps) and spaced
  repetition progress (`ct quiz`, `ct progress`).
- **Code tours** for VS Code/Cursor (CodeTour) and inside the report (`ct tour`).
- **Go and Java** (Gin, Echo, Chi, Fiber, net/http; Spring MVC, JAX-RS): typed call resolution through struct
  fields / Spring-injected fields, routes with group prefixes, test links.
- Report lands on **Start here**; new **Practice & tours** tab. Research and roadmap: [`docs/planning/ROADMAP_100X.md`](docs/planning/ROADMAP_100X.md).

- A deterministic engine (`scripts/ct.py`, Python, no LLM) indexes the repo with Tree-sitter / Python `ast` into a local
  SQLite knowledge base, incrementally.
- The agent explains, teaches and reviews — and every explanation it saves is validated against exact, hash-checked
  source lines.
- Every claim carries a verification level: *verified in source*, *structurally inferred*, *test verified*,
  *runtime observed*, *partially verified*, *not verified*.
- A standalone interactive HTML report in **English, हिन्दी and Hinglish**: an animated overview, a **system map**
  (client → entry → routing → handlers → services → data → databases, caches, queues and external APIs, with
  moving packets and source evidence on every connection), flow replay on that map, an animated request-journey
  player, architecture graph, code evidence, learning center, contribution center, change analysis and simulation lab.

## Install (once) — works in Claude Code, Codex, Antigravity, OpenCode, DeepSeek

Requires Python 3.9+ (and Node only if you use `npx`).

```bash
git clone https://github.com/Gauravkkaushal/codebase-tutor.git
cd codebase-tutor

# Windows
python scripts/install_skill.py --agent all      # Claude Code, Codex, Antigravity (+ OpenCode reads these too)
python -m pip install -r requirements.txt         # precise JS/TS parsing + Go/Java support

# macOS / Linux
python3 scripts/install_skill.py --agent all
python3 -m pip install -r requirements.txt        # precise JS/TS parsing + Go/Java support

# alternatives
npx skills add Gauravkkaushal/codebase-tutor      # open skills CLI
npx codebase-tutor install --agent all            # after the npm package is published
```

## Use it

Open any project in your AI tool and type the skill name followed by the task:

| Tool | Command |
|---|---|
| Claude Code · Antigravity | `/codebase-tutor how does login work here?` |
| OpenAI Codex | `$codebase-tutor how does login work here?` |
| OpenCode | Name the skill in your prompt, e.g. `use codebase-tutor: how does login work here?` (OpenCode loads skills via its `skill` tool; it does not create a `/codebase-tutor` slash command) |
| DeepSeek | run it inside Claude Code or OpenCode, then use that tool's syntax |

`/codebase-tutor` alone gives the project on one screen, a diagram, and what to read first. More things to say:
`/codebase-tutor quiz me`, `/codebase-tutor why is validateToken written like this?`,
`/codebase-tutor make an onboarding code tour`, `/codebase-tutor maine AI se ye app banwaya, mujhe samjhao`. Full guide, DeepSeek setup and troubleshooting:
[`docs/USE_WITH_ANY_AI.md`](docs/USE_WITH_ANY_AI.md).

## The engine on its own (optional)

```bash
# The AI runs these for you; you can also run them directly:
python scripts/ct.py -C /path/to/repo brief --text              # project on one screen (scans automatically)
python scripts/ct.py -C /path/to/repo diagram architecture --text  # Mermaid picture
python scripts/ct.py -C /path/to/repo why authenticate --text      # commits/PRs behind those lines
python scripts/ct.py -C /path/to/repo quiz --text                  # practice questions
python scripts/ct.py -C /path/to/repo tour onboarding              # CodeTour walkthrough
python scripts/ct.py -C /path/to/repo trace "POST /login" --text
python scripts/ct.py -C /path/to/repo symbol authenticate --text
python scripts/ct.py -C /path/to/repo context authenticate --task "lock account after 5 failures" --text
# …edit code…
python scripts/ct.py -C /path/to/repo changes --text
python scripts/ct.py -C /path/to/repo tests plan authenticate
python scripts/ct.py -C /path/to/repo tests run --yes -- npx --no-install mocha test/acceptance/auth.js   # only after you approve
python scripts/ct.py -C /path/to/repo report --lang hinglish     # -> .codebase-tutor/reports/index.html
```

## What is in this folder

| Path | Purpose |
|---|---|
| `SKILL.md` | The canonical, agent-independent skill instructions |
| `references/` | Mode playbooks loaded on demand (evidence rules, architecture, learning, contribution, change intelligence, simulation, reports, large repos, CLI, explanation schema) |
| `bin/codebase-tutor.js`, `package.json` | `npx codebase-tutor …` launcher (installer + engine) |
| `scripts/ct.py`, `scripts/codebase_tutor/` | The engine (inventory, detection, parsers, resolution, store, evidence, flows, context, snapshots, changes, testing, runtime tracers, explanations, report) |
| `assets/report/` | HTML/CSS/JS report app + vendored Cytoscape.js (MIT) |
| `adapters/` | Install/permission notes per agent |
| `docs/` | Technical architecture, validation results, using it with any AI; `docs/planning/` holds the product spec, competitor analysis and roadmap |
| `tests/` | 97 automated tests with fixture repos (JS, Python, MERN, NestJS, Django/DRF, FastAPI, Next.js, Go/Gin, Java/Spring; incl. a real-browser report test) + `acceptance_test.py` (Definition of Done, run against an Express clone) |

## Safety model

No repository code runs without `--yes`, and the skill requires the agent to show the command and get your approval
first. `.env` values are never read; obvious secrets are redacted in excerpts and reports. Generated data stays in
`<repo>/.codebase-tutor/` (it ships its own `.gitignore`; explanations and config can be committed).

> **Runtime tracing runs the repository's own code.** `ct tests run --yes`, `ct runtime`, the simulation lab and the Node/Python tracers
> (`scripts/codebase_tutor/runtime/`) execute the project's tests or entry points with your user's permissions,
> network and files. Use them only on code you trust; for an unfamiliar or untrusted repository, stick to the static
> commands (scan, overview, trace, report) or run the tracer inside a container or VM. See [SECURITY.md](SECURITY.md).

## Development

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
ruff check .
pytest -q
```

CI runs the suite on Linux, macOS and Windows with Python 3.9 and 3.13, against the oldest and newest supported
Tree-sitter versions and with no Tree-sitter at all (stdlib fallback), drives the HTML report in a real browser, and
checks the npm package contents. The knowledge base schema is versioned with `PRAGMA user_version`; older indexes are
migrated in place (`scripts/codebase_tutor/store.py`). See [CONTRIBUTING.md](CONTRIBUTING.md).

## Honest limitations (v0.4)

- Symbol-level analysis for Python, JavaScript, TypeScript, TSX, Go and Java (Go/Java need `tree-sitter-go` /
  `tree-sitter-java`); other languages are inventoried, not parsed.
- Static call resolution is heuristic beyond imports, lexical scope and declared types; 27–42% of call sites stay
  unresolved on the real repos we measured (reported per step, never drawn as verified). Calls through interfaces /
  Spring beans are labelled structurally inferred.
- Flask `register_blueprint(url_prefix=…)`, Chi `r.Route(...)` closures and inherited Spring Data methods
  (`JpaRepository.save`) are not wired yet. (NestJS, Django class-based views / DRF routers and FastAPI
  `include_router` prefixes are, since v0.4.1.)
- Quizzes and tours are generated from facts; they do not yet adapt to free-text answers, and no learner study has
  been run.
- Node runtime tracing sees only calls through repo module exports (CommonJS); marked experimental.
- Not yet run inside Codex/Antigravity, on React/Next.js repos, or with real learners — see `docs/VALIDATION.md`.

MIT licensed. Changes are listed in [CHANGELOG.md](CHANGELOG.md).
