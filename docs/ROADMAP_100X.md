# Making Codebase Tutor 100× better — research, gaps, what shipped in v0.4, what is next

Research date: 2026-12-02. Goal set by the author: *the user should understand a codebase well with the least
possible effort.* Claims about other tools reflect their public pages on that date.

## 1. What the market and the research say

| Finding | Source | What it means for us |
|---|---|---|
| Understand-Anything is the category leader (70k+ stars mid-2026): multi-agent graph build, `/understand-chat`, `/understand-diff`, `/understand-onboard`, a **domain view** (business flows), persona-adaptive UI, 12 programming concepts explained in context, many agent platforms. | [GitHub](https://github.com/Egonex-AI/Understand-Anything), [Augment write-up](https://augmentcode.com/learn/understand-anything-71k-stars) | Graph + dashboard is table stakes. Its weak spots are ours to win: LLM-written summaries without line-level verification, large token cost on first run, no learning loop. |
| DeepWiki: maintainers report users filing "bugs" based on invented wiki content; pages go stale and cannot be removed. | [OpenWrt forum](https://forum.openwrt.org/t/important-consideration-deepwiki-ai-generated-docs-may-contain-inaccuracies/249471) | "Evidence or silence" + staleness checks is a real differentiator — keep it in every new feature. |
| GitNexus / code-review-graph / Codebase-Memory: Tree-sitter → local graph → MCP tools; Codebase-Memory measured 83% answer quality vs 92% for a file-reading agent at 10× fewer tokens. | [GitNexus](https://github.com/abhigyanpatwari/gitnexus), [code-review-graph](https://pypi.org/project/code-review-graph/), [arXiv 2603.27277](https://arxiv.org/abs/2603.27277) | Structural indexing is commoditised; the value is in *what we do with it* for a human. |
| Lacy (2026): step-by-step code tours anchored to real lines were the most valued onboarding aid; expert-reviewed tours scored **83% vs 57%** on comprehension quizzes for AI-only tours — while learners *rated* the smooth AI-only tours almost as well. | [arXiv 2603.25391](https://arxiv.org/html/2603.25391) | Ship tours; keep a human (or the evidence engine) in the loop; **measure comprehension, don't trust satisfaction**. |
| Anthropic RCT (Jan 2026): developers using AI assistance scored **17% lower** on comprehension; those who kept mastery used AI to *build understanding* (follow-up questions, explanations, conceptual inquiry). | [Anthropic research](https://www.anthropic.com/research/AI-assistance-coding-skills) | The tutor must make the learner predict, answer and explain back — not just read. |
| "Comprehension debt": AI-written code enters systems faster than anyone understands it. | [O'Reilly Radar](https://www.oreilly.com/radar/?p=18525), [arXiv 2607.10856](https://arxiv.org/pdf/2607.10856) | New audience: people who vibe-coded an app and now must own it. |
| Unblocked: the "why" lives in PR reviews, commit history and discussions; expertise maps from git history. | [Unblocked](https://getunblocked.com/use-cases/legacy-code/) | Answer "why is it like this" from git (`git log -L`, linked PRs, blame) — locally, no SaaS. |
| Aider repo map: PageRank over the definition/reference graph picks the files that matter. | [Aider repo map analysis](https://github.com/NousResearch/hermes-agent/issues/535) | Rank files by centrality, not by import count; down-weight examples and tests. |
| PRIMM (Predict–Run–Investigate–Modify–Make), self-explanation and worked examples improve code comprehension. | [PRIMM](https://static.raspberrypi.org/files/curriculum/quickreads/11-Pedagogy_Summary_PRIMM_V4_2023.pdf), [self-explanation study](https://ceur-ws.org/Vol-3051/CSEDM_13.pdf) | "Predict before reveal" checkpoints and Parsons-style ordering questions. |
| Hotspots (change frequency × size) show where the team works and where bugs concentrate. | [CodeScene docs](https://docs.enterprise.codescene.io/versions/2.0.0/guides/technical/hotspots.html) | Tell newcomers which files matter *in practice*, and which have a single owner. |

## 2. Gaps found in v0.3.1 (tested on express, flask, MERN fixture)

1. **Too much effort to start.** The empty invocation dumped a long overview; the "learning path" put
   `examples/content-negotiation/index.js` ahead of `lib/application.js` on Express (hub counting, no ranking).
2. **No picture in chat.** Diagrams existed only inside the HTML report.
3. **No "why".** History was mentioned (`git log -L`) but never mined.
4. **No learning loop.** Checkpoints were free-text; nothing tracked what the learner knew; no practice mode.
5. **No editor-native walkthrough.** Nothing a team could keep in `.tours/`.
6. **Enterprise languages missing.** Go and Java were inventory-only — the original goal was enterprise codebases.
7. **Report landed on a data page**, not on "what do I read first".
8. Small bugs: project identity taken from a nested example manifest (Flask showed "flask-example-celery");
   JVM package folders like `org/springframework/samples/...` were treated as "examples".

## 3. Shipped in v0.4.0

| Feature | Command | Why it lowers effort |
|---|---|---|
| **Project on one screen** | `ct brief` | Purpose (cited), how to run (install/dev/test, ports, env names — never executed), layer model, read-first files with reasons, features grouped by resource, the first request to trace, domain words, hotspots, suggested next questions. Scans automatically on first use. |
| **Importance ranking + teachable order** | `ct rank` | Weighted PageRank over imports + resolved calls; examples/docs/tests down-weighted. Reading order is top-down: entry → front door (route files) → what it uses, callers before callees; libraries start at their public API (`__init__.py`, `index.js`). Express: `index.js → lib/express.js → application → response → request → utils`. |
| **Mermaid diagrams for chat/PRs** | `ct diagram architecture`, `ct diagram flow <target>` | System map (client → layered modules → databases; dotted = HTTP, thick = data access) or, for single-package projects, the core-file graph. Flows become sequence diagrams with guards as `alt` blocks and ✓/✗ outcomes. All outputs validated by rendering with Mermaid 11. |
| **"Why is it like this?"** | `ct why <symbol | file:START-END | file>` | `git log -L` for exactly those lines, commit messages, linked PR/issue numbers and GitHub URLs, current line owners; labelled `history-observed`; shallow clones flagged. |
| **Hotspots & ownership** | `ct hotspots` | Commits × size (Tornhill), bot authors and merges excluded, single-owner files flagged. |
| **Practice with fact-checked answers** | `ct quiz`, `ct quiz check` | Five question types generated from parsed facts — *predict* (PRIMM), *where*, *handler*, *caller*, *order* (Parsons-style). Every answer key has file:line evidence; one question at a time. |
| **Learner model** | `ct progress` | Leitner spaced repetition per file/flow, weak topics, due reviews, "core files studied x/10", suggested next topic. |
| **Code tours** | `ct tour onboarding`, `ct tour flow <target>`, `ct tour validate` | CodeTour `.tour` files (VS Code/Cursor), anchors hash-checked for staleness, agent narration via `--notes`. Also playable inside the report. |
| **Report: Start here + Practice & tours** | `ct report` | Lands on the one-screen brief; new tab plays tours step by step with synced code and runs the quiz with instant evidence. Hindi/Hinglish strings included. |
| **Go and Java** | automatic | Tree-sitter extractors: symbols, imports, calls with *declared receiver types* (struct fields, params, Java fields/locals → `userService.register()` resolves to `UserService.register`), interface calls labelled `structurally-inferred`, Java overloads kept apart by arity, routes for Gin/Echo/Chi/Fiber/net/http (incl. groups and register functions that receive a router) and Spring MVC/JAX-RS (class + method mappings), Go error-return and HTTP-status outcomes, `os.Getenv`/`System.getenv`/`@Value` env names, same-package (Go) and mirrored-path (Maven) test links, Maven/Gradle/go.mod stack detection and run commands. |
| **SKILL.md rewritten around effort** | — | One answer skeleton (TL;DR → picture → 3–6 cited steps → gaps → your turn), first-contact playbook, PRIMM checkpoints, practice loop, comprehension-debt mode, "why" routing. |
| Fixes | — | Root manifest wins over nested examples; JVM package folders not treated as examples; Express/Flask/petclinic read-first lists corrected. |

## 4. Next (ranked by learner impact ÷ effort)

1. **MCP server** (`ct mcp`) exposing brief/search/trace/why/quiz to Cursor, Windsurf, Copilot and any MCP client.
2. **Interface → implementation hints**: when a call lands on an interface method (Go `UserStore.Exists`, Spring
   repositories), list the concrete implementations in the repo (Go method sets, Java `implements`).
3. **Domain view**: group routes, models and services into business capabilities ("Ordering", "Billing") from
   names + data access, each with its flows — the feature that most separates Understand-Anything from graph tools.
4. **Learner study** (protocol in `VALIDATION.md`): Lacy shows satisfaction ≠ learning; measure quiz scores,
   time-to-locate and change correctness with and without the tutor.
5. **C#/.NET and Kotlin** extractors (ASP.NET controllers, Ktor/Spring Kotlin), then Rust/Ruby/PHP.
6. **Runtime capture for HTTP servers** (record one real request end to end with approval) so flows can be
   `runtime-observed`, not only static.
7. **Before/after simulation in a temporary git worktree** for change intelligence.
8. **Voice-/chat-to-tour**: turn a senior engineer's explanation in chat into a validated tour (Lacy's expert path).
9. **PR mode**: a tour + quiz for a pull request, so reviewers understand the change before approving it.
10. **SCIP import** for compiler-precise references on very large repos.
