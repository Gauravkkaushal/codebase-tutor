"""Free-text search, `--text` output for every query command, change rendering, packaging and installer hints."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def names(res):
    return [s["qualname"] for s in res["symbols"]]


# ---- search -----------------------------------------------------------------------------------------------

def test_search_multi_word_question(js_repo, run_ct):
    run_ct(js_repo, "scan", "--quiet")
    for q in ("auth login", "how does login work?", "login kaise kaam karta hai", "Login"):
        res = run_ct(js_repo, "search", q)
        assert names(res)[0] == "login", q
        assert any(r["full_path"] == "/api/auth/login" for r in res["routes"]), q
    res = run_ct(js_repo, "search", "how does login work?")
    assert res["terms"] == ["login"]                     # question words dropped


def test_search_unquoted_words_and_ranking(js_repo, run_ct):
    run_ct(js_repo, "scan", "--quiet")
    res = run_ct(js_repo, "search", "auth", "login")      # no quotes needed
    assert res["query"] == "auth login" and names(res)[0] == "login"
    assert res["symbols"][0]["score"] >= max(s["score"] for s in res["symbols"])
    assert res["files"][-1] == "tests/auth.test.js"      # same word count: source files before tests
    assert "requireAuth" in names(res)                    # one-word matches are still listed, below


def test_search_compact_camel_and_snake(js_repo, run_ct):
    run_ct(js_repo, "scan", "--quiet")
    assert names(run_ct(js_repo, "search", "sign token"))[0] == "signToken"
    assert names(run_ct(js_repo, "search", "find by email"))[0] == "User.findByEmail"
    assert "src/services/token.js" in run_ct(js_repo, "search", "tokens")["files"]       # light stemming


def test_search_route_method_filter(js_repo, run_ct):
    run_ct(js_repo, "scan", "--quiet")
    res = run_ct(js_repo, "search", "POST /login")
    assert res["methods"] == ["POST"] and res["terms"] == ["/login"]
    assert [r["full_path"] for r in res["routes"]] == ["/api/auth/login"]
    assert not run_ct(js_repo, "search", "GET /login")["routes"]


def test_search_single_word_keeps_substring_semantics(js_repo, run_ct):
    run_ct(js_repo, "scan", "--quiet")
    assert names(run_ct(js_repo, "search", "Token")) == ["signToken"]
    assert not run_ct(js_repo, "search", "doesNotExistAnywhere")["symbols"]
    # only stop words: fall back to what was typed instead of returning nothing silently
    assert run_ct(js_repo, "search", "how")["terms"] == ["how"]


def test_search_underscore_and_percent_are_literal(py_repo, run_ct):
    (py_repo / "app" / "wild.py").write_text("def aXb():\n    return 1\n\n\ndef a_b():\n    return 2\n", encoding="utf-8")
    run_ct(py_repo, "scan", "--quiet")
    assert names(run_ct(py_repo, "search", "a_b")) == ["a_b"]         # '_' is not a LIKE wildcard
    assert not run_ct(py_repo, "search", "100%")["symbols"]


def test_search_python_repo_snake_case(py_repo, run_ct):
    run_ct(py_repo, "scan", "--quiet")
    assert names(run_ct(py_repo, "search", "login user"))[0] == "login_user"
    assert names(run_ct(py_repo, "search", "check the password"))[0] == "check_password"
    assert "Session.validate" in names(run_ct(py_repo, "search", "session validate"))[:1]


# ---- --text everywhere it is documented ----------------------------------------------------------------------

TEXT_COMMANDS = [
    ("scan",), ("overview",), ("search", "login"), ("symbol", "login"),
    ("evidence", "src/services/token.js", "3-5"), ("callers", "signToken"), ("callees", "login"), ("routes",),
    ("tests-for", "login"), ("trace", "POST /api/auth/login"), ("context", "login"), ("changes",),
]


@pytest.mark.parametrize("cmd", TEXT_COMMANDS, ids=lambda c: c[0])
def test_text_flag_supported_and_not_json(js_repo, run_ct, cmd):
    run_ct(js_repo, "scan", "--quiet")
    out = run_ct(js_repo, *cmd, "--text")
    assert isinstance(out, str) and out.strip(), cmd
    with pytest.raises(ValueError):
        json.loads(out)


def test_text_outputs_carry_evidence(js_repo, run_ct):
    run_ct(js_repo, "scan", "--quiet")
    ov = run_ct(js_repo, "overview", "--text")
    assert "Express" in ov and "src/server.js" in ov and "POST /api/auth/login — src/routes/auth.routes.js:5" in ov
    assert "JWT_SECRET" in ov and "Limitations:" in ov
    assert "src/controllers/auth.controller.js:18  login → signToken  [verified-source]" in \
        run_ct(js_repo, "callers", "signToken", "--text")
    assert "POST    /api/auth/login" in run_ct(js_repo, "routes", "--text")
    sc = run_ct(js_repo, "scan", "--text")
    assert "Snapshot:" in sc and "javascript:" in sc


def test_documented_text_commands_match_parser():
    """Every command the docs say takes --text really does (and vice versa)."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from codebase_tutor.cli import build_parser
    sub = next(a for a in build_parser()._actions if a.__class__.__name__ == "_SubParsersAction")
    have = {n for n, p in sub.choices.items() if any("--text" in a.option_strings for a in p._actions)}
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    line = skill[skill.index("add `--text` to"):].split(")", 1)[0]
    documented = {w.strip("`,. \n") for w in line.split("`")[1::2]} - {"--text"}
    assert documented == have


# ---- change intelligence rendering ---------------------------------------------------------------------------

def test_changes_text_shows_routes_and_contracts(js_repo, run_ct):
    run_ct(js_repo, "scan", "--quiet")
    c = js_repo / "src/controllers/auth.controller.js"
    c.write_text(c.read_text(encoding="utf-8").replace("Missing credentials", "Email and password required"))
    r = js_repo / "src/routes/auth.routes.js"
    r.write_text(r.read_text(encoding="utf-8") + "\nrouter.get('/me', requireAuth, login);\n")
    ch = run_ct(js_repo, "changes", "--no-save")
    assert any(x["path"] == "/api/auth/login" and x["because_of"] == "login" for x in ch["impact"]["routes_affected"])
    assert ch["summary"]["routes_affected"] >= 1
    txt = run_ct(js_repo, "changes", "--no-save", "--text")
    assert "reached by POST /api/auth/login — src/routes/auth.routes.js:5" in txt
    assert "Routes affected:" in txt
    assert "lines 5-20 → 5-20" in txt
    assert "+ route: GET /me" in txt


def test_changes_text_shows_signature_and_dependency_changes(js_repo, run_ct):
    run_ct(js_repo, "scan", "--quiet")
    t = js_repo / "src/services/token.js"
    t.write_text(t.read_text(encoding="utf-8").replace("function signToken(user) {", "function signToken(user, ttl) {"))
    pkg = js_repo / "package.json"
    data = json.loads(pkg.read_text(encoding="utf-8"))
    data.setdefault("dependencies", {})["zod"] = "^3.0.0"
    pkg.write_text(json.dumps(data, indent=2), encoding="utf-8")
    txt = run_ct(js_repo, "changes", "--no-save", "--text")
    assert "signature: function signToken(user)  →  function signToken(user, ttl)" in txt
    assert "Dependency changes:" in txt and "+zod@^3.0.0" in txt


# ---- packaging and installer ----------------------------------------------------------------------------------

@pytest.mark.skipif(shutil.which("npm") is None, reason="npm not installed")
def test_npm_package_has_no_bytecode_or_tests(tmp_path):
    pkg = tmp_path / "pkg"
    shutil.copytree(ROOT, pkg, ignore=shutil.ignore_patterns(".git", ".codebase-tutor", "node_modules"))
    cache = pkg / "scripts" / "codebase_tutor" / "__pycache__"
    cache.mkdir(exist_ok=True)
    (cache / "x.cpython-313.pyc").write_bytes(b"\0")
    out = subprocess.run(["npm", "pack", "--dry-run", "--json"], cwd=pkg, capture_output=True, text=True,
                         shell=os.name == "nt")
    assert out.returncode == 0, out.stderr
    files = [f["path"] for f in json.loads(out.stdout)[0]["files"]]
    assert "SKILL.md" in files and "scripts/ct.py" in files and "bin/codebase-tutor.js" in files
    assert not [f for f in files if "__pycache__" in f or f.endswith(".pyc")]
    assert not [f for f in files if f.startswith("tests/")]


def test_installer_points_pip_hint_at_installed_copy(tmp_path):
    env = dict(os.environ, HOME=str(tmp_path), USERPROFILE=str(tmp_path))
    # -S hides site-packages, so tree-sitter looks missing and the hint is printed
    r = subprocess.run([sys.executable, "-S", str(ROOT / "scripts" / "install_skill.py"), "--agent", "claude"],
                       capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode == 0, r.stderr
    dest = tmp_path / ".claude" / "skills" / "codebase-tutor" / "requirements.txt"
    assert str(dest) in r.stdout and dest.exists()
    assert "externally-managed-environment" in r.stdout


def test_search_short_words_and_handler_noise(js_repo, run_ct):
    r = js_repo / "src/routes/auth.routes.js"
    r.write_text(r.read_text(encoding="utf-8") + "\nrouter.get('/restricted', requireAuth, logout);\nrouter.get('/users/:id', login);\n")
    run_ct(js_repo, "scan", "--quiet")
    res = run_ct(js_repo, "search", "res json")
    paths = [x["full_path"] for x in res["routes"]]
    assert "/api/auth/restricted" not in paths          # 'res' is a whole word, not a prefix of 'restricted'
    assert "/" not in paths                             # app.use(express.json()) is not a 'res json' route
    assert [x["full_path"] for x in run_ct(js_repo, "search", "users id")["routes"]] == ["/api/auth/users/:id"]


def test_search_ranks_core_code_before_examples_and_tests(py_repo, run_ct):
    (py_repo / "examples").mkdir()
    (py_repo / "examples" / "login_user_demo.py").write_text("def login_user_demo():\n    return 1\n", encoding="utf-8")
    (py_repo / "tests" / "test_login_user_more.py").write_text("def test_login_user_twice():\n    assert True\n", encoding="utf-8")
    run_ct(py_repo, "scan", "--quiet")
    res = run_ct(py_repo, "search", "login user")
    order = names(res)
    assert order[0] == "login_user"
    assert order.index("login_user_demo") < order.index("test_login_user_twice")
    roles = [s["role"] for s in res["symbols"]]
    assert roles == sorted(roles, key=lambda r: r == "test")          # every test after every non-test


def test_search_terms_method_detection():
    sys.path.insert(0, str(ROOT / "scripts"))
    from codebase_tutor.graph import search_terms
    assert search_terms("POST /login") == (["/login"], {"POST"})
    assert search_terms("post /login") == (["/login"], {"POST"})
    assert search_terms("GET users") == (["users"], {"GET"})
    assert search_terms("how do I use cors middleware") == (["cors", "middleware"], set())
    assert search_terms("get user by id") == (["get", "user", "id"], set())
    assert search_terms("delete") == (["delete"], set())                 # a lone word is a term, not a filter
    assert search_terms("login kaise kaam karta hai?") == (["login"], set())
