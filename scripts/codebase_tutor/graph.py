"""Queries over the knowledge store: symbols, callers/callees, dependencies, module graph, cycles."""
from __future__ import annotations

import json
import posixpath
import re
from collections import defaultdict

from .store import row_dict


def sym_row(store, sid: int) -> dict | None:
    return row_dict(store.one("SELECT * FROM symbols WHERE id=?", (sid,)))


def find_symbols(store, query: str, limit: int = 30) -> list:
    """Resolve a user-supplied target: id, qualname, name, 'file:line', or substring."""
    q = query.strip()
    if q.isdigit():
        r = sym_row(store, int(q))
        return [r] if r else []
    m = re.match(r"^(.+?):(\d+)$", q)
    if m:
        rows = store.q("SELECT * FROM symbols WHERE file=? AND start_line<=? AND end_line>=? ORDER BY (end_line-start_line)",
                       (m.group(1), int(m.group(2)), int(m.group(2))))
        return [row_dict(r) for r in rows[:1]]
    if "#" in q:
        f, _, name = q.partition("#")
        rows = store.q("SELECT * FROM symbols WHERE file=? AND (qualname=? OR name=?)", (f, name, name))
        return [row_dict(r) for r in rows]
    exact = store.q("SELECT * FROM symbols WHERE qualname=? OR name=? ORDER BY kind='handler', file LIMIT ?", (q, q, limit))
    if exact:
        return [row_dict(r) for r in exact]
    like = store.q("SELECT * FROM symbols WHERE qualname LIKE ? OR name LIKE ? ORDER BY length(qualname) LIMIT ?",
                   (f"%{q}%", f"%{q}%", limit))
    return [row_dict(r) for r in like]


HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "ALL", "USE"}
# Question words that carry no meaning for a code search (English + Hindi/Hinglish in Roman script).
STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "from", "by", "with", "at", "as", "is", "are", "was",
    "be", "it", "its", "this", "that", "these", "those", "what", "which", "who", "whom", "where", "when", "why", "how",
    "does", "do", "did", "done", "can", "could", "should", "would", "will", "i", "me", "my", "we", "our", "you", "your",
    "here", "there", "work", "works", "working", "handle", "handles", "handled", "happen", "happens", "used", "use",
    "uses", "using", "show", "find", "explain", "tell", "about", "code", "file", "files", "function", "functions",
    "repo", "repository", "please", "kaise", "kaisa", "kya", "kahan", "kaha", "kab", "kyu", "kyun", "kyon", "hai",
    "hain", "ho", "hota", "hoti", "hote", "karta", "karti", "karte", "krta", "krti", "kaam", "ka", "ki", "ke", "ko",
    "se", "me", "mein", "par", "pe", "aur", "ya", "yeh", "ye", "woh", "wo", "is", "us", "isme", "samjhao", "batao",
}
_SPLIT = re.compile(r"[\s,;:?!\"'`()\[\]{}<>]+")
_CANDIDATES_PER_TERM = 2000


def _like(term: str) -> str:
    """LIKE pattern for a literal substring ('_' and '%' are wildcards in SQL, so escape them)."""
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _stem(term: str) -> str:
    """Very light suffix stripping so 'redaction' finds redact_line and 'tokens' finds token.js."""
    t = term.strip("/").lower()
    for suf in ("ation", "ies", "ing", "ion", "ed", "es", "er", "s", "y"):
        if t.endswith(suf) and len(t) - len(suf) >= 4:
            return t[: -len(suf)]
    return t


_SECONDARY_DIRS = {"example", "examples", "docs", "doc", "docs_src", "sample", "samples", "demo", "demos", "benchmark",
                   "benchmarks", "bench", "playground", "fixtures", "fixture", "e2e",
                   "runtime-tests", "integration-tests"}


def _tier(path: str, role: str | None) -> int:
    """0 = the project's own code, 1 = examples/docs/benchmarks/tooling, 2 = tests: core code is what people ask about."""
    if role == "test":
        return 2
    low = path.lower()
    m = re.search(r"(^|/)src/main/(java|kotlin|scala)/", low)
    if m:  # JVM package folders (org/springframework/samples/...) are names, not "examples" folders
        low = low[: m.start()] + "/"
    parts = low.split("/")[:-1]
    return 1 if any(p in _SECONDARY_DIRS for p in parts) else 0


def _tokens(s: str) -> set:
    """Identifier parts: 'res.sendFile /user/:id app_listen' -> {res, send, file, user, id, app, listen}."""
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s)
    return {t for t in re.split(r"[^A-Za-z0-9]+", spaced.lower()) if t}


def _compact(s: str) -> str:
    return re.sub(r"[\s_\-./]+", "", s).lower()


def search_terms(query: str) -> tuple[list, set]:
    """Split a free-text query into meaningful terms and HTTP methods.

    "how does POST /login work?" -> (["/login"], {"POST"}); "install skill" -> (["install", "skill"], set()).
    """
    raw = [t for t in _SPLIT.split(query.strip()) if t]
    # an HTTP method only when written like one: `POST /login`, `GET users` — or lower case right before a path,
    # so "how do I use cors" or "get user" are not turned into method filters
    method_idx = {i for i, t in enumerate(raw) if len(raw) > 1 and t.isalpha() and t.upper() in HTTP_METHODS and
                  (t.isupper() or (i + 1 < len(raw) and raw[i + 1].startswith("/")))}
    methods = {raw[i].upper() for i in method_idx}
    terms, seen = [], set()
    for i, t in enumerate(raw):
        t = t.strip(".")
        low = t.lower()
        if not t or low in seen or i in method_idx or low in STOPWORDS or len(t.strip("/")) < 2:
            continue
        seen.add(low)
        terms.append(t)
    if not terms:  # only stop words: search for what was typed rather than nothing
        terms = [t for t in raw if len(t) >= 2][:8] or ([query.strip()] if query.strip() else [])
    return terms[:8], methods


def search(store, query: str, limit: int = 40) -> dict:
    """Free-text search over symbols, file paths and routes.

    Every meaningful word is matched separately (case-insensitive substring); results are ranked by how many words
    they match, with exact-name and whole-phrase matches first. A one-word query behaves like a substring search.
    """
    query = " ".join(query.split())
    terms, methods = search_terms(query)
    empty = {"query": query, "terms": terms, "methods": sorted(methods), "symbols": [], "files": [], "routes": []}
    if not terms:
        return empty
    bare = [_stem(t) for t in terms]
    phrase, cphrase = query.lower(), _compact(query)
    multi = len(terms) > 1

    def word_hits(*fields) -> list:
        raw_text = " ".join(f or "" for f in fields)
        text = raw_text.lower()
        tokens = None
        hits = []
        for t, b in zip(terms, bare):
            if not b or b not in text:
                continue
            if len(b) <= 3 and b.isalnum():  # short words ('id', 'res', 'app') must be a whole identifier part, not '/restricted'
                if tokens is None:
                    tokens = _tokens(raw_text)
                if b not in tokens:
                    continue
            hits.append(t)
        return hits

    # Symbols ------------------------------------------------------------------------------------------------
    cand = {}
    for b in bare + ([cphrase] if multi and len(cphrase) >= 3 else []):
        for r in store.q(
                "SELECT s.id, s.file, s.name, s.qualname, s.kind, s.start_line, s.end_line, s.exported, f.role "
                "FROM symbols s JOIN files f ON f.path=s.file "
                "WHERE s.qualname LIKE ? ESCAPE '\\' OR s.name LIKE ? ESCAPE '\\' OR s.file LIKE ? ESCAPE '\\' "
                "ORDER BY f.role='test', s.name LIKE ? ESCAPE '\\' DESC, length(s.qualname) LIMIT ?",
                (_like(b), _like(b), _like(b), _like(b), _CANDIDATES_PER_TERM)):
            cand[r["id"]] = row_dict(r)
    syms = []
    for s in cand.values():
        in_name = word_hits(s["name"], s["qualname"])
        in_path = [t for t in word_hits(s["file"]) if t not in in_name]
        compact_hit = multi and cphrase and cphrase in _compact(s["qualname"])
        if not in_name and not compact_hit:
            continue                                   # a symbol must match by name, not only by its file path
        score = 10 * len(in_name) + 6 * len(in_path) - 5 * _tier(s["file"], s["role"])  # examples/docs a bit lower
        if s["name"] == query or s["qualname"] == query:
            score += 100
        elif s["name"].lower() == phrase or s["qualname"].lower() == phrase:
            score += 80
        if compact_hit:
            score += 40
        s["score"] = score
        s["matched"] = in_name + in_path
        syms.append(s)
    # tests go after the project's own code (use `ct tests-for` to find them); within each group, best match first
    syms.sort(key=lambda s: (s["role"] == "test", -s["score"], _tier(s["file"], s["role"]), len(s["qualname"]),
                             s["file"], s["start_line"]))

    # Files --------------------------------------------------------------------------------------------------
    fcand = {}
    for b in bare + ([cphrase] if multi and len(cphrase) >= 3 else []):
        for r in store.q("SELECT path, role FROM files WHERE path LIKE ? ESCAPE '\\' ORDER BY role='test', length(path) LIMIT ?",
                         (_like(b), _CANDIDATES_PER_TERM)):
            fcand[r["path"]] = r["role"]
    franked = []
    for path, role in fcand.items():
        hits = word_hits(path)
        compact_hit = multi and cphrase and cphrase in _compact(path)
        if not hits and not compact_hit:
            continue
        franked.append((role == "test", -(10 * len(hits) + (40 if compact_hit else 0) - 5 * _tier(path, role)),
                        _tier(path, role), len(path), path))
    files = [p for *_, p in sorted(franked)]

    # Routes -------------------------------------------------------------------------------------------------
    routes = []
    for r in store.q("SELECT r.id, r.file, r.line, r.method, r.path, r.full_path, r.kind, r.handlers, f.role "
                     "FROM routes r JOIN files f ON f.path=r.file"):
        d = row_dict(r)
        if methods and (d["method"] or "").upper() not in methods:
            continue
        in_path = word_hits(d["full_path"], d["path"])
        in_handler = [t for t in word_hits(d["handlers"]) if t not in in_path]
        # a route must match by URL, or by handler name for most of the words (not one word inside `express.json()`)
        if not in_path and (not in_handler or 2 * len(in_handler) < len(terms) or (multi and len(in_handler) < 2)):
            continue
        segs = [x for x in (d["full_path"] or "").lower().split("/") if x]
        d["score"] = 10 * len(in_path) + 4 * len(in_handler) + sum(
            (20 if t.lower() in (d["full_path"] or "").lower() else 0) + (5 if t.strip("/").lower() in segs else 0)
            for t in terms if t.startswith("/"))
        d["matched"] = in_path + in_handler
        d.pop("handlers", None)
        routes.append(d)
    routes.sort(key=lambda d: (_tier(d["file"], d["role"]), -d["score"], d["kind"] != "route", d["file"], d["line"]))

    empty.update(symbols=syms[:limit], files=files[:limit], routes=routes[:limit])
    return empty


def format_search(res: dict) -> str:
    out = [f"Search: {res['query']}" + (f"  (terms: {', '.join(res['terms'])}" +
                                         (f"; methods: {', '.join(res['methods'])}" if res["methods"] else "") + ")")]
    if not (res["symbols"] or res["files"] or res["routes"]):
        out.append("  no matches — try fewer or different words, `ct routes`, or `ct overview`")
        return "\n".join(out)
    routes = ["Routes:"] + [f"  {r['method']} {r['full_path']}  — {r['file']}:{r['line']}"
                            + ("  [test]" if r.get("role") == "test" else "") for r in res["routes"]]
    syms = ["Symbols:"] + [f"  {s['qualname']} ({s['kind']})  — {s['file']}:{s['start_line']}-{s['end_line']}"
                           + ("  [test]" if s["role"] == "test" else "") for s in res["symbols"]]
    route_query = bool(res["methods"]) or any(t.startswith("/") for t in res["terms"])
    sections = [routes, syms] if route_query else [syms, routes]
    for sec in sections:
        if len(sec) > 1:
            out += sec
    if res["files"]:
        out.append("Files:")
        out += [f"  {f}" for f in res["files"]]
    return "\n".join(out)


def callers(store, sid: int) -> list:
    rows = store.q("SELECT c.file, c.line, c.caller, c.expr, c.resolution FROM calls c WHERE c.resolved_id=? ORDER BY c.file, c.line", (sid,))
    out = []
    for r in rows:
        d = row_dict(r)
        caller_sym = store.one("SELECT id, kind FROM symbols WHERE file=? AND qualname=?", (r["file"], r["caller"])) if r["caller"] else None
        d["caller_id"] = caller_sym["id"] if caller_sym else None
        out.append(d)
    return out


def callees(store, sid: int) -> list:
    s = sym_row(store, sid)
    if not s:
        return []
    rows = store.q("SELECT line, expr, name, resolved_id, resolution, external FROM calls WHERE file=? AND caller=? ORDER BY line",
                   (s["file"], s["qualname"]))
    out = []
    for r in rows:
        d = row_dict(r)
        if r["resolved_id"]:
            t = sym_row(store, r["resolved_id"])
            d["target"] = {"id": t["id"], "file": t["file"], "qualname": t["qualname"], "line": t["start_line"]} if t else None
        out.append(d)
    return out


def imports_of(store, path: str) -> list:
    return [row_dict(r) for r in store.q("SELECT line, module, names, resolved, external, kind FROM imports WHERE file=? ORDER BY line", (path,))]


def importers_of(store, path: str) -> list:
    return [row_dict(r) for r in store.q("SELECT file, line, module FROM imports WHERE resolved=? ORDER BY file", (path,))]


def tests_for(store, root, sid: int | None = None, path: str | None = None, limit: int = 25) -> list:
    """Rank test files related to a symbol or file. Signals are explicit so the agent can explain the ranking."""
    from pathlib import Path
    s = sym_row(store, sid) if sid else None
    target_file = s["file"] if s else path
    scores = defaultdict(lambda: {"score": 0, "signals": []})
    for r in store.q("SELECT test_file, via, confidence FROM test_links WHERE target_file=?", (target_file,)):
        w = 3 if r["via"] == "import" else 1
        scores[r["test_file"]]["score"] += w
        scores[r["test_file"]]["signals"].append(f"{r['via']} of {target_file}")
    if s:
        name = s["name"]
        pat = re.compile(r"\b" + re.escape(name) + r"\b")
        for r in store.q("SELECT path FROM files WHERE role='test' AND lang IN ('python','javascript','typescript','tsx','go','java')"):
            tf = r["path"]
            base = posixpath.basename(tf).lower()
            if name.lower() in base and len(name) > 2:
                scores[tf]["score"] += 4
                scores[tf]["signals"].append(f"file name mentions '{name}'")
            try:
                text = (Path(root) / tf).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            hits = len(pat.findall(text))
            if hits and len(name) > 2:
                scores[tf]["score"] += min(3, hits)
                scores[tf]["signals"].append(f"mentions '{name}' {hits}x")
        for r in store.q("SELECT c.file, MIN(c.resolution) AS res, COUNT(*) AS n FROM calls c JOIN files f ON f.path=c.file "
                         "WHERE c.resolved_id=? AND f.role='test' GROUP BY c.file", (sid,)):
            scores[r["file"]]["score"] += 5 if r["res"] == "verified-source" else 3
            scores[r["file"]]["signals"].append(f"calls the symbol {r['n']}x ({r['res']})")
    ranked = sorted(({"test_file": k, **v} for k, v in scores.items() if v["score"] > 0), key=lambda x: -x["score"])
    for x in ranked:
        x["signals"] = sorted(set(x["signals"]))
        x["confidence"] = "verified-source" if any("(verified-source)" in sg or sg.startswith("import of") for sg in x["signals"]) else "structurally-inferred"
    return ranked[:limit]


def module_of(path: str, depth: int = 2) -> str:
    parts = path.split("/")
    if len(parts) <= 1:
        return "(root)"
    return "/".join(parts[: min(depth, len(parts) - 1)])


def module_graph(store, depth: int = 2, include_tests: bool = False) -> dict:
    roles = {r["path"]: r["role"] for r in store.q("SELECT path, role FROM files")}
    lines = {r["path"]: r["lines"] or 0 for r in store.q("SELECT path, lines FROM files")}
    keep_roles = {"source"} | ({"test"} if include_tests else set())
    nodes = defaultdict(lambda: {"files": 0, "lines": 0, "symbols": 0, "langs": defaultdict(int), "roles": defaultdict(int)})
    langs = {r["path"]: r["lang"] for r in store.q("SELECT path, lang FROM files")}
    for p, role in roles.items():
        if role in keep_roles:
            m = module_of(p, depth)
            nodes[m]["files"] += 1
            nodes[m]["lines"] += lines.get(p, 0)
            nodes[m]["langs"][langs.get(p)] += 1
            nodes[m]["roles"][role] += 1
    for r in store.q("SELECT file, COUNT(*) n FROM symbols GROUP BY file"):
        if roles.get(r["file"]) in keep_roles:
            nodes[module_of(r["file"], depth)]["symbols"] += r["n"]
    edges = defaultdict(lambda: {"imports": 0, "calls": 0, "examples": []})
    for r in store.q("SELECT file, line, resolved FROM imports WHERE resolved IS NOT NULL"):
        if roles.get(r["file"]) in keep_roles and roles.get(r["resolved"]) in keep_roles:
            a, b = module_of(r["file"], depth), module_of(r["resolved"], depth)
            if a != b:
                e = edges[(a, b)]
                e["imports"] += 1
                if len(e["examples"]) < 3:
                    e["examples"].append({"file": r["file"], "line": r["line"], "to": r["resolved"]})
    for r in store.q("SELECT c.file, s.file AS tfile FROM calls c JOIN symbols s ON s.id=c.resolved_id"):
        if roles.get(r["file"]) in keep_roles and roles.get(r["tfile"]) in keep_roles:
            a, b = module_of(r["file"], depth), module_of(r["tfile"], depth)
            if a != b:
                edges[(a, b)]["calls"] += 1
    out_nodes = [{"id": k, **{kk: (dict(vv) if isinstance(vv, defaultdict) else vv) for kk, vv in v.items()}} for k, v in nodes.items()]
    out_edges = [{"source": a, "target": b, **v} for (a, b), v in edges.items()]
    return {"depth": depth, "nodes": out_nodes, "edges": out_edges}


def file_graph(store, include_tests: bool = False) -> dict:
    roles = {r["path"]: r["role"] for r in store.q("SELECT path, role FROM files")}
    keep = {"source"} | ({"test"} if include_tests else set())
    edges = defaultdict(int)
    for r in store.q("SELECT file, resolved FROM imports WHERE resolved IS NOT NULL"):
        if roles.get(r["file"]) in keep and roles.get(r["resolved"]) in keep and r["file"] != r["resolved"]:
            edges[(r["file"], r["resolved"])] += 1
    return {"edges": [{"source": a, "target": b, "count": n} for (a, b), n in edges.items()]}


def cycles(store) -> list:
    """Strongly connected components (size > 1) in the file import graph (Tarjan, iterative)."""
    g = defaultdict(set)
    for e in file_graph(store)["edges"]:
        g[e["source"]].add(e["target"])
    index, low, on, stack, out = {}, {}, set(), [], []
    counter = [0]
    for start in list(g):
        if start in index:
            continue
        work = [(start, iter(sorted(g[start])))]
        index[start] = low[start] = counter[0]
        counter[0] += 1
        stack.append(start)
        on.add(start)
        while work:
            v, it = work[-1]
            advanced = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter[0]
                    counter[0] += 1
                    stack.append(w)
                    on.add(w)
                    work.append((w, iter(sorted(g[w]))))
                    advanced = True
                    break
                elif w in on:
                    low[v] = min(low[v], index[w])
            if advanced:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                if len(comp) > 1:
                    out.append(sorted(comp))
    return out


def orphans(store) -> list:
    """Source files nobody imports and that are not entry points (candidates for dead code or dynamic loading)."""
    imported = {r[0] for r in store.q("SELECT DISTINCT resolved FROM imports WHERE resolved IS NOT NULL")}
    entries = {r[0] for r in store.q("SELECT path FROM files WHERE entry IS NOT NULL")}
    rows = store.q("SELECT path FROM files WHERE role='source' AND lang IN ('python','javascript','typescript','tsx','go','java') AND status IN ('analyzed','partial')")
    return [r[0] for r in rows if r[0] not in imported and r[0] not in entries
            and not posixpath.basename(r[0]).startswith(("index.", "__init__", "main.", "app.", "server.", "manage."))]


def layer_hint(path: str) -> str | None:
    """Naming-convention layer hint (labelled as inferred in the UI)."""
    p = "/" + path.lower()
    for key, layer in (("/routes/", "routing"), ("/router", "routing"), ("/controllers/", "controller"),
                       ("/handlers/", "controller"), ("/views/", "view"), ("/middleware", "middleware"),
                       ("/services/", "service"), ("/models/", "model"), ("/schemas/", "model"), ("/db/", "data"),
                       ("/repositories/", "data"), ("/migrations/", "data"), ("/utils/", "utility"), ("/lib/", "library"),
                       ("/helpers/", "utility"), ("/components/", "ui"), ("/pages/", "ui"), ("/api/", "api"),
                       ("/config", "config"), ("/test", "test"), ("/examples/", "example")):
        if key in p:
            return layer
    return None


def symbol_card(store, root, sid: int) -> dict:
    s = sym_row(store, sid)
    if not s:
        return {}
    ctl = [row_dict(r) for r in store.q("SELECT line, kind, text, outcome FROM control WHERE file=? AND symbol=? ORDER BY line",
                                        (s["file"], s["qualname"]))]
    routes = [row_dict(r) for r in store.q("SELECT file, line, method, full_path, handler_ids FROM routes WHERE handler_ids LIKE ?",
                                            (f"%{sid}%",)) if sid in json.loads(r["handler_ids"] or "[]")]
    for r in routes:
        r.pop("handler_ids", None)
    return {"symbol": s, "callers": callers(store, sid), "callees": callees(store, sid), "control_points": ctl,
            "routes": routes, "tests": tests_for(store, root, sid=sid, limit=10)}
