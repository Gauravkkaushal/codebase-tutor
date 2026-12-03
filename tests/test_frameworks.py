"""v0.4.1 regressions found by real-repo testing: NestJS, express-async-handler, Django CBV/DRF, FastAPI include_router,
Next.js front door, app-vs-library reading order, honest coverage for empty/unsupported repos."""
import subprocess

import pytest


def _ts():
    try:
        import os

        import tree_sitter_typescript  # noqa: F401
        return not os.environ.get("CT_NO_TREE_SITTER")
    except ImportError:
        return False


def write(root, files):
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    return root


def routes(run_ct, repo):
    return {(r["method"], r["full_path"]): r for r in run_ct(repo, "routes")["routes"] if r["kind"] == "route"}


@pytest.mark.skipif(not _ts(), reason="tree-sitter-typescript not installed")
def test_nestjs_routes_global_prefix_and_di_calls(tmp_path, run_ct):
    repo = write(tmp_path / "nest", {
        "src/main.ts": "import { NestFactory } from '@nestjs/core';\nimport { AppModule } from './app.module';\n"
                       "async function bootstrap() {\n  const app = await NestFactory.create(AppModule);\n"
                       "  app.setGlobalPrefix('api');\n  await app.listen(3000);\n}\nbootstrap();\n",
        "src/app.module.ts": "export class AppModule {}\n",
        "src/cats/cats.controller.ts": "import { Controller, Get, Post, Param } from '@nestjs/common';\n"
                                       "import { CatsService } from './cats.service';\n\n@Controller('cats')\n"
                                       "export class CatsController {\n  constructor(private readonly catsService: CatsService) {}\n\n"
                                       "  @Post()\n  create() {\n    return this.catsService.create();\n  }\n\n"
                                       "  @Get(':id')\n  findOne(@Param('id') id: string) {\n    return this.catsService.find(id);\n  }\n}\n",
        "src/cats/cats.service.ts": "import { Injectable } from '@nestjs/common';\n\n@Injectable()\nexport class CatsService {\n"
                                    "  create() {\n    return { ok: true };\n  }\n  find(id: string) {\n    if (!id) {\n"
                                    "      throw new Error('missing');\n    }\n    return { id };\n  }\n}\n",
    })
    rt = routes(run_ct, repo)
    assert ("POST", "/api/cats") in rt and ("GET", "/api/cats/:id") in rt
    flow = run_ct(repo, "trace", "GET /api/cats/:id")
    call = next(s for s in flow["steps"] if s["kind"] == "call" and "catsService.find" in s["text"])
    assert call["verification"] == "verified-source"
    assert any(s["kind"] == "enter" and s["symbol"] == "CatsService.find" for s in flow["steps"])
    # decorators are metadata, not calls of the request
    assert not any("Injectable" in s["text"] or "Param(" in s["text"] for s in flow["steps"])
    assert run_ct(repo, "brief")["read_first"][0]["file"] == "src/main.ts"


@pytest.mark.skipif(not _ts(), reason="tree-sitter-javascript not installed")
def test_express_async_handler_wrapped_controllers(tmp_path, run_ct):
    repo = write(tmp_path / "mern", {
        "package.json": '{"name": "shop", "main": "server.js", "dependencies": {"express": "4"}}',
        "server.js": "import express from 'express'\nimport orderRoutes from './routes/orderRoutes.js'\n"
                     "const app = express()\napp.use('/api/orders', orderRoutes)\napp.listen(5000)\n",
        "routes/orderRoutes.js": "import express from 'express'\nconst router = express.Router()\n"
                                 "import { addOrder } from '../controllers/orderController.js'\n"
                                 "router.route('/').post(addOrder)\nexport default router\n",
        "controllers/orderController.js": "import asyncHandler from 'express-async-handler'\n"
                                          "const addOrder = asyncHandler(async (req, res) => {\n"
                                          "  if (!req.body.items) {\n    res.status(400)\n    throw new Error('No items')\n    return\n  }\n"
                                          "  res.status(201).json({ ok: true })\n})\nexport { addOrder }\n",
    })
    flow = run_ct(repo, "trace", "POST /api/orders")
    enters = [s["symbol"] for s in flow["steps"] if s["kind"] == "enter"]
    assert enters == ["addOrder"]
    outs = {(s["kind"], s["outcome"]) for s in flow["steps"] if s["kind"] in ("throw", "return", "respond")}
    assert ("throw", "failure") in outs and ("respond", "success") in outs and ("return", "neutral") in outs


def test_django_cbv_drf_router_and_readable_paths(tmp_path, run_ct):
    repo = write(tmp_path / "dj", {
        "manage.py": "import sys\nif __name__ == '__main__':\n    pass\n",
        "proj/urls.py": "from django.urls import include, path\nurlpatterns = [path('api/', include('app.urls'))]\n",
        "app/urls.py": "from django.conf.urls import url, include\nfrom rest_framework.routers import DefaultRouter\n"
                       "from .views import ArticleViewSet, FeedView\nrouter = DefaultRouter()\n"
                       "router.register(r'articles', ArticleViewSet)\n"
                       "urlpatterns = [url(r'^', include(router.urls)),\n"
                       "    url(r'^feed/(?P<slug>[-\\w]+)/?$', FeedView.as_view())]\n",
        "app/views.py": "class ArticleViewSet:\n    def list(self, request):\n        return 1\n"
                        "    def retrieve(self, request, pk=None):\n        return 2\n\n"
                        "class FeedView:\n    def get(self, request, slug):\n        return 3\n"
                        "    def post(self, request, slug):\n        return 4\n",
    })
    rt = routes(run_ct, repo)
    assert ("GET", "/api/articles") in rt and ("GET", "/api/articles/<pk>") in rt
    assert ("GET", "/api/feed/<slug>") in rt and ("POST", "/api/feed/<slug>") in rt
    flow = run_ct(repo, "trace", "POST /api/feed/<slug>")
    assert any(s["kind"] == "enter" and s["symbol"] == "FeedView.post" for s in flow["steps"])
    # re-resolving does not duplicate the derived rows
    run_ct(repo, "scan", "--full", "--quiet")
    assert len([k for k in routes(run_ct, repo) if k[1].startswith("/api/feed")]) == 2


def test_fastapi_include_router_prefix_from_settings_constant(tmp_path, run_ct):
    repo = write(tmp_path / "fa", {
        "app/core/config.py": "class Settings:\n    API_V1_STR: str = \"/api/v1\"\nsettings = Settings()\n",
        "app/main.py": "from fastapi import FastAPI\nfrom app.api.main import api_router\nfrom app.core.config import settings\n"
                       "app = FastAPI()\napp.include_router(api_router, prefix=settings.API_V1_STR)\n",
        "app/api/main.py": "from fastapi import APIRouter\nfrom app.api.routes import items\n"
                           "api_router = APIRouter()\napi_router.include_router(items.router)\n",
        "app/api/routes/items.py": "from fastapi import APIRouter\nrouter = APIRouter(prefix=\"/items\")\n\n"
                                   "@router.get(\"/\")\ndef read_items():\n    return []\n",
        "app/initial_data.py": "def main():\n    pass\n\nif __name__ == '__main__':\n    main()\n",
        "tests/test_a.py": "from app.core.config import settings\n",
        "tests/test_b.py": "from app.core.config import settings\n",
        "tests/test_c.py": "from app.core.config import settings\n",
        "tests/test_d.py": "from app.core.config import settings\n",
        "tests/test_e.py": "from app.core.config import settings\n",
    })
    rt = routes(run_ct, repo)
    assert ("GET", "/api/v1/items/") in rt
    order = [r["file"] for r in run_ct(repo, "brief")["read_first"]]
    # an app starts at its application object, not at the module its tests import most, nor at a one-off script
    assert order[0] == "app/main.py"


@pytest.mark.skipif(not _ts(), reason="tree-sitter-typescript not installed")
def test_nextjs_front_door(tmp_path, run_ct):
    repo = write(tmp_path / "next", {
        "package.json": '{"name": "site", "dependencies": {"next": "14"}}',
        "app/layout.tsx": "export default function RootLayout({ children }) { return children }\n",
        "app/(marketing)/page.tsx": "export default function Home() { return null }\n",
        "app/(auth)/layout.tsx": "export default function AuthLayout({ children }) { return children }\n",
        "app/api/posts/route.ts": "export async function GET() { return Response.json([]) }\n",
    })
    order = [r["file"] for r in run_ct(repo, "brief")["read_first"]]
    assert order[:2] == ["app/layout.tsx", "app/(marketing)/page.tsx"]


def test_empty_and_unsupported_repos_are_honest(tmp_path, run_ct):
    empty = write(tmp_path / "empty", {"README.md": "# nothing\n"})
    t = run_ct(empty, "brief", "--text")
    assert "No source files found" in t and "Ask next" not in t
    rust = write(tmp_path / "rust", {"Cargo.toml": "[package]\nname='r'\n", "src/main.rs": "fn main() {}\n"})
    t = run_ct(rust, "brief", "--text")
    assert "cargo run" in t and "rust: 1 file(s) listed but not parsed" in t
    q = run_ct(rust, "quiz")
    assert q["questions"] == [] and "Not enough parsed facts" in q["note"]
