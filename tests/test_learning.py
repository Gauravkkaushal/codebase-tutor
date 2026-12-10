"""v0.4: brief, ranking, diagrams, history, tours, quizzes and learner progress."""
import json
import subprocess

from conftest import _git


def test_brief_one_screen(mern_repo, run_ct):
    b = run_ct(mern_repo, "brief")  # first use scans automatically
    assert b["name"] and b["read_first"][0]["file"] == "server/index.js"
    order = [r["file"] for r in b["read_first"]]
    # top-down: entry → routes → controller → model
    assert order.index("server/routes/notes.js") < order.index("server/controllers/notes.js") < order.index("server/models/note.js")
    assert any(p["port"] == 5000 and p["file"] == "server/index.js" for p in b["run"]["ports"])
    assert "MONGO_URL" in b["run"]["env_var_names"]
    assert b["features"][0]["resource"] == "/api/notes"
    assert b["first_flow"]["target"].startswith("POST /api/notes")
    assert {l["layer"] for l in b["layers"]} >= {"Client / UI", "Data"}
    assert any(g["term"] == "note" for g in b["glossary"])
    text = run_ct(mern_repo, "brief", "--text")
    assert "## Read these first" in text and "server/index.js" in text and "nothing executed" in text


def test_rank_downweights_tests_and_explains(js_repo, run_ct):
    run_ct(js_repo, "scan", "--quiet")
    r = run_ct(js_repo, "rank")
    files = [x["file"] for x in r["files"]]
    assert all(not f.startswith("tests/") for f in files)
    assert all(x["signals"] for x in r["files"]) and r["files"][0]["importance"] == 100
    allr = run_ct(js_repo, "rank", "--all")
    assert any(x["tier"] == "test" for x in allr["files"])


def test_diagrams_are_mermaid_and_follow_the_trace(js_repo, mern_repo, run_ct):
    run_ct(js_repo, "scan", "--quiet")
    d = run_ct(js_repo, "diagram", "flow", "POST /api/auth/login")
    m = d["mermaid"]
    assert m.startswith("sequenceDiagram") and "actor Client" in m
    assert "Client->>auth_controller: login()" in m
    assert "alt (!email or !password)" in m and "auth_controller-->>Client: ✗" in m
    # after User.findByEmail returns, the next guard belongs to login again (stack popped)
    after = m[m.index("user-->>auth_controller"):]
    assert "auth_controller->>bcrypt" in after and "auth_controller-->>Client: ✓ res.json( token )" in after
    assert "```mermaid" in run_ct(js_repo, "diagram", "flow", "POST /api/auth/login", "--text")
    run_ct(mern_repo, "scan", "--quiet")
    a = run_ct(mern_repo, "diagram", "architecture")["mermaid"]
    assert a.startswith("flowchart") and 'subgraph G0["Client / UI"]' in a and '[("MongoDB")]' in a
    assert "-.->" in a and "==>" in a


def test_history_hotspots_and_why(js_repo, run_ct):
    f = js_repo / "src" / "controllers" / "auth.controller.js"
    for i in range(3):
        f.write_text(f.read_text(encoding="utf-8") + f"\n// change {i}\n")
        _git(js_repo, "commit", "-qam", f"Tighten login checks {i} (#4{i})")
    run_ct(js_repo, "scan", "--quiet")
    h = run_ct(js_repo, "hotspots")
    assert h["available"] and h["hotspots"][0]["file"] == "src/controllers/auth.controller.js"
    assert h["hotspots"][0]["commits"] == 4 and h["label"] == "history-observed"
    w = run_ct(js_repo, "why", "login")
    assert w["scope"].startswith("src/controllers/auth.controller.js:") and w["commits"]
    assert w["line_owners"] and w["line_owners"][0]["author"] == "t"
    w2 = run_ct(js_repo, "why", "src/controllers/auth.controller.js")
    subjects = [c["subject"] for c in w2["commits"]]
    assert subjects[0] == "Tighten login checks 2 (#42)"
    assert w2["commits"][0]["links"][0] == {"kind": "pull-request", "number": 42, "url": None}
    assert "Tighten login checks" in run_ct(js_repo, "why", "src/controllers/auth.controller.js", "--text")


def test_web_base_from_remotes():
    from codebase_tutor.history import _links, _web_base
    assert _web_base("git@github.com:org/repo.git") == "https://github.com/org/repo"
    assert _web_base("https://user:tok@github.com/org/repo.git") == "https://github.com/org/repo"
    links = _links("Fix crash (#12)", "Closes #7", "https://github.com/org/repo")
    assert {l["url"] for l in links} == {"https://github.com/org/repo/pull/12", "https://github.com/org/repo/issues/7"}


def test_tours_validate_anchors_and_detect_staleness(js_repo, run_ct, tmp_path):
    run_ct(js_repo, "scan", "--quiet")
    res = run_ct(js_repo, "tour", "onboarding")
    assert res["validation"]["ok"] and res["steps"] >= 5
    tour = json.loads(open(res["saved_to"], encoding="utf-8").read())
    assert tour["$schema"] == "https://aka.ms/codetour-schema" and tour["isPrimary"]
    assert all(st.get("file") or st.get("directory") for st in tour["steps"])
    notes = tmp_path / "notes.json"
    notes.write_text(json.dumps({"3": "Here the app is assembled."}), encoding="utf-8")
    flow = run_ct(js_repo, "tour", "flow", "POST /api/auth/login", "--notes", str(notes),
                  "--out", ".tours/login.tour")
    assert flow["steps_with_notes"] == 1 and (js_repo / ".tours" / "login.tour").exists()
    t = json.loads((js_repo / ".tours" / "login.tour").read_text(encoding="utf-8"))
    assert t["steps"][2]["description"].startswith("Here the app is assembled.")
    # edit an anchored line → stale; delete a file → problem
    ctl = js_repo / "src" / "controllers" / "auth.controller.js"
    lines = ctl.read_text(encoding="utf-8").splitlines()
    lines[4] = lines[4] + " // edited"
    ctl.write_text("\n".join(lines) + "\n", encoding="utf-8")
    v = run_ct(js_repo, "tour", "validate", str(js_repo / ".tours" / "login.tour"))
    assert v["ok"] and any(s["file"] == "src/controllers/auth.controller.js" for s in v["stale"])
    (js_repo / "src" / "services" / "token.js").unlink()
    v = run_ct(js_repo, "tour", "validate", str(js_repo / ".tours" / "login.tour"))
    assert not v["ok"]


def test_quiz_answers_are_facts_and_progress_uses_leitner(js_repo, run_ct):
    run_ct(js_repo, "scan", "--quiet")
    q = run_ct(js_repo, "quiz", "--n", "6", "--seed", "1")
    types = [x["type"] for x in q["questions"]]
    assert len(types) == 6 and {"predict", "where", "handler", "order", "caller"} <= set(types)
    for x in q["questions"]:
        assert x["evidence"] and x["explain"]
        if x["type"] == "where":
            assert x["choices"][x["answer"]] in x["explain"]
        if x["type"] == "order":
            assert [x["choices"][i] for i in x["answer"]] == ["login", "User.findByEmail", "signToken"]
        if x["type"] == "caller":  # no distractor may also be a real caller or the callee itself
            assert len(set(x["choices"])) == len(x["choices"])
    first = q["questions"][0]
    right = ",".join(map(str, first["answer"])) if isinstance(first["answer"], list) else str(first["answer"])
    ok = run_ct(js_repo, "quiz", "check", q["id"], first["id"], right)
    assert ok["correct"] and ok["box"] == 2
    wrong = str((first["answer"] + 1) % len(first["choices"])) if not isinstance(first["answer"], list) else "0"
    bad = run_ct(js_repo, "quiz", "check", q["id"], first["id"], wrong)
    assert not bad["correct"] and bad["box"] == 1
    p = run_ct(js_repo, "progress")
    assert p["answers"] == {"correct": 1, "wrong": 1} and first["topic"] in p["weak_topics"] + p["due_for_review"]
    run_ct(js_repo, "progress", "record", "src/app.js", "explained")
    assert run_ct(js_repo, "progress")["core_files_studied"].startswith(("1/", "2/"))
    # nothing written outside the data dir
    st = subprocess.run(["git", "-C", str(js_repo), "status", "--porcelain"], capture_output=True, text=True).stdout
    assert all(".codebase-tutor" in ln for ln in st.splitlines())


def test_library_reading_order_starts_at_public_api(tmp_path, run_ct):
    repo = tmp_path / "lib"
    (repo / "pkg").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "pkg" / "__init__.py").write_text("from .core import run\nfrom .util import helper\n", encoding="utf-8")
    (repo / "pkg" / "core.py").write_text("from .util import helper\n\ndef run(x):\n    return helper(x)\n", encoding="utf-8")
    (repo / "pkg" / "util.py").write_text("def helper(x):\n    return x * 2\n", encoding="utf-8")
    (repo / "pkg" / "__main__.py").write_text("from .core import run\nif __name__ == '__main__':\n    run(1)\n", encoding="utf-8")
    for i in range(6):
        (repo / "tests" / f"test_{i}.py").write_text("from pkg import run\n\ndef test_it():\n    assert run(1) == 2\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    b = run_ct(repo, "brief")
    assert b["read_first"][0]["file"] == "pkg/__init__.py"


def test_history_and_dirty_files_when_the_project_is_a_repo_subfolder(tmp_path, run_ct):
    from codebase_tutor.snapshots import fresh_signature, git_info
    app = tmp_path / "app"
    app.mkdir()
    (app / "naïve.py").write_text("def a():\n    return 1\n", encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "init")
    run_ct(app, "scan", "--quiet")
    assert [h["file"] for h in run_ct(app, "hotspots")["hotspots"]] == ["naïve.py"]
    (app / "naïve.py").write_text("def a():\n    return 2\n", encoding="utf-8")
    assert git_info(app)["dirty_files"] == ["naïve.py"]
    before = fresh_signature(app)
    (app / "naïve.py").write_text("def a():\n    return 345\n", encoding="utf-8")
    assert fresh_signature(app) != before  # a second edit must not look like an unchanged tree
    assert [f["path"] for f in run_ct(app, "changes", "--since", "git:HEAD")["files"]] == ["naïve.py"]
