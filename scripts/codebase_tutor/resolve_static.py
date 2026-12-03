"""Resolution for statically typed back-ends (Go, Java): imports, calls through declared types, route handlers and
same-package test links.

Labels follow the engine's rules: a call bound through a declared receiver type to a concrete struct/class method is
`verified-source`; through an interface (dynamic dispatch, Spring beans, Go interfaces) it is `structurally-inferred`;
a name matched only by uniqueness is `structurally-inferred`; everything else stays `unresolved`.
"""
from __future__ import annotations

import json
import posixpath
import re
from collections import defaultdict
from pathlib import Path

GO_BUILTINS = {"append", "cap", "clear", "close", "complex", "copy", "delete", "imag", "len", "make", "max", "min", "new",
               "panic", "print", "println", "real", "recover", "string", "int", "int64", "int32", "float64", "byte",
               "rune", "bool", "error", "uint", "uint8", "uint64", "any"}
JAVA_LANG = {"String", "Integer", "Long", "Double", "Float", "Boolean", "Character", "Byte", "Short", "Object", "System",
             "Math", "StringBuilder", "StringBuffer", "Thread", "Runtime", "Class", "Enum", "Record", "Exception",
             "RuntimeException", "IllegalArgumentException", "IllegalStateException", "NullPointerException",
             "Iterable", "Comparable", "Number", "Void", "List", "Map", "Set", "Optional", "Objects", "Arrays",
             "Collections", "Stream", "Collectors", "ArrayList", "HashMap", "HashSet", "LinkedList", "Instant",
             "LocalDate", "LocalDateTime", "Duration", "UUID", "BigDecimal", "BigInteger", "Logger", "LoggerFactory",
             "var", "T"}


class StaticResolver:
    def __init__(self, root: Path, all_paths: set):
        self.root = Path(root)
        self.paths = all_paths
        self.go_mods = []  # (module path, dir)
        for p in sorted(all_paths):
            if posixpath.basename(p) == "go.mod":
                try:
                    txt = (self.root / p).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                m = re.search(r"^module\s+(\S+)", txt, re.M)
                if m:
                    self.go_mods.append((m.group(1), posixpath.dirname(p)))
        self.go_mods.sort(key=lambda x: -len(x[0]))
        self.go_dirs = defaultdict(list)
        self.java_by_name = defaultdict(list)
        for p in sorted(all_paths):
            if p.endswith(".go") and not p.endswith("_test.go"):
                self.go_dirs[posixpath.dirname(p)].append(p)
            elif p.endswith(".java"):
                self.java_by_name[posixpath.basename(p)].append(p)

    def resolve_go(self, spec: str):
        for mod, d in self.go_mods:
            if spec == mod or spec.startswith(mod + "/"):
                rel = spec[len(mod):].strip("/")
                target = posixpath.normpath(posixpath.join(d, rel)) if d or rel else ""
                target = "" if target == "." else target
                files = self.go_dirs.get(target)
                return (files[0], False) if files else (None, False)
        return None, True

    def resolve_java(self, spec: str):
        parts = spec.split(".")
        cand = self.java_by_name.get(parts[-1] + ".java", [])
        suffix = "/".join(parts) + ".java"
        for c in cand:
            if c == suffix or c.endswith("/" + suffix):
                return c, False
        # nested class import a.b.Outer.Inner -> Outer.java
        if len(parts) > 2:
            suffix = "/".join(parts[:-1]) + ".java"
            for c in self.java_by_name.get(parts[-2] + ".java", []):
                if c == suffix or c.endswith("/" + suffix):
                    return c, False
        # package import (wildcard): a representative file of that package
        d = "/".join(parts)
        for names in self.java_by_name.values():
            for c in names:
                if posixpath.dirname(c).endswith(d):
                    return c, False
        return None, True


def resolve_calls(db, langs: dict, syms_by_file_qual: dict, sym_info: dict, res: StaticResolver) -> tuple[list, dict]:
    """Returns (call updates, stats) for Go/Java files."""
    files = [f for f, lg in langs.items() if lg in ("go", "java")]
    if not files:
        return [], {}
    kinds = {sid: info[2] for sid, info in sym_info.items()}
    by_dir = defaultdict(dict)  # dir -> qualname -> id  (Go package scope / Java package scope)
    class_ids = defaultdict(list)  # simple class name -> [ids]
    for f in files:
        d = posixpath.dirname(f)
        for q, sid in syms_by_file_qual.get(f, {}).items():
            by_dir[d].setdefault(q, sid)
            if kinds.get(sid) in ("class", "interface", "enum", "type"):
                class_ids[q.split(".")[-1]].append(sid)
    imports = defaultdict(dict)  # file -> local -> (resolved, external, module)
    for r in db.execute("SELECT file, module, names, resolved, external FROM imports"):
        if langs.get(r["file"]) not in ("go", "java"):
            continue
        for _imported, local in json.loads(r["names"] or "[]"):
            if local != "*":
                imports[r["file"]][local] = (r["resolved"], bool(r["external"]), r["module"])

    def type_scope(f, tname):
        """(dir, qualname of the type) for a declared type name as seen from file f."""
        lang = langs[f]
        if lang == "go":
            if "." in tname:
                pkg, ty = tname.split(".", 1)
                imp = imports[f].get(pkg)
                if imp and imp[0]:
                    return posixpath.dirname(imp[0]), ty, None
                if imp:
                    return None, ty, imp[2]
                return None, ty, None
            return posixpath.dirname(f), tname, None
        simple = tname.split(".")[-1]
        imp = imports[f].get(simple)
        if imp and imp[0]:
            return posixpath.dirname(imp[0]), simple, None
        if imp:
            return None, simple, imp[2]
        d = posixpath.dirname(f)
        if simple in by_dir[d]:
            return d, simple, None
        ids = class_ids.get(simple, [])
        if len(ids) == 1:
            return posixpath.dirname(sym_info[ids[0]][0]), sym_info[ids[0]][1], None
        return None, simple, None

    def pick(scope: dict, base: str, argc):
        """`base` exactly, or among overloads `base(N)` the one with N == argc (unique)."""
        if base in scope:
            return scope[base]
        over = [(q, i) for q, i in scope.items() if q.startswith(base + "(")]
        if argc is not None:
            exact = [i for q, i in over if q == f"{base}({argc})"]
            if exact:
                return exact[0]
        return over[0][1] if len(over) == 1 else None

    def method_of(d, tq, name, argc=None):
        sid = pick(by_dir.get(d, {}), f"{tq}.{name}", argc) if d is not None else None
        if sid is None:
            return None, None
        tid = by_dir[d].get(tq)
        label = "structurally-inferred" if tid and kinds.get(tid) == "interface" else "verified-source"
        return sid, label

    method_idx = defaultdict(list)  # method name -> [ids], for last-resort unique matches
    for f in files:
        for q, sid in syms_by_file_qual.get(f, {}).items():
            if "." in q and kinds.get(sid) == "method":
                method_idx[re.sub(r"\(\d+\)$", "", q).rsplit(".", 1)[1]].append(sid)
    updates, stats = [], defaultdict(int)
    for c in db.execute("SELECT id, file, caller, expr, name, receiver, rtype FROM calls"):
        f = c["file"]
        lang = langs.get(f)
        if lang not in ("go", "java"):
            continue
        name, recv, rtype, caller = c["name"], c["receiver"], c["rtype"], c["caller"]
        argc = None
        if rtype and "#" in rtype:  # Java: "<declared type>#<argument count>"
            rtype, _, n = rtype.rpartition("#")
            argc = int(n) if n.isdigit() else None
            rtype = rtype or None
        d = posixpath.dirname(f)
        table = syms_by_file_qual.get(f, {})
        rid, how, ext = None, "unresolved", None
        if c["expr"].startswith("new "):
            dd, tq, extmod = type_scope(f, c["expr"][4:])
            sid = (pick(by_dir.get(dd, {}), f"{tq}.{tq.split('.')[-1]}", argc) or by_dir.get(dd, {}).get(tq)) if dd is not None else None
            if sid:
                rid, how = sid, "verified-source"
            elif extmod:
                ext, how = extmod, "external"
            elif tq in JAVA_LANG:
                how = "builtin"
        elif recv is None:
            cls = re.sub(r"\(\d+\)$", "", caller).rsplit(".", 1)[0] if caller and "." in caller else None
            own = pick(table, f"{cls}.{name}", argc) if cls else None
            if own:
                rid, how = own, "verified-source"
            elif name in table:
                rid, how = table[name], "verified-source"
            elif lang == "go" and name in by_dir[d]:
                rid, how = by_dir[d][name], "verified-source"  # same package, other file
            elif lang == "go" and name in GO_BUILTINS:
                how = "builtin"
            elif lang == "java" and cls and imports[f].get(name):  # static import
                imp = imports[f][name]
                if imp[0]:
                    sid = next((i for q, i in syms_by_file_qual.get(imp[0], {}).items() if q.endswith("." + name)), None)
                    rid, how = (sid, "verified-source") if sid else (None, "unresolved")
                else:
                    ext, how = imp[2], "external"
        else:
            head = recv.split(".")[0]
            if rtype and rtype.startswith("chain:"):  # a.b().c(): only the chain's root type is known
                root_t = rtype[6:]
                dd, tq, extmod = type_scope(f, root_t)
                if extmod:
                    ext, how = extmod, "external"
                elif root_t.split(".")[-1] in JAVA_LANG:
                    how = "builtin"
            elif rtype:
                dd, tq, extmod = type_scope(f, rtype)
                rid, how = method_of(dd, tq, name, argc)
                how = how or "unresolved"
                if rid is None and extmod:
                    ext, how = extmod, "external"
                elif rid is None and tq.split(".")[-1] in JAVA_LANG:
                    how = "builtin"
            elif lang == "go" and head == recv and head in imports[f]:
                imp = imports[f][head]
                if imp[0]:
                    sid = by_dir.get(posixpath.dirname(imp[0]), {}).get(name)
                    rid, how = (sid, "verified-source") if sid else (None, "unresolved")
                else:
                    ext, how = imp[2], "external"
            elif lang == "java" and recv[:1].isupper() and "." not in recv:  # static call Type.method()
                dd, tq, extmod = type_scope(f, recv)
                rid, how = method_of(dd, tq, name, argc)
                how = how or "unresolved"
                if rid is None and extmod:
                    ext, how = extmod, "external"
                elif rid is None and recv in JAVA_LANG:
                    how = "builtin"
            if rid is None and how == "unresolved":
                ids = method_idx.get(name, [])
                if len(ids) == 1 and len(name) > 3:
                    rid, how = ids[0], "structurally-inferred"
        stats[how] += 1
        updates.append((rid, how, ext, c["id"]))
    return updates, dict(stats)


def go_handler(f: str, h: str, syms_by_file_qual: dict, langs: dict, imports_of: dict):
    """Route handler expression -> symbol id for Go: `createUser`, `handlers.Create`, `h.Create`, `mw.Auth(next)`."""
    head = h.split("(")[0].strip().lstrip("&")
    d = posixpath.dirname(f)
    same_pkg = {}
    for p, lg in langs.items():
        if lg == "go" and posixpath.dirname(p) == d:
            same_pkg.update(syms_by_file_qual.get(p, {}))
    if head in same_pkg:
        return same_pkg[head]
    parts = head.split(".")
    if len(parts) == 2:
        imp = imports_of.get(f, {}).get(parts[0])
        if imp and imp[0]:
            dd = posixpath.dirname(imp[0])
            for p, lg in langs.items():
                if lg == "go" and posixpath.dirname(p) == dd and parts[1] in syms_by_file_qual.get(p, {}):
                    return syms_by_file_qual[p][parts[1]]
        cands = [sid for p, lg in langs.items() if lg == "go" for q, sid in syms_by_file_qual.get(p, {}).items()
                 if q.endswith("." + parts[1]) and "." in q]
        if len(cands) == 1:  # method value on a handler struct (h.Create) — unique method name
            return cands[0]
    return None


def test_links(db, langs: dict, roles: dict) -> list:
    """Go: _test.go files test their own package (no import needed). Java: src/test/... mirrors src/main/..."""
    links = []
    go_src = defaultdict(list)
    for p, lg in langs.items():
        if lg == "go" and roles.get(p) == "source":
            go_src[posixpath.dirname(p)].append(p)
    java_src = {}
    for p, lg in langs.items():
        if lg == "java" and roles.get(p) == "source":
            java_src[re.sub(r"^.*?src/main/java/", "", p)] = p
    for p, lg in langs.items():
        if roles.get(p) != "test":
            continue
        if lg == "go":
            for s in go_src.get(posixpath.dirname(p), []):
                links.append((p, s, "same-package", "verified-source"))
        elif lg == "java":
            rel = re.sub(r"^.*?src/test/java/", "", p)
            tgt = re.sub(r"(Tests?|IT|IntegrationTest)\.java$", ".java", rel)
            if tgt in java_src:
                links.append((p, java_src[tgt], "mirrored-path", "verified-source"))
    return links
