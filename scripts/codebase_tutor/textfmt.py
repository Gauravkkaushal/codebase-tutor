"""Human-readable (`--text`) renderings for commands whose JSON has no `text` field of its own."""
from __future__ import annotations


def _loc(file, line=None) -> str:
    return f"{file}:{line}" if line else str(file)


def _names(items, limit=8) -> str:
    names = [f"{x['name']} ({_loc(x['file'], x.get('line'))})" if x.get("file") and x["file"] not in x["name"]
             else x["name"] for x in items[:limit]]
    more = len(items) - limit
    return ", ".join(names) + (f", +{more} more" if more > 0 else "")


def format_coverage(cov: dict) -> list:
    out = []
    st = cov.get("by_status", {})
    out.append("Files: " + ", ".join(f"{v} {k}" for k, v in sorted(st.items(), key=lambda kv: -kv[1])))
    for lang, v in sorted(cov.get("by_language", {}).items(), key=lambda kv: -kv[1]["files"]):
        extra = [f"{v[k]} {k.replace('_', ' ')}" for k in ("partial", "inventory_only", "failed") if v.get(k)]
        out.append(f"  {lang}: {v['files']} files, {v['lines']} lines, {v['analyzed']} analyzed"
                   + (f" ({', '.join(extra)})" if extra else ""))
    if cov.get("calls_total"):
        un = cov.get("calls_unresolved", 0)
        out.append(f"Calls: {cov['calls_total']} total, {un} unresolved ({100 * un // max(cov['calls_total'], 1)}%)")
    if cov.get("excluded_dirs"):
        out.append("Excluded: " + ", ".join(sorted(cov["excluded_dirs"])))
    return out


def format_scan(r: dict) -> str:
    if r.get("error"):
        return f"Scan failed: {r['error']}"
    c = r["changes_since_last_scan"]["counts"]
    git = r.get("git") or {}
    head = f"Scanned {r['repo']} in {r.get('seconds', 0)}s — {r['files_total']} files, parsed now {r['parsed_now']}"
    if r.get("parse_failures"):
        head += f", {r['parse_failures']} parse failure(s)"
    out = [f"WARNING: {w['detail']}" for w in r.get("warnings") or []]
    if r.get("reparsed_reason"):
        out.append(f"Note: {r['reparsed_reason']}")
    out += [head, f"Snapshot: {r['snapshot']}" + (" (first scan)" if r.get("first_scan") else
                                                  f"; changes since last scan: +{c['added']} ~{c['modified']} -{c['deleted']}")]
    if git.get("is_repo"):
        out.append(f"Git: {git.get('branch') or '(detached)'} @ {str(git.get('commit'))[:10]}"
                   + (f", {len(git.get('dirty_files') or [])} dirty file(s)" if git.get("dirty") else "")
                   + (" (shallow clone: history answers are incomplete)" if git.get("shallow") else ""))
    if not r.get("first_scan"):
        for k, sign in (("added", "+"), ("modified", "~"), ("deleted", "-")):
            for p in r["changes_since_last_scan"][k][:20]:
                out.append(f"  {sign} {p}")
    out += format_coverage(r.get("coverage") or {})
    res = r.get("resolution") or {}
    if res:
        out.append("Call resolution: " + ", ".join(f"{v} {k}" for k, v in sorted(res.items(), key=lambda kv: -kv[1])))
    stale = r.get("stale_evidence") or {}
    if stale:
        out.append("Saved evidence status: " + ", ".join(f"{v} {k}" for k, v in stale.items()) + " — run `ct verify`")
    return "\n".join(out)


def format_overview(d: dict) -> str:
    p = d.get("project") or {}
    out = [f"# {p.get('name') or d['repo']}" + (f" {p['version']}" if p.get("version") else "")]
    if p.get("description"):
        out.append(p["description"])
    langs = d.get("languages") or []
    if langs:
        out.append("Languages: " + ", ".join(f"{x['lang']} {round(100 * x['share'])}% ({x['files']} files)" for x in langs))
    for key, label in (("frameworks", "Frameworks"), ("databases", "Databases"), ("auth", "Auth"),
                       ("security", "Security"), ("external_services", "External services"), ("queues", "Queues"),
                       ("realtime", "Realtime"), ("test_frameworks", "Tests"), ("build", "Build"), ("lint", "Lint"),
                       ("package_managers", "Package managers"), ("ci", "CI"), ("containers", "Containers")):
        if d.get(key):
            out.append(f"{label}: {_names(d[key])}")
    for m in (d.get("monorepo") or []) if isinstance(d.get("monorepo"), list) else []:
        pk = m.get("packages") or []
        out.append(f"Monorepo: {m.get('type', 'workspaces')} — {len(pk)} package(s)"
                   + (f": {', '.join(pk[:8])}" + (" …" if len(pk) > 8 else "") if pk else ""))
    eps = {}
    for e in d.get("entry_points") or []:
        eps.setdefault(e["file"], []).append(e["reason"])
    if eps:
        out.append("\nEntry points:")
        out += [f"  {f} — {'; '.join(dict.fromkeys(rs))}" for f, rs in list(eps.items())[:10]]
    if d.get("structure"):
        out.append("\nStructure:")
        for s in d["structure"][:15]:
            roles = ", ".join(f"{v} {k}" for k, v in s.get("roles", {}).items())
            out.append(f"  {s['path']}{'' if s['path'].startswith('(') else '/'} — {s['files']} files, {s['lines']} lines ({roles})"
                       + (f" [{s['layer_hint']}]" if s.get("layer_hint") else ""))
    if d.get("hubs"):
        out.append("\nHubs (most depended-on files):")
        out += [f"  {h['file']} — imported by {h['imported_by_files']} file(s), {h['incoming_calls']} incoming call(s)"
                for h in d["hubs"][:8]]
    routes = [r for r in d.get("routes") or [] if r.get("kind") == "route"]
    if routes:
        out.append(f"\nRoutes ({len(routes)}):")
        out += [f"  {r['method']} {r['full_path']} — {r['file']}:{r['line']}" for r in routes[:20]]
        if len(routes) > 20:
            out.append(f"  … {len(routes) - 20} more (`ct routes`)")
    if d.get("env_var_names"):
        out.append("\nEnv vars read (names only): " + ", ".join(e["name"] for e in d["env_var_names"][:20]))
    syms = d.get("symbols") or {}
    if syms:
        out.append("Symbols: " + ", ".join(f"{v} {k}" for k, v in syms.items()) + f"; test files: {d.get('test_files', 0)}")
    if d.get("cycle_count") or d.get("orphan_count"):
        out.append(f"Import cycles: {d.get('cycle_count', 0)}; orphan files: {d.get('orphan_count', 0)}")
    if d.get("coverage"):
        out.append("\nCoverage:")
        out += ["  " + x for x in format_coverage(d["coverage"])]
    if d.get("learning_path"):
        out.append("\nSuggested learning path:")
        out += [f"  {i}. {x['target']} — {x['why']}" for i, x in enumerate(d["learning_path"][:8], 1)]
    if d.get("limitations"):
        out.append("\nLimitations:")
        for lim in d["limitations"]:
            det = lim.get("detail")
            if isinstance(det, dict) and "unresolved" in det:
                det = f"{det['unresolved']} of {det.get('total', '?')} calls could not be resolved statically"
            elif isinstance(det, list) and det and isinstance(det[0], dict) and "file" in det[0]:
                groups = {}
                for x in det:
                    groups.setdefault(x.get("error") or "partial", []).append(x["file"])
                det = "; ".join(f"{len(fs)} file(s) — {err}: {', '.join(fs[:4])}" + (" …" if len(fs) > 4 else "")
                                for err, fs in groups.items())
            elif isinstance(det, dict):
                det = ", ".join(f"{k}: {v}" for k, v in det.items())
            out.append(f"  - {lim['code']}: {det}")
    return "\n".join(out)


def format_routes(rows: list) -> str:
    if not rows:
        return "No HTTP routes detected."
    out = []
    for r in rows:
        handlers = ", ".join(r.get("handlers") or [])
        out.append(f"{r['method']:<7} {r['full_path']:<40} {r['file']}:{r['line']}"
                   + (f"  [{r['kind']}]" if r.get("kind") != "route" else "") + (f"  → {handlers}" if handlers else ""))
    return "\n".join(out)


def format_edges(symbol: dict, edges: list, direction: str) -> str:
    out = [f"{direction.capitalize()} of {symbol['qualname']} ({symbol['file']}:{symbol['start_line']}): {len(edges)}"]
    for e in edges:
        if direction == "callers":
            out.append(f"  {e['file']}:{e['line']}  {e.get('caller') or '(module level)'} → {e['expr']}  [{e['resolution']}]")
        else:
            t = e.get("target")
            dest = f" → {t['qualname']} ({t['file']}:{t['line']})" if t else (f" (package '{e['external']}')" if e.get("external") else "")
            out.append(f"  :{e['line']}  {e['expr']}{dest}  [{e['resolution']}]")
    return "\n".join(out)


def format_tests_for(target: str, tests: list) -> str:
    if not tests:
        return f"No related tests found for {target}."
    out = [f"Tests related to {target}:"]
    for t in tests:
        sig = ", ".join(t.get("signals") or []) if isinstance(t.get("signals"), list) else ""
        out.append(f"  {t['test_file']} (score {t['score']})" + (f" — {sig}" if sig else ""))
    return "\n".join(out)
