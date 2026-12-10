"""Go (Gin) and Java (Spring) support: parsing, typed call resolution, routes, outcomes, test links, run commands."""
import pytest
from conftest import make_repo

try:
    from codebase_tutor.parsers.go_java import available
    HAVE_GO, HAVE_JAVA = available("go"), available("java")
except Exception:  # pragma: no cover
    HAVE_GO = HAVE_JAVA = False


@pytest.mark.skipif(not HAVE_GO, reason="tree-sitter-go not installed")
def test_go_gin_routes_typed_calls_and_outcomes(tmp_path, run_ct):
    repo = make_repo(tmp_path, "go_app")
    run_ct(repo, "scan", "--quiet")
    routes = {(r["method"], r["full_path"]): r for r in run_ct(repo, "routes")["routes"] if r["kind"] == "route"}
    assert ("POST", "/api/users") in routes and ("GET", "/api/users/:id") in routes and ("GET", "/health") in routes
    # router passed into a register function: handler.RegisterAdmin(api.Group("/admin"))
    assert ("GET", "/api/admin") in routes and ("DELETE", "/api/admin/cache") in routes
    assert routes[("DELETE", "/api/admin/cache")]["file"] == "internal/handler/admin.go"
    flow = run_ct(repo, "trace", "POST /api/users")
    steps = flow["steps"]
    enters = [s["symbol"] for s in steps if s["kind"] == "enter"]
    assert enters[:3] == ["UserHandler.Create", "UserService.Register", "normalize"]
    # h.svc.Register resolved through the struct field type (*service.UserService) → verified
    reg = next(s for s in steps if s["kind"] == "call" and "Register" in s["text"])
    assert reg["verification"] == "verified-source"
    # s.repo.Exists goes through an interface (store.UserStore) → structurally inferred, never "verified"
    ex = next(s for s in steps if s["kind"] == "call" and "Exists" in s["text"])
    assert ex["verification"] == "structurally-inferred"
    out = {(s["text"], s["outcome"]) for s in steps if s["kind"] in ("respond", "return")}
    assert ('c.JSON(http.StatusBadRequest, gin.H{"error": "invalid body"})', "failure") in out
    assert ("c.JSON(http.StatusCreated, u)", "success") in out
    assert ("return nil, ErrExists", "failure") in out
    assert ("return", "neutral") in out  # bare return after writing the response
    ext = next(s for s in steps if s["kind"] == "external-call" and "ShouldBindJSON" in s["text"])
    assert ext["module"] == "github.com/gin-gonic/gin"
    t = run_ct(repo, "tests-for", "normalize")
    assert t["tests"][0]["test_file"] == "internal/service/user_test.go"
    b = run_ct(repo, "brief")
    order = [r["file"] for r in b["read_first"]]
    assert order[0] == "cmd/api/main.go"
    assert order.index("internal/handler/user.go") < order.index("internal/service/user.go") < order.index("internal/store/store.go")
    cmds = [c["command"] for c in b["run"]["install"] + b["run"]["commands"]]
    assert "go run ./cmd/api" in cmds and "go test ./..." in cmds
    assert "Gin" in b["stack"] and b["run"]["env_var_names"] == ["DATABASE_URL", "PORT"]


@pytest.mark.skipif(not HAVE_JAVA, reason="tree-sitter-java not installed")
def test_java_spring_routes_di_calls_and_tests(tmp_path, run_ct):
    repo = make_repo(tmp_path, "java_app")
    run_ct(repo, "scan", "--quiet")
    routes = {(r["method"], r["full_path"]) for r in run_ct(repo, "routes")["routes"] if r["kind"] == "route"}
    assert routes == {("POST", "/api/users"), ("GET", "/api/users/{id}")}
    flow = run_ct(repo, "trace", "POST /api/users")
    steps = flow["steps"]
    call = next(s for s in steps if s["kind"] == "call" and "userService.register" in s["text"])
    assert call["verification"] == "verified-source"  # field type UserService → class method
    repo_call = next(s for s in steps if s["kind"] == "call" and "repo.save" in s["text"])
    assert repo_call["verification"] == "structurally-inferred"  # interface (Spring bean): dynamic dispatch
    assert any(s["kind"] == "throw" and s["outcome"] == "failure" for s in steps)
    assert any(s["kind"] == "return" and "badRequest" in s["text"] and s["outcome"] == "failure" for s in steps)
    ext = [s for s in steps if s["kind"] == "external-call"]
    assert any(s["module"] == "org.springframework.http.ResponseEntity" for s in ext)
    assert not any(s["kind"] == "unresolved-call" and "ResponseEntity" in s["text"] for s in steps)
    t = run_ct(repo, "tests-for", "UserService.normalize")
    assert t["tests"][0]["test_file"].endswith("service/UserServiceTest.java")
    b = run_ct(repo, "brief")
    assert b["name"] == "shop" and "Spring Boot (web)" in b["stack"]
    order = [r["file"].rsplit("/", 1)[1] for r in b["read_first"]]
    assert order[:3] == ["ShopApplication.java", "UserController.java", "UserService.java"]
    assert "mvn spring-boot:run" in [c["command"] for c in b["run"]["commands"]]
    seq = run_ct(repo, "diagram", "flow", "POST /api/users")["mermaid"]
    assert "UserController->>UserService: UserService.register()" in seq


@pytest.mark.skipif(not HAVE_GO, reason="tree-sitter-go not installed")
def test_go_test_plan_runs_the_package(tmp_path, run_ct):
    repo = make_repo(tmp_path, "go_app")
    run_ct(repo, "scan", "--quiet")
    cmds = run_ct(repo, "tests", "plan", "internal/service/user.go")["commands"]
    assert [c["command"] for c in cmds] == [["go", "test", "./internal/service"]]


def test_runner_command_stops_at_the_next_shell_command(tmp_path):
    from codebase_tutor.testing import _base_command
    assert _base_command(tmp_path, "mocha", "mocha --exit && npm run lint") == ["npx", "--no-install", "mocha", "--exit"]
