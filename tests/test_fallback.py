"""The regex fallback used when tree-sitter is not installed (forced here with CT_NO_TREE_SITTER=1)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from codebase_tutor.parsers.js_parser import _block_end, _heuristic, _mask  # noqa: E402


@pytest.fixture
def fallback(monkeypatch):
    monkeypatch.setenv("CT_NO_TREE_SITTER", "1")


def test_fallback_scan_warns_and_says_how_to_fix(js_repo, run_ct, fallback):
    s = run_ct(js_repo, "scan", "--quiet")
    assert [w["code"] for w in s["warnings"]] == ["tree-sitter-missing"]
    assert "requirements.txt" in s["warnings"][0]["detail"]
    assert "WARNING:" in run_ct(js_repo, "scan", "--text", "--quiet")
    lim = {x["code"] for x in run_ct(js_repo, "overview")["limitations"]}
    assert "tree-sitter-missing" in lim


def test_fallback_routes_mounts_and_trace(js_repo, run_ct, fallback):
    run_ct(js_repo, "scan", "--quiet")
    routes = {(r["method"], r["full_path"]): r for r in run_ct(js_repo, "routes")["routes"]}
    assert routes[("USE", "/api/auth")]["kind"] == "mount"
    assert routes[("POST", "/api/auth/login")]["handlers"] == ["login"]
    assert routes[("POST", "/api/auth/logout")]["handlers"] == ["requireAuth", "logout"]
    flow = run_ct(js_repo, "trace", "POST /api/auth/login")
    texts = [s["text"] for s in flow["steps"]]
    assert any("enter login" in t for t in texts)
    assert any("enter User.findByEmail" in t for t in texts)
    assert any("enter signToken" in t for t in texts)
    assert any("jwt.sign" in t for t in texts)
    assert sum(1 for s in flow["steps"] if s["outcome"] == "failure") == 3      # 400, 401, 401
    assert flow["verification"] != "verified-source"                            # honest: regex-derived
    assert flow["heuristic_files"] and "without tree-sitter" in flow["text"]


def test_fallback_symbols_have_real_end_lines_and_methods(js_repo, run_ct, fallback):
    run_ct(js_repo, "scan", "--quiet")
    login = run_ct(js_repo, "symbol", "login")["symbol"]
    assert (login["start_line"], login["end_line"]) == (5, 20)
    m = run_ct(js_repo, "symbol", "User.findByEmail")["symbol"]
    assert (m["kind"], m["start_line"], m["end_line"]) == ("method", 2, 4)
    callers = run_ct(js_repo, "callers", "signToken")["callers"]
    assert [(c["file"], c["line"], c["caller"]) for c in callers] == [("src/controllers/auth.controller.js", 18, "login")]
    env = {e["name"] for e in run_ct(js_repo, "overview")["env_var_names"]}
    assert {"JWT_SECRET", "PORT"} <= env


def test_installing_tree_sitter_later_reparses_automatically(js_repo, run_ct, monkeypatch):
    monkeypatch.setenv("CT_NO_TREE_SITTER", "1")
    run_ct(js_repo, "scan", "--quiet")
    monkeypatch.delenv("CT_NO_TREE_SITTER")
    pytest.importorskip("tree_sitter_javascript")
    s = run_ct(js_repo, "scan", "--quiet")
    assert s["reparsed_reason"] and "regex=none" in s["reparsed_reason"]
    assert s["coverage"]["by_language"]["javascript"]["partial"] == 0 and not s["warnings"]
    # a query command also refreshes when only the parser changed (no file edits)
    monkeypatch.setenv("CT_NO_TREE_SITTER", "1")
    run_ct(js_repo, "symbol", "login")
    assert run_ct(js_repo, "overview")["coverage"]["by_language"]["javascript"]["partial"] == 8


# ---- unit checks on the heuristic extractor ---------------------------------------------------------------

def test_block_end_skips_strings_comments_and_params():
    src = "function f(a = {}) {\n  const s = '}';\n  // }\n  /* } */\n  return `${a}}`;\n}\nfunction g() {}\n"
    f = _heuristic("x.js", src)
    spans = {s.qualname: (s.start, s.end) for s in f.symbols}
    assert spans == {"f": (1, 6), "g": (7, 7)}
    assert _block_end("const h = (x) => x * 2;\nfoo();", 10) == len("const h = (x) => x * 2;")


def test_heuristic_calls_ignore_strings_definitions_and_keywords():
    src = ("class A {\n  static async load(id) {\n    if (id) { return db.find(id); }\n    log('call(me)');\n  }\n}\n"
           "function run() {\n  // skip(this)\n  return new A().load(1);\n}\nmodule.exports = { A, run };\n")
    f = _heuristic("x.js", src)
    calls = {(c.line, c.expr) for c in f.calls}
    assert (3, "db.find") in calls and (4, "log") in calls
    assert not any(c.expr in ("if", "load", "call", "skip", "return") for c in f.calls)
    assert {c.caller for c in f.calls if c.line == 3} == {"A.load"}
    assert {s.qualname: s.kind for s in f.symbols} == {"A": "class", "A.load": "method", "run": "function"}
    assert ["A", "A"] in f.exports and ["run", "run"] in f.exports
    assert "'call(me)'" not in _mask(src) and _mask(src).count("\n") == src.count("\n")


def test_heuristic_imports_and_routes():
    src = ("import express, { Router as R } from 'express';\nimport * as h from './h';\n"
           "const { a, b: c } = require('./lib');\nconst d = require('./d').x;\n"
           "app.use('/api', require('./routes'));\nrouter.get('/x/:id', auth, h.show);\napp.use(express.json());\n")
    f = _heuristic("x.js", src)
    imps = {i.module: i.names for i in f.imports}
    assert imps["express"] == [["Router", "R"], ["default", "express"]]
    assert imps["./h"] == [["*", "h"]]
    assert imps["./lib"] == [["a", "a"], ["b", "c"]] and imps["./d"] == [["x", "d"]]
    routes = {(r.method, r.path): r.handlers for r in f.routes}
    assert routes[("USE", "/api")] == ["require('./routes')"]
    assert routes[("GET", "/x/:id")] == ["auth", "h.show"]


def test_heuristic_ignores_code_inside_comments_and_strings():
    src = ('/**\n * Usage:\n *   import { cors } from "hono/cors"\n *   app.use(\'/api/*\', cors())\n'
           ' *   function example() {}\n */\nexport const cors = (opts) => {\n  const msg = "router.get(\'/fake\', x)";\n'
           '  return opts;\n};\n// const y = require("./nope")\n')
    f = _heuristic("cors.ts", src)
    assert not f.routes and not f.imports
    assert [s.qualname for s in f.symbols] == ["cors"]
    assert ["cors", "cors"] in f.exports


def test_heuristic_inline_handlers_match_tree_sitter_shape():
    src = ("function setup(app) {\n  app.get('/user/:id', auth, function (req, res) {\n    res.send(load(req.params.id));\n"
           "  });\n}\nrouter.post('/x', async (req, res) => {\n  res.json({ ok: true });\n});\n")
    f = _heuristic("a.js", src)
    syms = {s.qualname: (s.kind, s.start, s.end) for s in f.symbols}
    assert syms["handler:GET /user/:id@2#1"] == ("handler", 2, 4)
    assert syms["handler:POST /x@6"] == ("handler", 6, 8)
    routes = {(r.method, r.path): r.handlers for r in f.routes}
    assert routes[("GET", "/user/:id")] == ["auth", "handler:GET /user/:id@2#1"]
    calls = {(c.line, c.expr): c.caller for c in f.calls}
    assert calls[(3, "load")] == "handler:GET /user/:id@2#1"
    assert calls[(2, "app.get")] == "setup"                  # registration belongs to the enclosing function
    assert calls[(6, "router.post")] is None
    try:
        from codebase_tutor.parsers.js_parser import parse_js, tree_sitter_available
    except ImportError:
        return
    if tree_sitter_available():
        ts = parse_js("a.js", "javascript", src)
        assert {(r.method, r.path): r.handlers for r in ts.routes} == routes
        assert {s.qualname for s in ts.symbols if s.kind == "handler"} == {q for q in syms if q.startswith("handler:")}


def test_missing_typescript_grammar_only_is_reported(js_repo, run_ct, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from codebase_tutor import analyzer
    from codebase_tutor.parsers import js_parser
    (js_repo / "src" / "extra.ts").write_text("export function typed(x: number): number {\n  return x;\n}\n", encoding="utf-8")
    run_ct(js_repo, "scan", "--quiet")
    monkeypatch.setattr(js_parser, "tree_sitter_missing", lambda: ["typescript", "tsx"])
    from codebase_tutor.store import Store
    st = Store(js_repo / ".codebase-tutor" / "knowledge" / "index.db")
    try:
        w = analyzer.parser_warnings(st)
    finally:
        st.close()
    assert w and w[0]["detail"].startswith("1 JavaScript/TypeScript file(s)")
    assert "regex=typescript,tsx" in analyzer.parser_fingerprint()
