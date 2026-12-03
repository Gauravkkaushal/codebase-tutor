"""Retrieval practice and a learner model.

Why: learners rate smooth AI explanations highly even when they learn less (Lacy 2026); in Anthropic's 2026 RCT the
developers who kept mastery were the ones who used AI to *build comprehension* (asked, predicted, explained back).
So the tutor checks understanding with questions generated from facts — every answer key is a parsed fact with
file:line evidence, never an LLM guess — and keeps per-topic progress with Leitner spaced repetition.

Question types: where (which file registers a route / defines a symbol), handler (which function handles a route),
caller (who calls X), predict (PRIMM: what happens when a guard is true), order (Parsons-style: order the steps of a
real flow).
"""
from __future__ import annotations

import hashlib
import json
import random
import time
from pathlib import Path

from .config import data_dir
from .graph import _tier

BOX_DAYS = {1: 0, 2: 1, 3: 3, 4: 7, 5: 21}


def _ldir(root: Path) -> Path:
    d = data_dir(root) / "learning"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _mcq(rng, correct: str, pool: list, k: int = 4) -> tuple[list, int] | None:
    others = [p for p in dict.fromkeys(pool) if p != correct]
    if len(others) < 2:
        return None
    rng.shuffle(others)
    choices = others[: k - 1] + [correct]
    rng.shuffle(choices)
    return choices, choices.index(correct)


def _core_routes(store):
    rows = store.q("SELECT r.id, r.file, r.line, r.method, COALESCE(r.full_path, r.path) p, r.handler_ids FROM routes r "
                   "JOIN files f ON f.path=r.file WHERE r.kind='route' AND f.role='source' ORDER BY r.file, r.line")
    core = [r for r in rows if _tier(r["file"], "source") == 0]
    return core or rows


def generate(store, root: Path, n: int = 6, topic: str | None = None, seed: str | None = None) -> dict:
    from .flows import trace
    root = Path(root)
    rng = random.Random(seed or (store.get_meta("last_snapshot") or "") + str(int(time.time() // 86400)))
    qs = []
    routes = _core_routes(store)
    if topic:
        routes = [r for r in routes if topic in r["file"] or topic in (r["p"] or "")] or routes
    route_files = [r["file"] for r in routes]
    src_files = [r[0] for r in store.q("SELECT path FROM files WHERE role='source' AND lang IN ('python','javascript','typescript','tsx','go','java')")]

    buckets = {}

    def add(q):
        buckets.setdefault(q["type"], []).append(q)

    # where: which file registers route
    for r in rng.sample(routes, min(len(routes), 2)):
        m = _mcq(rng, r["file"], route_files + src_files)
        if m:
            add({"type": "where", "topic": r["file"], "prompt": f"Which file registers `{r['method']} {r['p']}`?",
                 "choices": m[0], "answer": m[1], "evidence": [{"file": r["file"], "lines": str(r["line"])}],
                 "explain": f"`{r['file']}:{r['line']}` registers it."})
    # handler
    handlers = []
    for r in routes:
        ids = [i for i in json.loads(r["handler_ids"] or "[]") if i]
        if ids:
            s = store.one("SELECT id, qualname, file, start_line FROM symbols WHERE id=?", (ids[-1],))
            if s:
                handlers.append((r, s))
    names_pool = [s["qualname"] for _, s in handlers] + [x[0] for x in store.q(
        "SELECT qualname FROM symbols WHERE kind IN ('function','method') AND file IN (SELECT path FROM files WHERE role='source') LIMIT 400")]
    for r, s in rng.sample(handlers, min(len(handlers), 1)):
        m = _mcq(rng, s["qualname"], names_pool)
        if m:
            add({"type": "handler", "topic": s["file"], "prompt": f"Which function finally handles `{r['method']} {r['p']}`?",
                 "choices": m[0], "answer": m[1],
                 "evidence": [{"file": r["file"], "lines": str(r["line"])}, {"file": s["file"], "lines": str(s["start_line"])}],
                 "explain": f"The route at `{r['file']}:{r['line']}` dispatches to `{s['qualname']}` (`{s['file']}:{s['start_line']}`)."})
    # caller
    cand = store.q("SELECT t.id, t.qualname, t.file, t.start_line, COUNT(DISTINCT c.caller) k FROM calls c JOIN symbols t ON t.id=c.resolved_id "
                   "JOIN files f ON f.path=t.file WHERE c.resolution='verified-source' AND f.role='source' AND c.caller IS NOT NULL "
                   "AND c.caller != '' AND c.file IN (SELECT path FROM files WHERE role='source') GROUP BY t.id HAVING k BETWEEN 1 AND 2 LIMIT 200")
    cand = [c for c in cand if not topic or topic in c["file"]] or cand
    for t in rng.sample(cand, min(len(cand), 2)):
        callers = store.q("SELECT DISTINCT c.caller, c.file, c.line FROM calls c JOIN files f ON f.path=c.file "
                          "WHERE c.resolved_id=? AND f.role='source' ORDER BY c.file, c.line", (t["id"],))
        if not callers:
            continue
        right = callers[0]
        real = {c["caller"] for c in callers} | {t["qualname"]}
        m = _mcq(rng, right["caller"], [x for x in names_pool if x not in real])
        if m:
            add({"type": "caller", "topic": t["file"], "prompt": f"Which function calls `{t['qualname']}` (`{t['file']}:{t['start_line']}`)?",
                 "choices": m[0], "answer": m[1], "evidence": [{"file": right["file"], "lines": str(right["line"])}],
                 "explain": f"`{right['caller']}` calls it at `{right['file']}:{right['line']}`."})
    # predict + order from a real flow
    target = None
    if handlers:
        r, _ = max(handlers, key=lambda h: store.one("SELECT COUNT(*) FROM control WHERE file=? AND symbol=?",
                                                     (h[1]["file"], h[1]["qualname"]))[0])
        target = f"{r['method']} {r['p']}"
    if target:
        flow = trace(store, root, target, depth=3, save=False)
        # only guards whose exit sits right inside them (`if (!user) return 401`): a catch block or an exit far below the
        # guard is not what "when X is true" leads to, and would teach the wrong thing
        outs = [o for o in flow.get("outcomes", []) if o.get("nearest_guards") and o.get("kind") in
                ("return", "throw", "raise", "respond", "next-error") and o.get("outcome") != "neutral" and
                0 < o["line"] - o["nearest_guards"][-1]["line"] <= 3 and
                not o["nearest_guards"][-1]["text"].startswith("else")]
        exits = list(dict.fromkeys(o["text"] for o in flow.get("outcomes", [])))
        for o in outs[:2]:
            g = o["nearest_guards"][-1]
            m = _mcq(rng, o["text"], exits)
            if m:
                add({"type": "predict", "topic": o["file"], "flow": target,
                     "prompt": f"In `{o['symbol']}`, predict: when `{g['text'].replace('if ', '', 1)}` is true, what happens next?",
                     "choices": m[0], "answer": m[1],
                     "evidence": [{"file": o["file"], "lines": f"{g['line']}-{o['line']}"}],
                     "explain": f"The guard at `{o['file']}:{g['line']}` leads to `{o['text']}` at line {o['line']} ({o['outcome']}). "
                                "Static reading — confirm with a test run if it matters."})
        enters = [st for st in flow.get("steps", []) if st["kind"] == "enter"]
        uniq = list(dict.fromkeys(st["symbol"] for st in enters))
        if 3 <= len(uniq) <= 7:
            shuffled = uniq[:]
            while shuffled == uniq:
                rng.shuffle(shuffled)
            add({"type": "order", "topic": enters[0]["file"], "flow": target,
                 "prompt": f"Put these functions in the order they run for `{target}`:",
                 "choices": shuffled, "answer": [shuffled.index(u) for u in uniq],
                 "evidence": [{"file": st["file"], "lines": str(st["line"])} for st in enters[:6]],
                 "explain": " → ".join(f"`{u}`" for u in uniq) + " (static trace)."})
    # round-robin over question types so a short quiz still mixes locating, reasoning and predicting
    pref = ["predict", "where", "handler", "order", "caller"]
    while any(buckets.values()) and len(qs) < n:
        for t in pref:
            if buckets.get(t) and len(qs) < n:
                q = buckets[t].pop(0)
                q["id"] = f"q{len(qs) + 1}"
                qs.append(q)
    for q in qs:
        q["verification"] = "verified-source" if q["type"] in ("where", "handler", "caller") else "structurally-inferred"
    qid = "quiz-" + hashlib.sha1(json.dumps([q["prompt"] for q in qs]).encode()).hexdigest()[:8]
    note = None if qs else ("Not enough parsed facts to build questions yet: the quiz needs routes, resolved calls or "
                            "traced flows in Python, JavaScript/TypeScript, Go or Java code.")
    quiz = {"id": qid, "created_at": time.time(), "topic": topic, "questions": qs, "note": note,
            "how_to_use": "Ask one question at a time; do not reveal `answer`/`explain` until the learner replies. "
                          "Then run `ct quiz check <quiz-id> <q-id> <choice-index or comma list>`."}
    (_ldir(root) / f"{qid}.json").write_text(json.dumps(quiz, indent=1, ensure_ascii=False), encoding="utf-8")
    return quiz


def _load_progress(root: Path) -> dict:
    p = _ldir(root) / "progress.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            pass
    return {"topics": {}, "events": []}


def _save_progress(root: Path, prog: dict):
    prog["events"] = prog["events"][-500:]
    (_ldir(root) / "progress.json").write_text(json.dumps(prog, indent=1, ensure_ascii=False), encoding="utf-8")


def record(root: Path, topic: str, event: str, detail: str = "") -> dict:
    """event: explained | studied | correct | wrong. Correct answers move a topic up a Leitner box, wrong ones reset it."""
    prog = _load_progress(root)
    t = prog["topics"].setdefault(topic, {"box": 1, "correct": 0, "wrong": 0, "explained": 0, "last": 0})
    now = time.time()
    if event == "correct":
        t["correct"] += 1
        t["box"] = min(5, t["box"] + 1)
    elif event == "wrong":
        t["wrong"] += 1
        t["box"] = 1
    else:
        t["explained"] += 1
    t["last"] = now
    t["due"] = now + BOX_DAYS[t["box"]] * 86400
    prog["events"].append({"t": now, "topic": topic, "event": event, "detail": detail[:200]})
    _save_progress(root, prog)
    return {"topic": topic, **t}


def check(root: Path, quiz_id: str, qid: str, answer: str) -> dict:
    p = _ldir(root) / f"{quiz_id}.json"
    if not p.exists():
        return {"error": f"unknown quiz '{quiz_id}'"}
    quiz = json.loads(p.read_text(encoding="utf-8"))
    q = next((x for x in quiz["questions"] if x["id"] == qid), None)
    if not q:
        return {"error": f"unknown question '{qid}'"}
    if isinstance(q["answer"], list):
        given = [int(x) for x in answer.replace(" ", "").split(",") if x.strip().lstrip("-").isdigit()]
        ok = given == q["answer"]
    else:
        ok = answer.strip().isdigit() and int(answer) == q["answer"]
    t = record(root, q["topic"], "correct" if ok else "wrong", f"{quiz_id}/{qid}")
    return {"correct": ok, "answer": q["answer"], "explain": q["explain"], "evidence": q["evidence"],
            "topic": q["topic"], "box": t["box"], "next_review_in_days": BOX_DAYS[t["box"]]}


def progress(store, root: Path) -> dict:
    from .rank import rank_files
    prog = _load_progress(root)
    core = [r["file"] for r in rank_files(store, limit=10)]
    topics = prog["topics"]
    touched = {k for k, v in topics.items() if v["correct"] or v["explained"]}
    now = time.time()
    due = sorted((k for k, v in topics.items() if v.get("due", 0) <= now), key=lambda k: topics[k]["box"])
    weak = sorted((k for k, v in topics.items() if v["wrong"] > v["correct"]), key=lambda k: -topics[k]["wrong"])
    unseen = [f for f in core if f not in touched]
    mastered = [k for k, v in topics.items() if v["box"] >= 4]
    return {"core_files_studied": f"{sum(1 for f in core if f in touched)}/{len(core)}",
            "mastered_topics": mastered, "weak_topics": weak[:5], "due_for_review": due[:5],
            "suggested_next": (weak[:1] or due[:1] or unseen[:1] or [None])[0],
            "unseen_core_files": unseen[:5], "answers": {"correct": sum(v["correct"] for v in topics.values()),
                                                         "wrong": sum(v["wrong"] for v in topics.values())},
            "method": "Leitner boxes 1-5 (review after 0/1/3/7/21 days); topics are files or flows."}


def format_quiz(quiz: dict, reveal: bool = False) -> str:
    if not quiz["questions"]:
        return quiz.get("note") or "No questions."
    out = [f"Quiz {quiz['id']} — {len(quiz['questions'])} question(s)"]
    for q in quiz["questions"]:
        out.append(f"\n{q['id']} [{q['type']}] {q['prompt']}")
        for i, c in enumerate(q["choices"]):
            out.append(f"   {i}) {c}")
        if reveal:
            out.append(f"   answer: {q['answer']} — {q['explain']}")
    if not reveal:
        out.append("\n(answers hidden; check with `ct quiz check <quiz-id> <q-id> <answer>`)")
    return "\n".join(out)
