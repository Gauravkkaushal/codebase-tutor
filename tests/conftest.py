import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
FIXTURES = Path(__file__).resolve().parent / "fixtures"
CT = [sys.executable, str(ROOT / "scripts" / "ct.py")]


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def make_repo(tmp_path: Path, name: str) -> Path:
    dst = tmp_path / name
    shutil.copytree(FIXTURES / name, dst)
    _git(dst, "init", "-q")
    _git(dst, "config", "user.email", "t@example.com")
    _git(dst, "config", "user.name", "t")
    _git(dst, "add", "-A")
    _git(dst, "commit", "-qm", "init")
    return dst


@pytest.fixture
def js_repo(tmp_path):
    return make_repo(tmp_path, "js_app")


@pytest.fixture
def py_repo(tmp_path):
    return make_repo(tmp_path, "py_app")


def ct(repo, *args, check=True):
    out = subprocess.run(CT + ["-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8")
    if check and out.returncode != 0:
        raise AssertionError(f"ct {args} failed: {out.stderr}\n{out.stdout}")
    try:
        return json.loads(out.stdout)
    except ValueError:
        return out.stdout


@pytest.fixture
def run_ct():
    return ct


@pytest.fixture
def mern_repo(tmp_path):
    return make_repo(tmp_path, "mern_app")


def _tree_sitter_installed() -> bool:
    from codebase_tutor.parsers.js_parser import tree_sitter_available
    return tree_sitter_available()


def pytest_collection_modifyitems(config, items):
    """Without tree-sitter, JS/TS expectations that need precise parsing are skipped (with the reason), not failed.

    The regex fallback itself is covered by tests/test_fallback.py, which runs either way.
    """
    if _tree_sitter_installed():
        return
    skip = pytest.mark.skip(reason="tree-sitter not installed: pip install -r requirements.txt")
    for item in items:
        if item.fspath.basename == "test_fallback.py" or item.fspath.basename in ("test_install.py", "test_i18n.py"):
            continue
        uses_js = {"js_repo", "mern_repo"} & set(getattr(item, "fixturenames", ()))
        if uses_js or item.fspath.basename == "test_parsers.py" and "python" not in item.name and "syntax" not in item.name:
            item.add_marker(skip)
