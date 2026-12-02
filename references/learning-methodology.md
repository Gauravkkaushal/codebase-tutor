# Learning methodology (Mode B)

Developers who delegate understanding to an AI tend to retain less than those who ask follow-ups and explain back.
So: explain in layers, keep the developer doing some of the thinking, and leave them with a path.

## Explanation framework (for every important explanation)

1. **Purpose** – what problem this code solves, in one sentence.
2. **Context** – where it sits (module, layer, who triggers it).
3. **What it does** – step by step, citing lines.
4. **Why it exists** – design reason; if you infer it, label it; check `git log -L <start>,<end>:<file>` for history.
5. **Inputs** – parameters, request fields, config, env var names.
6. **Outputs** – return values, responses, side effects (DB writes, events, files).
7. **Dependencies** – imports, callees, external packages.
8. **Related concepts** – define unfamiliar terms once (middleware, ORM, JWT, decorator…).
9. **Source evidence** – `ct evidence` excerpts with highlighted lines.
10. **Connections** – called by / calls / depends on / affects, across files.
11. **Edge cases** – branch conditions, error paths, empty/invalid input, concurrency, security.
12. **Next learning step** – one concrete thing to read, run or try.

## Levels

| Level | Shape |
|---|---|
| Beginner | Prerequisites → analogy (only if it helps) → 3–5 small steps with excerpts → checkpoint. Avoid more than one new term per paragraph. |
| Developer | Interfaces and data flow first, then the key excerpt, conventions, patterns, trade-offs. |
| Deep dive | Internals, edge cases, performance, security, failure modes, history, alternatives considered. |
| Contribution | Context table, invariants that must hold, tests to run, conventions to follow, risks. |

Default to the user's level; offer the next level instead of dumping it.

## Checkpoints

Offer one after each concept (more for beginners). Types:
- **Prediction**: "If `user` is null at line 64, what does the browser receive?"
- **Location**: "Which file would you open to change the token lifetime?"
- **Explain-back**: "In two sentences, how does a request reach `login()`?"
Give the answer with citations after they try. Correct precisely and kindly. Store good checkpoints in the explanation
JSON (`checkpoints`, optionally with `choices` + `correct` index) so they appear in the report's Learning Center.

## Predict before reveal (PRIMM)

Predict → Run → Investigate → Modify → Make. Before showing the last step of a flow, ask for a prediction ("when
`!user` is true, what does the client get?"), then confirm with the cited line. For running code, *Run* means an
approved `ct tests run --yes`; *Investigate* is `ct trace` + `ct evidence`; *Modify* is the contribution workflow.

## Practice and spaced repetition (`ct quiz`, `ct progress`)

Learners rate smooth AI explanations highly even when they learn less (Lacy, 2026: 83% vs 57% quiz scores for
expert-reviewed vs AI-only tours); developers who keep mastery use AI to *build* comprehension (Anthropic, 2026).
So test, don't just tell:

- After 2–3 concepts, or when asked: `ct quiz --n 5 [--topic <file|folder|route>]`. Ask one question at a time,
  never show the answer first, grade with `ct quiz check`, explain the cited lines on a miss.
- Question kinds: *predict* (guard → outcome), *where* (which file registers a route), *handler*, *caller*,
  *order* (put the real call sequence in order — a Parsons-style task).
- `ct progress` keeps Leitner boxes per file/flow (review after 0/1/3/7/21 days). Start returning sessions with
  what is due or weak. Record explanations you gave with `ct progress record <file> explained`.

## Learning path

`ct brief` → `read_first` is the default order: entry point → the front door (files that declare routes) → what
they use, callers before callees; libraries start at their public API. Each file carries the reasons it matters
(`ct rank` for the full list). `ct tour onboarding` turns the same path into a CodeTour walkthrough. Adapt it to
the user's goal; a task-driven path beats a generic tour.

## Multilingual teaching

- Hindi: Devanagari, natural sentences, common English technical words allowed (e.g. "फ़ंक्शन", "रिक्वेस्ट").
- Hinglish: Roman script, conversational, English technical terms kept ("ye middleware `next()` call karta hai").
- Never translate code, identifiers, file paths, commands, line numbers, error messages quoted from code.
- Keep technical meaning exact; if a term has no good translation, keep the English term and explain it once.
