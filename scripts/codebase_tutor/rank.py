"""File importance ranking (PageRank over the import + resolved-call graph).

Deterministic and explainable: every ranked file carries the signals behind its score, so the agent can say *why*
a file is listed as "read this first". Examples, docs, benchmarks and tests are ranked separately (tier penalty):
they consume the core code, they are not the core code.
"""
from __future__ import annotations

import re
from collections import defaultdict

from .graph import _tier

ANALYSABLE = ("python", "javascript", "typescript", "tsx", "go", "java")
TIER_WEIGHT = {0: 1.0, 1: 0.25, 2: 0.1}


def _edges(store, roles: dict) -> dict:
    """(src, dst) -> weight. Imports count 1, each resolved cross-file call 0.5 (inferred calls 0.25)."""
    w = defaultdict(float)
    for r in store.q("SELECT file, resolved FROM imports WHERE resolved IS NOT NULL"):
        a, b = r["file"], r["resolved"]
        if a != b and a in roles and b in roles:
            w[(a, b)] += 1.0
    for r in store.q("SELECT c.file AS a, s.file AS b, c.resolution AS res, COUNT(*) AS n FROM calls c "
                     "JOIN symbols s ON s.id=c.resolved_id WHERE c.file != s.file GROUP BY c.file, s.file, c.resolution"):
        if r["a"] in roles and r["b"] in roles:
            w[(r["a"], r["b"])] += min(r["n"], 20) * (0.5 if r["res"] == "verified-source" else 0.25)
    return w


def pagerank(nodes: list, edges: dict, damping: float = 0.85, iters: int = 60) -> dict:
    """Weighted PageRank; importance flows from a file to the files it depends on."""
    if not nodes:
        return {}
    n = len(nodes)
    out_w = defaultdict(float)
    incoming = defaultdict(list)
    for (a, b), wt in edges.items():
        out_w[a] += wt
        incoming[b].append((a, wt))
    pr = {v: 1.0 / n for v in nodes}
    for _ in range(iters):
        dangling = sum(pr[v] for v in nodes if out_w[v] == 0)
        nxt = {}
        for v in nodes:
            s = sum(pr[a] * wt / out_w[a] for a, wt in incoming[v])
            nxt[v] = (1 - damping) / n + damping * (s + dangling / n)
        delta = sum(abs(nxt[v] - pr[v]) for v in nodes)
        pr = nxt
        if delta < 1e-9:
            break
    return pr


def rank_files(store, limit: int = 25, include_secondary: bool = False) -> list:
    """Most important files of the project, highest first, each with the signals that explain the score."""
    rows = store.q("SELECT path, role, lang, lines, entry FROM files WHERE role IN ('source','test') "
                   "AND status IN ('analyzed','partial')")
    roles = {r["path"]: r["role"] for r in rows if r["lang"] in ANALYSABLE}
    meta = {r["path"]: r for r in rows}
    edges = _edges(store, roles)
    pr = pagerank(sorted(roles), edges)
    importers = defaultdict(set)
    callers_in = defaultdict(int)
    for (a, b), _wt in edges.items():
        importers[b].add(a)
    for r in store.q("SELECT s.file AS f, COUNT(*) AS n FROM calls c JOIN symbols s ON s.id=c.resolved_id "
                     "WHERE c.file != s.file GROUP BY s.file"):
        callers_in[r["f"]] = r["n"]
    routes = {r[0]: r[1] for r in store.q("SELECT file, COUNT(*) FROM routes WHERE kind='route' GROUP BY file")}
    scored = []
    for p, role in roles.items():
        tier = _tier(p, role)
        if tier and not include_secondary:
            continue
        m = meta[p]
        boost = 1.0
        signals = []
        core_users = [x for x in importers[p] if _tier(x, roles.get(x)) == 0]
        if core_users:
            signals.append(f"used by {len(core_users)} core file(s)")
        other = len(importers[p]) - len(core_users)
        if other:
            signals.append(f"used by {other} test/example file(s)")
        if callers_in[p]:
            signals.append(f"{callers_in[p]} incoming call(s) from other files")
        if m["entry"]:
            boost *= 1.6
            signals.append("entry point")
        if routes.get(p):
            boost *= 1.3
            signals.append(f"defines {routes[p]} route(s)")
        score = pr.get(p, 0) * boost * TIER_WEIGHT[tier]
        scored.append({"file": p, "score": score, "tier": ["core", "secondary", "test"][tier],
                       "lines": m["lines"] or 0, "signals": signals or ["no resolved dependents (leaf or dynamically loaded)"]})
    scored.sort(key=lambda x: (-x["score"], x["file"]))
    top = scored[0]["score"] if scored and scored[0]["score"] else 1.0
    for i, x in enumerate(scored):
        x["rank"] = i + 1
        x["importance"] = round(100 * x["score"] / top)
        x["score"] = round(x["score"], 6)
    return scored[:limit]


def reading_order(store, limit: int = 8, entry_files: list | None = None) -> list:
    """Core files in a teachable, top-down order.

    Start at the entry points, then walk the core import graph breadth-first (what the entry uses, then what *those*
    use), taking the most important files first at each level; important files not reachable that way follow by rank.
    Reading callers before callees matches how a request or call actually unfolds.
    """
    ranked = rank_files(store, limit=200)
    by_file = {x["file"]: x for x in ranked}
    entries = list(dict.fromkeys(e for e in (entry_files or []) if e in by_file))
    entries += [x["file"] for x in ranked if "entry point" in x["signals"] and x["file"] not in entries]
    # Libraries: the public API surface (the core file most imported by tests/examples, e.g. a package __init__.py or
    # index.js) is the natural first page when it is used far more than any entry point.
    ext_users = defaultdict(int)  # importers that are tests/examples/docs, i.e. *consumers* of a public API
    roles_all = {r[0]: r[1] for r in store.q("SELECT path, role FROM files")}
    for r in store.q("SELECT DISTINCT file, resolved FROM imports WHERE resolved IS NOT NULL"):
        if r["resolved"] in by_file and _tier(r["file"], roles_all.get(r["file"])) > 0:
            ext_users[r["resolved"]] += 1
    # Next.js / Remix-style apps: the root layout and the home page are the front door
    roots = sorted(f for f in by_file if re.search(r"(^|/)(src/)?(app/(\([\w-]+\)/)?(layout|page)|pages/(_app|index))\.(tsx|jsx|ts|js)$", f))
    roots.sort(key=lambda f: (0 if ("layout" in f or "_app" in f) and "(" not in f else 1 if ("page" in f or "index" in f) else 2,
                              len(f)))
    entries = roots[:2] + [e for e in entries if e not in roots]
    if not entries and ranked:
        entries = [ranked[0]["file"]]
    reasons = {r[0]: (r[1] or "") for r in store.q("SELECT path, entry FROM files WHERE entry IS NOT NULL")}

    def strength(f):
        """The app's real front door first: an app object / server start beats one-off scripts (__main__ guards)."""
        why = reasons.get(f, "")
        if re.search(r"application object|starts a server|func main\(\)|static void main|SpringBootApplication", why) or \
                re.search(r"(^|/)(src/)?(app/(\([\w-]+\)/)?(layout|page)|pages/(_app|index))\.(tsx|jsx|ts|js)$", f):
            return 0
        if f in (entry_files or []) or "npm start" in why or '"main"' in why:
            return 1
        if re.search(r"manage\.py|wsgi|asgi", why):
            return 2
        return 3
    entries.sort(key=strength)
    has_routes = store.one("SELECT COUNT(*) FROM routes r JOIN files f ON f.path=r.file WHERE r.kind='route' "
                           "AND f.role='source'")[0] > 0
    if ranked and not has_routes:  # apps (with routes) start at their entry, not at their most-tested module
        api = max(by_file, key=lambda f: ext_users[f])
        if ext_users[api] >= 5 and ext_users[api] > 2 * max([ext_users[e] for e in entries] or [0]):
            entries = [api] + [e for e in entries if e != api]
    deps = defaultdict(set)  # imports + resolved calls (Java/Go same-package classes need no import)
    for (a, b), _w in _edges(store, {f: "source" for f in by_file}).items():
        deps[a].add(b)
    order, seen = [], set()
    # the "front door" after the entry: files that declare routes (DI frameworks wire controllers without imports)
    route_files = [r[0] for r in store.q("SELECT file, COUNT(*) n FROM routes WHERE kind='route' GROUP BY file ORDER BY n DESC")
                   if r[0] in by_file and r[0] not in entries]
    first = entries[:2] + route_files[:2]

    def top_down(level):
        """Within one level: a file that uses another file of the same level comes first (callers before callees).
        Only for small levels (layered apps: handler → service → store); a wide level is a library façade, where the
        most central file should come first instead."""
        level = sorted(dict.fromkeys(level), key=lambda f: -by_file[f]["score"])
        if len(level) > 5:
            return level
        inside = set(level)
        indeg = {f: 0 for f in level}
        for f in level:
            for d in deps[f] & inside:
                if d != f:
                    indeg[d] += 1
        out, ready = [], [f for f in level if indeg[f] == 0]
        while ready:
            f = ready.pop(0)
            out.append(f)
            for d in sorted(deps[f] & inside, key=lambda x: -by_file[x]["score"]):
                indeg[d] -= 1
                if indeg[d] == 0:
                    ready.append(d)
        return out + [f for f in level if f not in out]  # cycles: keep importance order

    level = first
    keep_given = True
    while level and len(order) < limit:
        nxt = []
        for f in (level if keep_given else top_down(level)):
            if f in seen:
                continue
            seen.add(f)
            order.append(f)
            nxt += [d for d in deps[f] if d not in seen]
        keep_given = False
        level = list(dict.fromkeys(nxt))
    order += [x["file"] for x in ranked if x["file"] not in seen]
    out = []
    for i, f in enumerate(order[:limit], 1):
        item = dict(by_file[f])
        item["step"] = i
        out.append(item)
    return out
