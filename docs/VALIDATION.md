# Validation & benchmarking — v0.1 (2026-11-20)

Everything below was run in the build environment (Linux, Python 3.13, Node 22, Chrome) against real clones.
Numbers are measurements, not estimates. Where something was not measured, it says so.

## 1. Automated tests

`python -m pytest` → **28 passed** (parsers, scan/incremental, resolution, routes/mounts, flows, evidence + redaction,
explanations + staleness, citations, change intelligence vs snapshot and git ref, contribution context, approval gate,
real pytest execution incl. a deliberately failing run, Python runtime tracing, report generation in 3 languages,
secret exclusion, i18n parity, and a real-browser test of the HTML report via Playwright + Chrome with zero console errors).

## 2. Scale and speed

| Repo | Files | Parsed lines (langs) | analysed/partial/failed | Full scan | No-change re-scan | Call sites | verified | inferred | external+builtin | unresolved |
|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|
| expressjs/express | 216 | 22,049 (JS) | 142/0/0 | 0.7 s | 0.12 s | 11,666 | 3% | 12% | 43% | 42% |
| pallets/flask | 236 | 18,392 (Python) | 83/0/0 | 0.5 s | 0.11 s | 3,961 | 18% | 14% | 30% | 37% |
| honojs/hono (TS, pnpm workspace) | 573 | 95,726 (TS/TSX/JS) | 433/8/0 | 1.7 s | 0.13 s | 45,723 | 14% | 5% | 10% | 71% |
| django/django | 7,032 | 537,998 (Python/JS) | 2,984/3/0 | 9.2 s | 0.37 s | 193,754 | 22% | 8% | 14% | 56% |

Django index: 91 MB SQLite; snapshot blobs 31 MB; report `data.js` 16 MB, generated in 1.9 s. Peak RSS of the scan
process ≈ 112 MB. "Unresolved" counts every call site the engine could not bind statically (e.g. `self.assertEqual`
inherited from a framework class, method calls on typed objects in TS, supertest chains). They are reported, never drawn
as edges.

## 3. Correctness spot checks (manually verified against source)

| # | Check | Result |
|---|---|---|
| 1 | Express `res.status` extracted at `lib/response.js:65-77`; flow shows the two `throw`s and `return this` at the right lines | correct |
| 2 | Express `POST /login` (examples/auth) flow: guard `!req.body` → 400, `authenticate()` resolved locally, `next(err)` failure path, success/failure redirects; `req.session.regenerate` honestly marked unresolved | correct |
| 3 | Express mounted router: `GET /api/v1/users` resolved through `app.use('/api/v1', require('./controllers/api_v1'))` | correct (after fixing a re-resolution bug, see §6) |
| 4 | Django `get_object_or_404`: 15 resolved callers. `grep` finds 20 textual occurrences outside the definition/`aget_`/docs; the 5 not resolved are all strings/docstrings | 15/15 real call sites found, 0 false positives |
| 5 | Flask tutorial `POST /auth/register` with Blueprint `url_prefix="/auth"`; `get_db()` resolved into `flaskr/db.py`; `IntegrityError` handler shown as failure path | correct (after adding Blueprint prefixes, see §6) |
| 6 | Express change (added `if (code === 418) throw …` to `res.status`): detected condition + exit added, 208 impacted symbols by distance, tests to run led by `test/res.status.js`, risk "behaviour change without test change" | correct; change reverted |
| 7 | Express change in `examples/auth` login handler: behaviour signals, route reaching (`POST /login`), security-sensitive risk, `test/acceptance/auth.js` suggested | correct |
| 8 | Explanation validator: invented path `src/nope.js` and range `130-999` rejected; after a code edit, 8 refs valid, 1 moved (new range given), 1 stale | correct |
| 9 | `.env` with a fake secret never appears in `data.js`; `secret: 'shhhh…'` literal shown as `«redacted»` in excerpts | correct |

## 4. Execution evidence (approval-gated runs)

| Run | Result |
|---|---|
| Express `mocha test/res.status.js test/res.sendStatus.js` via `ct tests run --yes` | 19 passed, 0 failed (per-test results parsed from mocha JSON) |
| Express `mocha test/acceptance/auth.js` (with the login change applied) | 10 passed |
| Express runtime trace of `test/res.status.js` (Node hook) | 988 events, 13 functions; `res.status` 16 calls / 7 throws, `app.handle` 16 calls — matches the test file's invalid-status cases |
| Fixture pytest run, then a deliberately broken `check_password` | 3 passed → 1 failed, failing test named correctly |
| Fixture Python runtime trace | `Session.refresh` → `Session.validate` observed once each |

Without `--yes`, both `tests run` and `runtime` returned `needs-approval` and executed nothing.

## 5. Report

Generated for Express in en / hi / hinglish; opened in Chrome via Playwright: all 8 sections render, graph canvas
draws, flow player steps and syncs code, deep links highlight the exact range, language switch works, mobile width
(390 px) collapses navigation. No console errors (one Cytoscape warning about wheel sensitivity was found and removed).

## 6. Bugs found by validation (all fixed)

1. Class bodies were walked twice (Tree-sitter node identity comparison) → duplicated calls.
2. Re-resolution turned `mount` routes back without targets on the second scan → mount prefixes lost.
3. Missing SQLite indexes made a forced full re-scan of Django take 26.9 s → 9.2 s after indexes.
4. A fresh database failed because an index was declared before its table (caught by the test suite).
5. `return res.status(401).json()` produced duplicated flow steps → merged.
6. Test ranking counted every call row (score inflation) → one signal per file.
7. Flask Blueprint `url_prefix` and FastAPI `APIRouter(prefix=)` were ignored → applied.

## 7. Rubric (provisional, author-assessed — not an independent benchmark)

| Category (weight) | Provisional | Basis |
|---|---:|---|
| Technical correctness (25%) | 80 | All spot checks correct after fixes; dynamic wiring not resolved |
| Evidence accuracy (20%) | 95 | Lines come from parsers and are hash-checked; validator rejects invented refs |
| Beginner comprehension (15%) | not measured | Requires learner study (§8) |
| Execution-flow accuracy (15%) | 70 | Correct where resolved; 37–71% of call sites unresolved, flagged per step |
| Context completeness (10%) | 70 | Callers/tests/routes found; DI/decorator frameworks missing |
| Report usability (5%) | 75 | Browser-tested by the author, no user testing yet |
| Performance (5%) | 90 | 538k lines in 9 s; sub-second incremental |
| Change-impact analysis (5%) | 75 | Symbol/behaviour diff + callers; impact limited to resolved edges |

A weighted total is deliberately **not** reported because one category is unmeasured.

## 8. Not yet validated

- **React and Next.js repositories, and a large TypeScript monorepo beyond Hono** — not run in this session. Next.js
  file routes are implemented but untested on a real Next.js app.
- **Learner study** (beginners before/after). Protocol: give 6–10 learners a task in an unfamiliar repo (e.g. "make
  Express's `res.redirect` reject non-http URLs and add a test"); half with Codebase Tutor, half with editor + search;
  measure time to locate code, accuracy of an architecture explanation (rubric), ability to trace the request (graded
  against `ct trace` + manual key), tests identified, change correctness (tests pass), and an explain-back interview.
- **Inside Codex and Antigravity**: install layouts follow their docs, but the skill was exercised only through the CLI here.
- **Windows/macOS**: written to be portable (pathlib, no shell-specific code) but only run on Linux.

## 9. Acceptance run on the user's computer (2026-11-21)

`acceptance_test.py` (Definition of Done, 18 points + approval gate + safety) against a fresh expressjs/express
clone @ 43fca52, in the Claude desktop app's Linux workspace on the user's machine (Python 3.10): **20/20 passed**,
including real mocha runs (16 + 10 tests passed) and a runtime trace. Agent-level test: two questions (English,
Hinglish) answered via the skill; all 25 citations verified by `ct verify --file` (0 problems). Bug found and fixed:
same-line call/return ordering in flows. Pending: the user's own verification checklist (`VERIFY-CHECKLIST.md`) and a
run on native Windows Python.

## 10. v0.4.0 (2026-12-02)

`python -m pytest` → **88 passed** (Linux, Python 3.13, Chrome via Playwright), including new tests for `brief`, `rank`,
diagrams, `why`/`hotspots`, tours (anchor staleness), quizzes + Leitner progress, Go (Gin) and Java (Spring) fixtures,
and the report's *Start here* / *Practice & tours* tabs. Without tree-sitter (`CT_NO_TREE_SITTER=1`): 32 passed,
56 skipped (precise-parsing tests), 0 failed.

| Repo | Scan | `brief` | `report` | Call sites | Unresolved |
|---|---:|---:|---:|---:|---:|
| expressjs/express | 0.7 s | 0.2 s | 0.4 s | 11,664 | 42% |
| pallets/flask | 0.6 s | 0.2 s | 0.5 s | 3,961 | 37% |
| spring-projects/spring-petclinic (Java) | 0.3 s | 0.1 s | 0.2 s | 1,721 | 27% |
| gothinkster/golang-gin-realworld-example-app (Go) | 0.3 s | 0.1 s | 0.2 s | 2,228 | 40% |

Spot checks (read against the source):

| # | Check | Result |
|---|---|---|
| 1 | Express read-first order | `index.js → lib/express.js → lib/application.js → lib/response.js → lib/request.js → lib/utils.js` (v0.3 started with example apps) |
| 2 | Flask identity + read-first | "Flask 3.2.0.dev" from root `pyproject.toml` (v0.3 showed `flask-example-celery`); starts at `src/flask/__init__.py` (public API) |
| 3 | Gin realworld routes | `PUT /api/articles/:slug` etc.: prefixes from `v1 := r.Group("/api")` + `articles.ArticlesRegister(v1.Group("/articles"))` applied to routes inside the register function |
| 4 | Go fixture flow `POST /api/users` | `h.svc.Register` resolved through the struct field type (verified), `s.repo.Exists` through interface `UserStore` (structurally inferred), `return nil, ErrExists` failure, bare `return` neutral, `c.JSON(http.StatusBadRequest…)` failure |
| 5 | Spring fixture + petclinic | `userService.register()` via injected field type (verified), `repo.save()` on an interface (inferred), `ResponseEntity.badRequest().build()` external; petclinic `Owner.getPet(1)`/`getPet(2)` overloads kept apart by arity |
| 6 | Mermaid | All architecture and sequence diagrams for express, flask, petclinic, gin realworld and the fixtures render with Mermaid 11 (labels with `()` are quoted) |
| 7 | `ct why` on a fixture with `(#42)` commits | commits listed newest first with `pull-request #42`; blame owner reported; shallow-clone note on real clones |
| 8 | Tours | after editing an anchored line `validate` reports it `stale`; deleting a file makes the tour invalid |

Not yet validated: a learner study (the quiz and progress features make it measurable — see §8), Windows/macOS,
very large Go/Java monorepos.

## 11. v0.4.1 — full test pass (2026-12-03)

**Install & unit tests.** Fresh clone of `main` → installer to a clean home (Claude Code, Codex, Antigravity paths) →
`npm pack` (75 files, all new modules included). `pytest`: **94 passed** on Python 3.13 (with browser test), 92 passed +
1 skipped on 3.11/3.12 venvs (PyYAML-only test skipped), 35 passed + 59 skipped without tree-sitter. `vermin`: minimum
Python 3.9. Acceptance test on expressjs/express: 19 passed, 0 failed, 1 skipped (needs approval to run repo code).

**Real-repo matrix** (`brief`, `routes`, `diagram architecture`, `trace` + `diagram flow` of the suggested first
request, `quiz`, `tour onboarding`, `hotspots`, `why`, `report`, `brief --text` on each):

| Repo | Stack | Routes found | First request traced | All commands | Quiz | Tour |
|---|---|---:|---|---|---:|---|
| shadcn-ui/taxonomy | Next.js app router, Prisma | 8 | `POST /api/posts` (21 steps) | ok | 6 | valid |
| lujakob/nestjs-realworld-example-app | NestJS, TypeORM | 21 | `POST /api/users/login` (23 steps) | ok | 6 | valid |
| gothinkster/django-realworld-example-app | Django + DRF | 18 | `POST /api/profiles/<username>/follow` | ok | 6 | valid |
| fastapi/full-stack-fastapi-template | FastAPI + React | 23 | `GET /api/v1/items/` (34 steps) | ok | 6 | valid |
| bradtraversy/proshop_mern | MERN | 34 | `POST /api/products/:id/reviews` (25 steps) | ok | 6 | valid |
| expressjs/express | library | 257 (incl. examples/tests) | `POST /login` (example) | ok | 6 | valid |
| pallets/flask | library | 315 (incl. examples/tests) | `POST /auth/register` (tutorial) | ok | 6 | valid |
| spring-projects/spring-petclinic | Spring Boot | 17 | `POST /owners/{ownerId}/pets/{petId}/edit` | ok | 6 | valid |
| gothinkster/golang-gin-realworld-example-app | Gin, GORM | 31 | `PUT /api/articles/:slug` | ok | 6 | valid |

All 18 Mermaid diagrams (architecture + first flow for each repo) render in Mermaid 11. Edge cases — empty folder,
folder without git, Rust-only repo, files with syntax errors, Hindi file/folder names, CRLF line endings, a 4 MB file,
`node_modules`, a symlink loop, a `.env` with a fake secret — produced no crash; the secret never reached
`.codebase-tutor/`. New-user walkthrough (Hinglish answer about `POST /api/orders` in proshop following SKILL.md):
7/7 citations verified by `ct verify --file`.

**Bugs found and fixed in this pass**

| # | Found on | Bug | Fix |
|---|---|---|---|
| 1 | proshop | `const addOrder = asyncHandler(async (req, res) => …)` controllers had no symbols → 21 handlers unresolved | wrapped functions (`asyncHandler`, `memo`, `forwardRef`, …) become symbols; flows now enter them |
| 2 | nestjs-realworld | 0 routes: NestJS decorators unsupported | `@Controller` + `@Get/@Post/…` routes, `app.setGlobalPrefix`, typed DI calls (`this.articleService.create()` → `ArticleService.create`, verified); decorators no longer counted as request calls |
| 3 | django-realworld | 11/11 class-based-view handlers unresolved; regex paths unreadable | `X.as_view()` → one route per HTTP method the class implements; DRF `router.register` → list/create/retrieve/update/destroy routes; `^articles/(?P<slug>…)/?$` shown as `/articles/<slug>` |
| 4 | fastapi template | routes missing `/api/v1`; read-first began at `config.py` | `include_router(…, prefix=…)` mounts composed across files, `settings.API_V1_STR` constant resolved; `FastAPI()`/`Flask()` app objects marked as entry points |
| 5 | proshop, nestjs, fastapi | "public API first" library heuristic fired on apps (`Message.js`, `user.entity.ts`, `config.py` shown first) | only for projects without routes, and only counting test/example importers; duplicate entries removed; strongest entry (app object / server start) first |
| 6 | taxonomy | Next.js app started at API route files | root `app/layout.tsx` and home `page.tsx` (route groups supported) come first |
| 7 | all | bare `return` after `res.status(400)`/`throw` shown as ✓ success | neutral outcome |
| 8 | empty / Rust repos | brief was blank, quiz returned nothing silently | "Coverage" section says what could not be read and why; quiz explains why it has no questions; `cargo` commands |
| 9 | first use | `ct routes`/`ct trace` before a scan returned an error | every command builds the index on first use |
| 10 | all | domain words polluted by framework terms (`dto`, `entity`, `apiview`, `constructor`) | framework vocabulary excluded |
| 11 | proshop (pitch screenshots) | a *predict* quiz question used a guard whose "outcome" was a `catch` 12 lines below — teaches the wrong thing | predict questions only use exits right inside the guard (≤ 3 lines), never `catch`/`else`/bare returns |
| 12 | proshop | sequence diagram: `throw` in a catch had no ✗, a bare `return` was drawn, chained calls drew the same hop twice | ✗/✓ from the outcome everywhere, bare returns skipped, repeated hops merged |
