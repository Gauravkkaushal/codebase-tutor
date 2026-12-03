# TASKS

Legend: [x] done · [~] MVP / partial · [ ] not started

## Phase 0 — Research & specification
- [x] Competitor research (Understand Anything, DeepWiki, RepoPrompt, CodeGraph-class tools, Sourcegraph, explorer skills) → `docs/planning/COMPETITOR_ANALYSIS.md`
- [x] Agent skill formats (Agent Skills spec, Claude Code, Codex, Antigravity)
- [x] `docs/planning/PRODUCT_SPEC.md`, `docs/TECHNICAL_ARCHITECTURE.md`, `docs/planning/IMPLEMENTATION_ROADMAP.md`

## Phase 1 — Repository intelligence MVP
- [x] Inventory (git-aware), roles, languages, hashing, exclusions, secret handling
- [x] Stack detection with file:line evidence; entry points; monorepo; CI; containers
- [x] Tree-sitter JS/TS/TSX extractor (+ regex fallback); Python `ast` extractor
- [x] Imports (CJS/ESM/Python, tsconfig paths, workspaces), exports, bindings
- [x] Call resolution with labels; builtins/external separated from unresolved
- [x] Routes: Express-style, mounts, Flask/FastAPI (+prefixes), Django urlpatterns, Next.js file routes
- [x] SQLite knowledge store; snapshots with content-addressed blobs; git metadata
- [x] Evidence excerpts, highlights, redaction, registered refs

## Phase 2 — Learning & evidence
- [x] Overview, hubs, cycles, orphans, learning path, limitations
- [x] Symbol cards, callers/callees, deps, tests-for ranking with signals
- [x] Static flow tracing with branches/outcomes/guards
- [x] Explanation schema + validation + staleness/relocation; citation checker
- [x] SKILL.md + references (explanation framework, levels, checkpoints)

## Phase 3 — Interactive reports
- [x] report.md (localised) + standalone HTML (8 sections), offline, deep links
- [x] Architecture explorer (Cytoscape), flow playback with lanes + synced code, code explorer
- [x] Language switch en/hi/hinglish without re-index; i18n parity test
- [x] Real-browser test (Playwright + Chrome)

## Phase 4 — Contribution workflow
- [x] `ct context` with coverage table; readiness checklist; plan/review explanation types
- [ ] Issue/PR fetching helper (currently done by the agent with `gh`/web tools)

## Phase 5 — Persistent knowledge & change intelligence
- [x] Hash-incremental, resumable scans; auto-refresh on query
- [x] Snapshot / git-ref baselines; symbol + behaviour + contract diffs; impact; risks
- [ ] Persist per-snapshot symbol tables for history browsing without re-parsing

## Phase 6 — Simulation lab
- [x] L1 inferred scenarios; L2 approval-gated test runs (pytest/jest/vitest/mocha/generic)
- [~] L3 runtime tracing (Python full, Node CommonJS exports only)
- [ ] Automated before/after simulation in a temporary git worktree
- [ ] HTTP request-lifecycle capture for running servers

## Phase 7 — Multilingual & cross-agent
- [x] English, Hindi, Hinglish
- [x] Installer + adapters for Claude Code, Codex, Antigravity
- [ ] End-to-end trial inside Codex and Antigravity

## v0.3 — Visual report
- [x] `dataflow.system_map`: layered components + storage/external systems (DB, cache, session, files, queues,
      auth, email, cloud, templates) with call/import evidence on every edge
- [x] Data Flow tab: animated system map, packets per edge kind, evidence details, flow replay on the map
- [x] Flow player stage: animated packet through client → files → callee files → storages, outcome colours
- [x] Overview hero with count-up stats + mini system map; view transitions; reduced-motion support
- [x] i18n keys for all new UI in en/hi/hinglish; browser + engine tests
- [x] Full-stack inference (`access.py`): frontend axios/fetch URLs matched to the repo's own routes (request edges
      and a `client-call` first step in flows); Mongoose/ORM model handles → database read/write steps and edges
      (structurally-inferred); `router.get('/')` under a mount answers the mount path; trailing-slash tolerant trace
- [x] Small repos get finer modules (e.g. `frontend/src/pages`); frontend code placed in the client column,
      model folders in the data column; MERN fixture test

## v0.3.1 — Search, fallback parser, hardening
- [x] `ct search` matches every meaningful word separately (English + Hinglish question words ignored, light
      stemming, `snake_case`/`camelCase` joins, `POST /path` method filter, literal `_`/`%`), ranks by words matched,
      and lists the project's own code before examples/docs and tests; quoting optional
- [x] `--text` for `scan`, `overview`, `search`, `callers`, `callees`, `routes`, `tests-for` (docs list the exact set; a
      test keeps docs and parser in sync)
- [x] `changes --text`: routes reaching each changed symbol, "Routes affected", signature/contract/dependency changes
- [x] Regex fallback (no tree-sitter): real end lines, class methods, member assignments (`res.send = function`),
      bindings/exports, inline route handlers, pathless `app.use`, calls/branches/env vars; ignores code in comments
      and strings; linear time. Express: ~92% of routes and symbols identical to tree-sitter
- [x] Clear `tree-sitter-missing` warning (scan + overview) with the install command; flows from regex-parsed files
      are labelled `partially-verified`
- [x] Parser fingerprint (version + parser source hash + tree-sitter on/off): installing tree-sitter or updating the
      skill re-parses automatically, including on query commands
- [x] npm package excludes `__pycache__`/`.pyc`; installer prints the pip command for the installed copy, skips it when
      tree-sitter is present, and explains `externally-managed-environment`
- [x] Test suite runs on Python 3.9–3.13; without tree-sitter, precise-parsing tests are skipped with the reason

## v0.4 — Least effort, most understanding (research: `docs/planning/ROADMAP_100X.md`)
- [x] Market + learning-science research (Understand-Anything, DeepWiki, GitNexus, code-review-graph, Codebase-Memory,
      Unblocked, CodeTour skills, Lacy 2026 tours study, Anthropic 2026 skill-formation RCT, PRIMM, hotspots)
- [x] `ct brief`: project on one screen (purpose, run commands, ports, env names, layers, read-first, features,
      first flow, domain words, hotspots, next questions); auto-scan on first use
- [x] `ct rank`: weighted PageRank over imports + calls, tier penalty for examples/docs/tests, signals per file;
      top-down reading order (entry → route files → dependencies; callers before callees; library public API first)
- [x] `ct diagram architecture|flow`: Mermaid system map / core-file graph and sequence diagrams (validated with Mermaid 11)
- [x] `ct why` (git log -L, PR/issue links, blame owners) and `ct hotspots` (commits × size, single owners); label `history-observed`
- [x] `ct quiz` (predict / where / handler / caller / order) + `ct quiz check` + `ct progress` (Leitner boxes)
- [x] `ct tour onboarding|flow|validate`: CodeTour files with hash-checked anchors and agent narration
- [x] Report: *Start here* landing page and *Practice & tours* tab (tour player + quiz), en/hi/hinglish; Mermaid in report.md
- [x] Go + Java extractors (Tree-sitter): typed receiver resolution, interface calls inferred, Java overloads by arity,
      Gin/Echo/Chi/Fiber/net/http routes incl. groups and register functions, Spring MVC/JAX-RS routes, outcomes,
      env names, Go same-package and Maven mirrored-path test links, go.mod/Maven/Gradle stack + run commands
- [x] SKILL.md rewritten: answer skeleton, first-contact playbook, PRIMM, practice loop, comprehension-debt mode
- [x] Fixes: root manifest over nested examples; JVM package folders not treated as examples
- [x] 88 tests (Go/Java, learning features, browser test of the new tabs)

## v0.4.1 — Full test pass (`docs/VALIDATION.md` §11)
- [x] Fresh-install, npm pack, Python 3.11–3.13, no-tree-sitter, acceptance test, 9-repo matrix, edge cases, Mermaid render check
- [x] NestJS routes + global prefix + TS constructor-injection call resolution; decorators not counted as calls
- [x] express-async-handler / memo / forwardRef wrapped functions as symbols
- [x] Django class-based views and DRF routers expanded per HTTP method; readable Django paths
- [x] FastAPI include_router prefixes (nested, settings constants); FastAPI/Flask app objects as entry points
- [x] Reading order: strongest entry first, library heuristic only for libraries, Next.js root layout/page first
- [x] Honest coverage section for empty/unsupported repos; quiz explains empty result; auto-scan for every command
- [x] 94 tests

## Next
- [ ] MCP server (`ct mcp`) for Cursor / Windsurf / Copilot
- [ ] Interface → implementations hints (Go method sets, Java `implements`)
- [ ] Domain view (business capabilities → flows)
- [ ] C# / Kotlin / Rust extractors
- [ ] Type-aware TS resolution (compiler API helper); optional SCIP import
- [ ] NestJS / Spring / Django CBV / `register_blueprint` / `include_router` wiring
- [ ] Validate on React, Next.js and a large TS monorepo
- [ ] Learner study (protocol in `docs/VALIDATION.md`)
