"""Go and Java facts via Tree-sitter (enterprise back-ends: net/http, Gin, Echo, Chi, Fiber; Spring MVC/WebFlux, JAX-RS).

Same FileFacts as the JS/Python parsers. Calls additionally carry `rtype`, the *declared* static type of the receiver
when the parser can read it (method receiver fields, parameters, Java fields/locals) — this is how
`userService.create()` in a Spring controller resolves to `UserService.create` without a compiler. Without the
grammar wheels (`pip install tree-sitter-go tree-sitter-java`) these languages stay inventory-only.
"""
from __future__ import annotations

import os
import re

from .base import Call, Control, FileFacts, Import, Route, Symbol, body_hash, classify_outcome, short

_LANG: dict = {}


def language(lang: str):
    if os.environ.get("CT_NO_TREE_SITTER"):
        return None
    if lang in _LANG:
        return _LANG[lang]
    try:
        from tree_sitter import Language
        if lang == "go":
            import tree_sitter_go as m
        else:
            import tree_sitter_java as m
        L = Language(m.language())
    except Exception:
        L = None
    _LANG[lang] = L
    return L


def available(lang: str) -> bool:
    return language(lang) is not None


def _t(n) -> str:
    return n.text.decode("utf-8", "replace") if n is not None else ""


def _ln(n) -> int:
    return n.start_point[0] + 1


def _end(n) -> int:
    return n.end_point[0] + 1


def _sig(n) -> str:
    txt = _t(n)
    i = txt.find("{")
    return short(txt[:i] if i > 0 else txt.split("\n", 1)[0], 200)


def _str(n) -> str | None:
    if n is None:
        return None
    if n.type in ("interpreted_string_literal", "raw_string_literal", "string_literal"):
        s = _t(n)
        return s[1:-1] if len(s) >= 2 else s
    return None


def _walk(n):
    stack = [n]
    while stack:
        x = stack.pop()
        yield x
        stack.extend(reversed(x.children))


def _base_type(txt: str) -> str | None:
    """'*pkg.UserRepo' / '[]User' / 'List<User>' / 'Repo[T]' -> 'pkg.UserRepo' / None / 'List' / 'Repo'."""
    t = txt.strip().lstrip("*&").strip()
    if not t or t.startswith(("[]", "map[", "chan ", "func", "...")):
        return None
    t = re.split(r"[<\[]", t, maxsplit=1)[0].strip()
    return t if re.fullmatch(r"[A-Za-z_][\w.]*", t) else None


# ----------------------------------------------------------------------------------------------- outcomes
_GO_FAIL_STATUS = re.compile(r"Status(BadRequest|Unauthorized|PaymentRequired|Forbidden|NotFound|MethodNotAllowed|Conflict|Gone|"
                             r"UnprocessableEntity|TooManyRequests|InternalServerError|NotImplemented|BadGateway|"
                             r"ServiceUnavailable|GatewayTimeout|RequestEntityTooLarge|UnsupportedMediaType)\b")
_GO_OK_STATUS = re.compile(r"Status(OK|Created|Accepted|NoContent|Found|MovedPermanently|SeeOther|TemporaryRedirect)\b")


def _go_outcome(kind: str, text: str) -> str:
    if kind in ("throw", "panic"):
        return "failure"
    if kind in ("return", "respond"):
        if _GO_FAIL_STATUS.search(text) or re.search(r"\b[45]\d\d\b", text):
            return "failure"
        if kind == "return":
            vals = text[len("return"):].strip()
            if not vals:
                return "neutral"  # bare return: the outcome was the response written just before
            if re.search(r"(^|,\s*)(err\w*|\w*Err\w*|errors\.New\(|fmt\.Errorf\()", vals) and not re.search(r",\s*nil$", vals):
                return "failure"
        return "success"
    return "neutral"


def _java_outcome(kind: str, text: str) -> str:
    if kind == "throw":
        return "failure"
    if kind == "return" and re.search(r"\b(badRequest|notFound|unprocessableEntity|internalServerError|status\(\s*(HttpStatus\.)?(BAD_REQUEST|"
                                      r"UNAUTHORIZED|FORBIDDEN|NOT_FOUND|CONFLICT|INTERNAL_SERVER_ERROR|[45]\d\d))", text):
        return "failure"
    return classify_outcome(kind, text)


# ----------------------------------------------------------------------------------------------------- Go
GO_ROUTER_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "Any", "Get", "Post", "Put", "Patch",
                     "Delete", "Head", "Options", "All", "Handle", "HandleFunc", "Match", "Method", "MethodFunc"}


def parse_go(path: str, text: str) -> FileFacts:
    L = language("go")
    if L is None:
        return FileFacts(parser="none", errors=["tree-sitter-go not installed"])
    from tree_sitter import Parser
    src = text.encode("utf-8", "replace")
    tree = Parser(L).parse(src)
    f = FileFacts(parser="tree-sitter-go")
    root = tree.root_node
    pkg = next((_t(c.child_by_field_name("name") or c.named_children[0]) for c in root.children if c.type == "package_clause"), "")
    struct_fields: dict = {}  # Type -> {field: type}
    # pass 1: declarations
    for n in root.children:
        if n.type == "import_declaration":
            for spec in (x for x in _walk(n) if x.type == "import_spec"):
                p = _str(spec.child_by_field_name("path"))
                if p is None:
                    continue
                alias = spec.child_by_field_name("name")
                a = _t(alias) if alias is not None else None
                if a == "_":
                    continue
                segs = p.split("/")
                local = a or (segs[-2] if re.fullmatch(r"v\d+", segs[-1]) and len(segs) > 1 else segs[-1]).replace("-", "_")
                f.imports.append(Import(_ln(spec), p, [["*", "*" if a == "." else local]], "go"))
        elif n.type == "type_declaration":
            for spec in (x for x in n.named_children if x.type in ("type_spec", "type_alias")):
                name = _t(spec.child_by_field_name("name"))
                ty = spec.child_by_field_name("type")
                kind = "class" if ty is not None and ty.type == "struct_type" else "interface" if ty is not None and ty.type == "interface_type" else "type"
                f.symbols.append(Symbol(name, name, kind, _ln(spec), _end(spec), short(_t(spec).split("\n")[0], 200),
                                        name[:1].isupper(), None, body_hash(_t(spec))))
                if ty is not None and ty.type == "struct_type":
                    fields = {}
                    for fd in (x for x in _walk(ty) if x.type == "field_declaration"):
                        ft = fd.child_by_field_name("type")
                        bt = _base_type(_t(ft)) if ft is not None else None
                        for nm in fd.children_by_field_name("name"):
                            if bt:
                                fields[_t(nm)] = bt
                        if not fd.children_by_field_name("name") and bt:  # embedded field
                            fields[bt.split(".")[-1]] = bt
                    struct_fields[name] = fields
                if ty is not None and ty.type == "interface_type":
                    for m in (x for x in _walk(ty) if x.type in ("method_spec", "method_elem")):
                        mn = m.child_by_field_name("name")
                        if mn is not None:
                            f.symbols.append(Symbol(_t(mn), f"{name}.{_t(mn)}", "method", _ln(m), _end(m), short(_t(m), 200),
                                                    _t(mn)[:1].isupper(), name, body_hash(_t(m))))
    # pass 2: functions & bodies
    for n in root.children:
        if n.type not in ("function_declaration", "method_declaration"):
            continue
        name = _t(n.child_by_field_name("name"))
        recv_var, recv_type = None, None
        if n.type == "method_declaration":
            rp = n.child_by_field_name("receiver")
            pd = next((x for x in rp.named_children if x.type == "parameter_declaration"), None) if rp is not None else None
            if pd is not None:
                nm = pd.child_by_field_name("name")
                recv_var = _t(nm) if nm is not None else None
                recv_type = _base_type(_t(pd.child_by_field_name("type")))
            qual = f"{recv_type}.{name}" if recv_type else name
            f.symbols.append(Symbol(name, qual, "method", _ln(n), _end(n), _sig(n), name[:1].isupper(), recv_type, body_hash(_t(n))))
        else:
            qual = name
            f.symbols.append(Symbol(name, qual, "function", _ln(n), _end(n), _sig(n), name[:1].isupper(), None, body_hash(_t(n))))
            if name == "main" and pkg == "main":
                f.entry_reasons.append(f"func main() in package main (line {_ln(n)})")
        types = {}
        params = n.child_by_field_name("parameters")
        for pd in (x for x in (params.named_children if params is not None else []) if x.type == "parameter_declaration"):
            bt = _base_type(_t(pd.child_by_field_name("type")))
            for nm in pd.children_by_field_name("name"):
                if bt:
                    types[_t(nm)] = bt
        body = n.child_by_field_name("body")
        if body is not None:
            _go_body(f, body, qual, recv_var, recv_type, types, struct_fields)
    # routes registered at top level / in main / in setup functions
    _go_routes(f, root)
    for line, name in _env(text, r"os\.(?:Getenv|LookupEnv)\(\s*\"([A-Za-z_][A-Za-z0-9_]*)\""):
        f.env_vars.append([line, name])
    return f


def _go_body(f: FileFacts, body, qual, recv_var, recv_type, types, struct_fields):
    for x in _walk(body):
        t = x.type
        if t in ("func_literal",):
            continue
        if t == "short_var_declaration" or t == "var_spec":
            left = x.child_by_field_name("left") or x.child_by_field_name("name")
            right = x.child_by_field_name("right") or x.child_by_field_name("value")
            ty = x.child_by_field_name("type")
            if ty is not None and left is not None:
                bt = _base_type(_t(ty))
                if bt:
                    types[_t(left).split(",")[0].strip()] = bt
            elif left is not None and right is not None:
                m = re.match(r"^&?([A-Z]\w*(?:\.[A-Z]\w*)?)\s*\{", _t(right)) or re.match(r"^(?:\w+\.)?New([A-Z]\w*)\(", _t(right))
                if m:
                    types[_t(left).split(",")[0].strip()] = m.group(1)
        elif t == "call_expression":
            fn = x.child_by_field_name("function")
            if fn is None:
                continue
            line = _ln(x)
            if fn.type == "identifier":
                nm = _t(fn)
                if nm == "panic":
                    f.controls.append(Control(line, qual, "throw", short(_t(x)), "failure"))
                f.calls.append(Call(line, qual, nm, nm, None))
            elif fn.type == "selector_expression":
                op, fld = fn.child_by_field_name("operand"), fn.child_by_field_name("field")
                nm, recv = _t(fld), _t(op)
                rtype = None
                if op.type == "identifier":
                    if recv == recv_var:
                        rtype = recv_type
                    elif recv in types:
                        rtype = types[recv]
                elif op.type == "selector_expression":
                    o2, f2 = op.child_by_field_name("operand"), op.child_by_field_name("field")
                    if o2 is not None and o2.type == "identifier" and _t(o2) == recv_var and recv_type:
                        rtype = struct_fields.get(recv_type, {}).get(_t(f2))
                    elif o2 is not None and o2.type == "identifier" and _t(o2) in types:
                        rtype = struct_fields.get(types[_t(o2)], {}).get(_t(f2))
                call = Call(line, qual, short(_t(fn), 120), nm, recv if op.type in ("identifier", "selector_expression") else None)
                call.rtype = rtype
                f.calls.append(call)
                txt = _t(x)
                if nm in ("Error",) and recv == "http":
                    f.controls.append(Control(line, qual, "respond", short(txt), "failure"))
                elif nm in ("JSON", "String", "XML", "HTML", "AbortWithStatus", "AbortWithStatusJSON", "Status", "NoContent",
                            "Redirect", "WriteHeader", "SendStatus", "SendString") and op.type in ("identifier", "selector_expression"):
                    f.controls.append(Control(line, qual, "respond", short(txt), _go_outcome("respond", txt)))
        elif t == "if_statement":
            cond = x.child_by_field_name("condition")
            init = x.child_by_field_name("initializer")
            text = ("if " + (_t(init) + "; " if init is not None else "") + _t(cond)) if cond is not None else "if"
            f.controls.append(Control(_ln(x), qual, "if", short(text), "neutral"))
        elif t == "return_statement":
            txt = short(_t(x))
            f.controls.append(Control(_ln(x), qual, "return", txt, _go_outcome("return", txt)))


_ROUTER_TYPE = re.compile(r"(Router|RouterGroup|IRouter|IRoutes|Group|Engine|Echo|App|ServeMux|Mux)\b")


def _go_routes(f: FileFacts, root):
    """Routes per function scope. Group prefixes (`v1 := r.Group("/api")`) apply inside the function; a router passed
    to a register function (`users.Register(v1.Group("/users"))`) becomes a `mount` the resolver applies to the routes
    registered on that function's router parameter (router = "fn:<Func>:<param>")."""
    scopes = [(None, root, set())]
    for n in root.children:
        if n.type in ("function_declaration", "method_declaration"):
            name = _t(n.child_by_field_name("name"))
            qual = name
            if n.type == "method_declaration":
                rp = n.child_by_field_name("receiver")
                pd = next((x for x in rp.named_children if x.type == "parameter_declaration"), None) if rp is not None else None
                rt = _base_type(_t(pd.child_by_field_name("type"))) if pd is not None else None
                qual = f"{rt}.{name}" if rt else name
            params = set()
            ps = n.child_by_field_name("parameters")
            for pd in (x for x in (ps.named_children if ps is not None else []) if x.type == "parameter_declaration"):
                if _ROUTER_TYPE.search(_t(pd.child_by_field_name("type"))):
                    params |= {_t(nm) for nm in pd.children_by_field_name("name")}
            scopes.append((qual, n, params))
    for qual, node, params in scopes:
        if qual is None:  # package-level var blocks only
            body_nodes = [c for c in node.children if c.type in ("var_declaration",)]
        else:
            body_nodes = [node.child_by_field_name("body")]
        groups = {}

        def prefix_of(expr_node, groups=groups):
            """'/api/users' for `v1.Group("/users")` (v1 = /api) or for a known group variable."""
            if expr_node is None:
                return None
            if expr_node.type == "identifier":
                return groups.get(_t(expr_node))
            if expr_node.type == "call_expression":
                fn = expr_node.child_by_field_name("function")
                if fn is not None and fn.type == "selector_expression" and _t(fn.child_by_field_name("field")) in ("Group", "PathPrefix", "Route"):
                    args = expr_node.child_by_field_name("arguments")
                    p = _str(args.named_children[0]) if args is not None and args.named_children else None
                    base = groups.get(_t(fn.child_by_field_name("operand")), "")
                    return (base or "") + (p or "") if p is not None else None
            return None

        for body in body_nodes:
            if body is None:
                continue
            for x in _walk(body):
                if x.type == "short_var_declaration":
                    right, left = x.child_by_field_name("right"), x.child_by_field_name("left")
                    val = right.named_children[0] if right is not None and right.named_children else None
                    pre = prefix_of(val) if val is not None and val.type == "call_expression" else None
                    if pre is not None and left is not None:
                        groups[_t(left)] = pre
                    continue
                if x.type != "call_expression":
                    continue
                fn = x.child_by_field_name("function")
                args = x.child_by_field_name("arguments")
                a = args.named_children if args is not None else []
                if fn is None:
                    continue
                # mount: register function receiving a router/group
                if a and fn.type in ("selector_expression", "identifier") and (fn.type == "identifier" or
                                                                               _t(fn.child_by_field_name("field")) not in GO_ROUTER_METHODS | {"Group", "Use", "PathPrefix", "Route"}):
                    for arg in a:
                        pre = prefix_of(arg)
                        if pre is not None:
                            f.routes.append(Route(_ln(x), "go-router", "USE", pre or "/", [short(_t(fn), 120)],
                                                  f"fn:{qual}:{_t(arg).split('.')[0]}" if qual else "", "mount"))
                            break
                if fn.type != "selector_expression":
                    continue
                meth = _t(fn.child_by_field_name("field"))
                if meth not in GO_ROUTER_METHODS or not a:
                    continue
                router = _t(fn.child_by_field_name("operand"))
                p = _str(a[0])
                hstart = 1
                method = meth.upper() if meth.upper() in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS") else "ALL"
                if meth in ("Method", "MethodFunc", "Match") and len(a) >= 2 and _str(a[0]) is not None:  # chi r.Method("GET", "/x", h)
                    method, p, hstart = _str(a[0]).upper(), _str(a[1]), 2
                on_param = router in params
                if p is None or not (p.startswith("/") or re.match(r"^[A-Z]+ /", p) or (p == "" and (on_param or router in groups))):
                    continue
                if re.match(r"^[A-Z]+ /", p):  # Go 1.22 ServeMux "POST /items/{id}"
                    method, p = p.split(" ", 1)
                par = x.parent
                if par is not None and par.type == "selector_expression" and _t(par.child_by_field_name("field")) == "Methods":
                    mc = par.parent
                    margs = mc.child_by_field_name("arguments") if mc is not None else None
                    ms = [_str(m) for m in (margs.named_children if margs is not None else []) if _str(m)]
                    if ms:
                        method = ms[0].upper()
                framework = "net/http" if router in ("http", "mux") or meth in ("HandleFunc", "Handle") else "go-router"
                handlers = [short(_t(h), 120) for h in a[hstart:]]
                rname = f"fn:{qual}:{router}" if on_param else router
                f.routes.append(Route(_ln(x), framework, method, (groups.get(router, "") + p) or "/", handlers, rname, "route"))


# --------------------------------------------------------------------------------------------------- Java
SPRING_MAPPINGS = {"GetMapping": "GET", "PostMapping": "POST", "PutMapping": "PUT", "PatchMapping": "PATCH",
                   "DeleteMapping": "DELETE", "RequestMapping": "ALL"}
JAXRS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}


def _annotations(n) -> list:
    mods = next((c for c in n.children if c.type == "modifiers"), None)
    out = []
    for a in (mods.named_children if mods is not None else []):
        if a.type in ("annotation", "marker_annotation"):
            name = _t(a.child_by_field_name("name")).split(".")[-1]
            args = a.child_by_field_name("arguments")
            out.append((name, args, a))
    return out


def _ann_path(args) -> tuple[str | None, str | None]:
    """(path, method) from @GetMapping("/x") / @RequestMapping(value="/x", method=RequestMethod.POST) / @Path("/x")."""
    if args is None:
        return "", None
    path, method = None, None
    for c in args.named_children:
        if c.type == "string_literal":
            path = path or _str(c)
        elif c.type == "element_value_pair":
            k, v = _t(c.child_by_field_name("key")), c.child_by_field_name("value")
            if k in ("value", "path"):
                s = _str(v) if v is not None and v.type == "string_literal" else next(
                    (_str(y) for y in _walk(v) if y.type == "string_literal"), None) if v is not None else None
                path = path or s
            elif k == "method" and v is not None:
                m = re.search(r"\b(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\b", _t(v))
                method = m.group(1) if m else None
        elif c.type == "element_value_array_initializer":
            path = path or next((_str(y) for y in c.named_children if y.type == "string_literal"), None)
    return (path if path is not None else ""), method


def parse_java(path: str, text: str) -> FileFacts:
    L = language("java")
    if L is None:
        return FileFacts(parser="none", errors=["tree-sitter-java not installed"])
    from tree_sitter import Parser
    tree = Parser(L).parse(text.encode("utf-8", "replace"))
    f = FileFacts(parser="tree-sitter-java")
    root = tree.root_node
    for n in root.children:
        if n.type == "import_declaration":
            body = _t(n).replace("import", "", 1).replace(";", "").strip()
            static = body.startswith("static ")
            body = body.replace("static ", "", 1).strip()
            if body.endswith(".*"):
                f.imports.append(Import(_ln(n), body[:-2], [["*", "*"]], "java"))
            else:
                last = body.split(".")[-1]
                mod = body.rsplit(".", 1)[0] if static else body
                f.imports.append(Import(_ln(n), mod, [[last, last]], "java-static" if static else "java"))
    for n in _walk(root):
        if n.type in ("class_declaration", "interface_declaration", "enum_declaration", "record_declaration"):
            _java_type(f, n)
    for line, name in _env(text, r"System\.getenv\(\s*\"([A-Za-z_][A-Za-z0-9_]*)\""):
        f.env_vars.append([line, name])
    for line, name in _env(text, r"@Value\(\s*\"\$\{([A-Za-z_][\w.\-]*)"):
        f.env_vars.append([line, name])
    return f


def _outer_names(n) -> list:
    names = []
    p = n.parent
    while p is not None:
        if p.type in ("class_declaration", "interface_declaration", "enum_declaration", "record_declaration"):
            names.append(_t(p.child_by_field_name("name")))
        p = p.parent
    return list(reversed(names))


def _java_type(f: FileFacts, n):
    name = _t(n.child_by_field_name("name"))
    outer = _outer_names(n)
    qual = ".".join(outer + [name])
    kind = {"class_declaration": "class", "interface_declaration": "interface", "enum_declaration": "enum",
            "record_declaration": "class"}[n.type]
    mods = next((c for c in n.children if c.type == "modifiers"), None)
    public = mods is not None and "public" in _t(mods).split()
    f.symbols.append(Symbol(name, qual, kind, _ln(n), _end(n), _sig(n), public, ".".join(outer) or None, body_hash(_t(n))))
    anns = _annotations(n)
    prefix = ""
    for an, args, _ in anns:
        if an in ("RequestMapping", "Path"):
            prefix = _ann_path(args)[0] or ""
    body = n.child_by_field_name("body")
    if body is None:
        return
    fields = {}
    for c in body.named_children:
        if c.type == "field_declaration":
            bt = _base_type(_t(c.child_by_field_name("type")))
            for d in c.children_by_field_name("declarator"):
                if bt:
                    fields[_t(d.child_by_field_name("name"))] = bt
    counts = {}
    for c in body.named_children:
        if c.type in ("method_declaration", "constructor_declaration"):
            nm = _t(c.child_by_field_name("name"))
            counts[nm] = counts.get(nm, 0) + 1
    for c in body.named_children:
        if c.type in ("method_declaration", "constructor_declaration"):
            mname = _t(c.child_by_field_name("name"))
            params = c.child_by_field_name("parameters")
            argc = len([p for p in (params.named_children if params is not None else [])
                        if p.type in ("formal_parameter", "spread_parameter")])
            # overloads get distinct qualnames (Owner.getPet(1), Owner.getPet(2)) so their bodies never mix
            mq = f"{qual}.{mname}" if counts.get(mname, 0) < 2 else f"{qual}.{mname}({argc})"
            mmods = next((x for x in c.children if x.type == "modifiers"), None)
            mtxt = _t(mmods) if mmods is not None else ""
            f.symbols.append(Symbol(mname, mq, "method", _ln(c), _end(c), _sig(c), "public" in mtxt.split() or kind == "interface",
                                    qual, body_hash(_t(c))))
            if mname == "main" and "static" in mtxt.split():
                f.entry_reasons.append(f"public static void main in {qual} (line {_ln(c)})")
            types = dict(fields)
            for p in (params.named_children if params is not None else []):
                if p.type in ("formal_parameter", "spread_parameter"):
                    bt = _base_type(_t(p.child_by_field_name("type")))
                    pn = p.child_by_field_name("name")
                    if bt and pn is not None:
                        types[_t(pn)] = bt
            for an, args, anode in _annotations(c):
                method = SPRING_MAPPINGS.get(an)
                if method or an in JAXRS:
                    p, m2 = _ann_path(args) if method else ("", None)
                    if an in JAXRS:
                        sub = next((_ann_path(a2)[0] for a3, a2, _ in _annotations(c) if a3 == "Path"), "")
                        method, p = an, sub
                    full = "/" + "/".join(s for s in (prefix.strip("/"), (p or "").strip("/")) if s)
                    f.routes.append(Route(_ln(anode), "jax-rs" if an in JAXRS else "spring", m2 or method, full, [mq], qual, "route"))
            mb = c.child_by_field_name("body")
            if mb is not None:
                _java_body(f, mb, mq, qual, types)


def _java_body(f: FileFacts, body, mq, cls, types):
    for x in _walk(body):
        t = x.type
        if t == "local_variable_declaration":
            bt = _base_type(_t(x.child_by_field_name("type")))
            for d in x.children_by_field_name("declarator"):
                nm = d.child_by_field_name("name")
                if nm is None:
                    continue
                if bt and bt != "var":
                    types[_t(nm)] = bt
                else:
                    v = d.child_by_field_name("value")
                    m = re.match(r"^new\s+([A-Z][\w.]*)", _t(v)) if v is not None else None
                    if m:
                        types[_t(nm)] = m.group(1)
        elif t == "method_invocation":
            nm = _t(x.child_by_field_name("name"))
            obj = x.child_by_field_name("object")
            line = _ln(x)
            al = x.child_by_field_name("arguments")
            argc = len(al.named_children) if al is not None else 0
            if obj is None:
                call = Call(line, mq, nm, nm, None)
                call.rtype = f"#{argc}"
                f.calls.append(call)
                continue
            o = _t(obj)
            rtype = None
            if obj.type == "this":
                rtype = cls
                recv = "this"
            elif obj.type == "identifier":
                recv = o
                rtype = types.get(o)
            elif obj.type == "field_access" and _t(obj.child_by_field_name("object")) == "this":
                recv = o
                rtype = types.get(_t(obj.child_by_field_name("field")))
            else:
                recv = o if len(o) <= 80 and "\n" not in o else None
                head = re.match(r"^(?:this\.)?([A-Za-z_]\w*)", o)
                if head and obj.type in ("method_invocation", "field_access", "array_access"):
                    rtype = "chain:" + (types.get(head.group(1)) or head.group(1))  # type of the chain's root
            call = Call(line, mq, short(f"{o}.{nm}" if len(o) <= 80 else nm, 120), nm, recv)
            call.rtype = f"{rtype or ''}#{argc}"  # declared receiver type + argument count (overload choice)
            f.calls.append(call)
        elif t == "object_creation_expression":
            ty = _base_type(_t(x.child_by_field_name("type")))
            if ty:
                al = x.child_by_field_name("arguments")
                call = Call(_ln(x), mq, f"new {ty}", ty.split(".")[-1], None)
                call.rtype = f"#{len(al.named_children) if al is not None else 0}"
                f.calls.append(call)
        elif t == "if_statement":
            cond = x.child_by_field_name("condition")
            f.controls.append(Control(_ln(x), mq, "if", short("if " + _t(cond)), "neutral"))
        elif t == "return_statement":
            txt = short(_t(x).rstrip(";"))
            f.controls.append(Control(_ln(x), mq, "return", txt, _java_outcome("return", txt)))
        elif t == "throw_statement":
            f.controls.append(Control(_ln(x), mq, "throw", short(_t(x).rstrip(";")), "failure"))
        elif t == "catch_clause":
            f.controls.append(Control(_ln(x), mq, "catch", short(_t(x).split("{")[0]), "failure"))


def _env(text: str, pattern: str):
    rx = re.compile(pattern)
    for i, line in enumerate(text.splitlines(), 1):
        for m in rx.finditer(line):
            yield i, m.group(1)
