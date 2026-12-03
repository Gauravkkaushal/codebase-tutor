"""Mermaid diagrams built only from indexed facts, so agents can show a picture right in chat, a PR or a README.

- `architecture`: modules (top-ranked) grouped by layer, edges = resolved imports/calls (counts on the arrows).
- `sequence`: a traced flow as a sequence diagram — who calls whom, guards as `alt` blocks, outcomes as replies.
Both render on GitHub, GitLab, Notion, Obsidian and most chat UIs that understand ```mermaid fences.
"""
from __future__ import annotations

import posixpath
import re
from collections import defaultdict

from .graph import layer_hint

LAYER_GROUPS = [
    ("Client / UI", {"ui", "view"}),
    ("Entry & routing", {"routing", "api", "middleware", "controller"}),
    ("Business logic", {"service", "library"}),
    ("Data", {"model", "data"}),
    ("Shared utilities & config", {"utility", "config"}),
]


def _id(s: str) -> str:
    return "n_" + re.sub(r"[^A-Za-z0-9]", "_", s)[:60]


def _txt(s: str, n: int = 60) -> str:
    """Text safe inside Mermaid labels/messages."""
    s = str(s).replace("||", " or ").replace("&&", " and ").replace("!==", " not= ").replace("===", " = ")
    s = re.sub(r"[\"`;#<>{}|]", "", s).replace("\n", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def architecture(store, max_modules: int = 14, depth: int = 2, root=None) -> dict:
    """System picture: client → modules (grouped by layer) → storages/external systems, from the data-flow map."""
    from .dataflow import system_map
    from .graph import _tier
    sm = system_map(store, max_modules=max_modules + 10, root=root)
    secondary = {n["id"] for n in sm["nodes"] if n["kind"] == "module" and _tier(n["id"] + "/x", "source") > 0}
    core_mods = [n for n in sm["nodes"] if n["kind"] == "module" and n["id"] not in secondary]
    if len(core_mods) < 3:
        return file_architecture(store, max_files=max_modules)
    sm["nodes"] = [n for n in sm["nodes"] if n["id"] not in secondary][: max_modules + 6]
    keep_ids = {n["id"] for n in sm["nodes"]}
    sm["edges"] = [e for e in sm["edges"] if e["source"] in keep_ids and e["target"] in keep_ids]
    nodes = {n["id"]: n for n in sm["nodes"]}
    entries = {r[0] for r in store.q("SELECT path FROM files WHERE entry IS NOT NULL")}
    file_layers = defaultdict(list)
    mods = [n["id"] for n in sm["nodes"] if n["kind"] == "module"]
    for r in store.q("SELECT path FROM files WHERE role='source'"):
        best = max((m for m in mods if r[0].startswith(m.rstrip("/") + "/") or m == "(root)"), key=len, default=None)
        if best:
            file_layers[best].append("routing" if r[0] in entries else layer_hint(r[0]))
    groups = defaultdict(list)
    for m in mods:
        votes = [x for x in file_layers[m] if x]
        layer = max(set(votes), key=votes.count) if votes else (nodes[m].get("layer") or layer_hint(m + "/"))
        if layer is None and re.search(r"(^|/)(client|frontend|web|ui)(/|$)", m):
            layer = "ui"
        g = next((name for name, layers in LAYER_GROUPS if layer in layers), "Other")
        groups[g].append(m)
    lines = ["flowchart LR"]
    for n in sm["nodes"]:
        if n["kind"] == "client":
            lines.append(f'  {_id(n["id"])}(["{_txt(n["label"], 30)}"])')
    order = [g for g, _ in LAYER_GROUPS] + ["Other"]
    for gi, g in enumerate(order):
        if not groups.get(g):
            continue
        lines.append(f'  subgraph G{gi}["{g}"]')
        for m in groups[g]:
            n = nodes[m]
            lines.append(f'    {_id(m)}["{_txt(n["label"], 40)}<br/>{n.get("files", 0)} files"]')
        lines.append("  end")
    for n in sm["nodes"]:
        if n["kind"] not in ("module", "client"):
            lines.append(f'  {_id(n["id"])}[("{_txt(n["label"], 30)}")]')
    arrows = {"request": "-.->", "data": "==>", "call": "-->"}
    edges = sorted(sm["edges"], key=lambda e: -e.get("weight", 1))[:40]
    for e in edges:
        if e["source"] in nodes and e["target"] in nodes:
            label = _txt(e.get("label", ""), 34)
            lines.append(f'  {_id(e["source"])} {arrows.get(e["kind"], "-->")}|"{label}"| {_id(e["target"])}')
    return {"kind": "architecture", "mermaid": "\n".join(lines), "modules_shown": len(mods),
            "modules_total": sm.get("modules_total"), "edges_shown": len(edges),
            "legend": "solid = imports/calls, dotted = HTTP requests, thick = database/storage access",
            "verification": "verified-source (imports, routes) / structurally-inferred (layers by naming, HTTP matching, ORM access)",
            "note": "Layers are inferred from folder names; arrows come from resolved imports, calls, HTTP calls and data access."}


def file_architecture(store, max_files: int = 14) -> dict:
    """Small or single-package projects: the core files themselves and how they depend on each other."""
    from .rank import _edges, rank_files
    ranked = rank_files(store, limit=max_files)
    keep = [r["file"] for r in ranked]
    roles = {f: "source" for f in keep}
    edges = _edges(store, roles)
    lines = ["flowchart TD"]
    groups = defaultdict(list)
    for f in keep:
        groups[posixpath.dirname(f) or "(root)"].append(f)
    for gi, (g, files) in enumerate(sorted(groups.items())):
        lines.append(f'  subgraph D{gi}["{_txt(g, 40)}/"]')
        for f in files:
            r = next(x for x in ranked if x["file"] == f)
            lines.append(f'    {_id(f)}["{_txt(posixpath.basename(f), 36)}<br/>importance {r["importance"]}"]')
        lines.append("  end")
    shown = 0
    for (a, b), _w in sorted(edges.items(), key=lambda kv: -kv[1])[:40]:
        lines.append(f"  {_id(a)} --> {_id(b)}")
        shown += 1
    return {"kind": "architecture", "view": "files", "mermaid": "\n".join(lines), "files_shown": len(keep), "edges_shown": shown,
            "legend": "arrow = imports or calls into; importance = PageRank (100 = most central)",
            "verification": "verified-source (imports) / structurally-inferred (heuristic call edges)",
            "note": "Few top-level modules, so this shows the core files and their dependencies (examples/tests left out)."}


def sequence(flow: dict, max_steps: int = 60) -> dict:
    """Turn a `ct trace` flow into a Mermaid sequenceDiagram."""
    steps = flow.get("steps", [])[:max_steps]
    alias = {}
    order = []

    def part(name: str, kind: str = "participant") -> str:
        if name not in alias:
            base = posixpath.basename(name) if "/" in name else name
            a = re.sub(r"[^A-Za-z0-9_]", "_", base.rsplit(".", 1)[0] if "/" in name else base)[:24] or "P"
            while a in alias.values():
                a += "_"
            alias[name] = a
            order.append((kind, a, base))
        return alias[name]

    is_route = any(s["kind"] == "route" for s in steps)
    client = part("Client", "actor") if is_route else None
    body = []
    stack = []  # (depth, participant, symbol)
    pending_guard = None
    replied_to_client = False

    def caller_for(depth):
        """The function whose body is at `depth` was entered at depth-1: drop frames that already returned."""
        while stack and stack[-1][0] >= depth:
            stack.pop()
        return stack[-1][1] if stack else client

    for st in steps:
        k = st["kind"]
        if k == "enter":
            callee = part(st["file"])
            src = caller_for(st.get("depth", 0))
            if src and src != callee:
                body.append(f"  {src}->>{callee}: {_txt(st.get('symbol') or '')}()")
            elif src == callee:
                body.append(f"  {callee}->>{callee}: {_txt(st.get('symbol') or '')}()")
            else:
                body.append(f"  Note over {callee}: start {_txt(st.get('symbol') or '')}")
            stack.append((st.get("depth", 0), callee, st.get("symbol")))
            pending_guard = None
        elif k in ("if", "else"):
            caller_for(st.get("depth", 0))
            pending_guard = st
        elif k in ("return", "throw", "raise", "respond", "next-error") and caller_for(st.get("depth", 0)) is not None and stack:
            me = stack[-1][1]
            outer = [x for x in stack[:-1]]
            to = outer[-1][1] if outer else client
            outcome = st.get("outcome")
            msg = _txt(st["text"].replace("return ", ""), 50)
            if pending_guard and outcome == "failure":
                body.append(f"  alt {_txt(pending_guard['text'].replace('if ', ''), 45)}")
                if to:
                    body.append(f"    {me}-->>{to}: ✗ {msg}")
                else:
                    body.append(f"    Note over {me}: ✗ {msg}")
                body.append("  end")
            elif outcome == "neutral" and k == "return" and msg.strip() in ("", "return"):
                pass  # bare return: nothing travels back worth drawing
            elif to:
                mark = "✓ " if outcome == "success" else "✗ " if outcome == "failure" else ""
                body.append(f"  {me}-->>{to}: {mark}{msg}")
                replied_to_client |= to == client
            pending_guard = None
        elif k == "external-call" and (caller_for(st.get("depth", 0)) or True) and stack:
            me = stack[-1][1]
            ext = part(st.get("db_model") and f"{st.get('module')} ({st.get('db_model')})" or st.get("module") or "external", "participant")
            body.append(f"  {me}->>{ext}: {_txt(st['text'].split('(')[0].replace('calls ', ''), 40)}()")
            pending_guard = None
        elif k == "unresolved-call" and st.get("depth", 0) <= 2 and (caller_for(st.get("depth", 0)) or True) and stack:
            me = stack[-1][1]
            body.append(f"  Note right of {me}: ? {_txt(st['text'].split(' — ')[0].replace('calls ', ''), 40)} (unresolved)")
    dedup = []
    for ln in body:  # a chained call (User.findById().select()) reports the same hop twice
        if not dedup or ln != dedup[-1]:
            dedup.append(ln)
    body = dedup
    lines = ["sequenceDiagram", "  autonumber"]
    for kind, a, label in order:
        lines.append(f"  {kind} {a} as {_txt(label, 30)}")
    lines += body
    return {"kind": "sequence", "flow": flow.get("id"), "title": flow.get("title"), "mermaid": "\n".join(lines),
            "verification": flow.get("verification"), "truncated": len(flow.get("steps", [])) > max_steps,
            "note": "Static reconstruction (not a runtime observation). Unresolved calls are shown as notes."}


def as_markdown(d: dict) -> str:
    head = f"**{d.get('title') or d['kind'].title()}** — {d.get('note', '')}\n\n" if d.get("note") else ""
    return f"{head}```mermaid\n{d['mermaid']}\n```"
