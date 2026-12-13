"""The web application: the website, its small REST API, and the MCP endpoint at /mcp.

The website and the chat apps call the same functions in store.py.
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import load_settings
from .mcp_server import build_mcp
from .stats import Stats, current_caller
from .store import Store, StoreError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("harness")

STATIC = Path(__file__).parent / "static"

settings = load_settings()
store = Store(settings.data_dir, settings.match_mode)
stats = Stats(settings.data_dir)
mcp, mcp_app, hidden_tokens = build_mcp(settings, store, stats)


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with mcp.session_manager.run():
        log.info("probe harness ready: auth=%s public_url=%s", settings.auth_mode, settings.public_url or "(not set)")
        yield


app = FastAPI(title="Author Studio probe harness", version=settings.version, lifespan=lifespan, docs_url=None, redoc_url=None)

# Sample data only, so any origin may call. The embedded editor's sandbox has an
# origin of the host's choosing, and browser-based test hosts need this too.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id", "WWW-Authenticate"],
)


@app.middleware("http")
async def remember_caller(request: Request, call_next):
    current_caller.set(request.headers.get("user-agent", ""))
    return await call_next(request)


@app.exception_handler(StoreError)
async def store_error(_: Request, err: StoreError) -> JSONResponse:
    status = {"document_not_found": 404, "proposal_not_found": 404, "revision_conflict": 409, "proposal_stale": 409}
    return JSONResponse(err.to_dict(), status_code=status.get(err.code, 400))


# ---- website pages ------------------------------------------------------

def _page() -> FileResponse:
    return FileResponse(STATIC / "site.html", media_type="text/html", headers={"Cache-Control": "no-cache"})


@app.get("/")
async def home() -> FileResponse:
    return _page()


@app.get("/doc/{document_id}")
async def doc_page(document_id: str) -> FileResponse:
    return _page()


@app.get("/stats")
async def stats_page() -> FileResponse:
    return _page()


@app.get("/favicon.ico")
async def favicon() -> Response:
    return Response(status_code=204)


@app.get("/healthz")
async def healthz() -> dict[str, Any]:
    return {"ok": True, "version": settings.version, "auth_mode": settings.auth_mode}


# ---- REST API used by the website ---------------------------------------

class SaveBody(BaseModel):
    base_revision: int
    content: str


class DecisionBody(BaseModel):
    decision: str


@app.get("/api/config")
async def api_config() -> dict[str, Any]:
    return {
        "version": settings.version,
        "auth_mode": settings.auth_mode,
        "public_url": settings.public_url,
        "mcp_url": settings.mcp_url,
        "poll_seconds": settings.poll_seconds,
        "match_mode": store.match_mode,
    }


class SettingsBody(BaseModel):
    match_mode: str


@app.post("/api/settings")
async def api_settings(body: SettingsBody) -> dict[str, Any]:
    """Switch between strict and tolerant matching without redeploying."""
    store.set_match_mode(body.match_mode)
    stats.record("settings", match_mode=body.match_mode)
    return {"match_mode": store.match_mode}


@app.get("/api/documents")
async def api_documents() -> dict[str, Any]:
    return {"documents": store.list_documents()}


@app.get("/api/documents/{document_id}")
async def api_document(document_id: str) -> dict[str, Any]:
    return store.get_document(document_id)


@app.put("/api/documents/{document_id}")
async def api_save(document_id: str, body: SaveBody) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        result = store.save_document(document_id, body.base_revision, body.content, actor="website")
    except StoreError as err:
        stats.record("rest", route="save", ok=False, error=err.code)
        raise
    stats.record("rest", route="save", ok=True, ms=round((time.perf_counter() - started) * 1000, 1))
    return result


@app.get("/api/documents/{document_id}/poll")
async def api_poll(document_id: str, known_revision: int = 0) -> dict[str, Any]:
    return store.poll(document_id, known_revision)


@app.get("/api/documents/{document_id}/history")
async def api_history(document_id: str) -> dict[str, Any]:
    return {"history": store.history(document_id)}


@app.get("/api/proposals")
async def api_proposals() -> dict[str, Any]:
    return {"proposals": store.recent_proposals()}


@app.post("/api/proposals/{proposal_id}/decision")
async def api_decide(proposal_id: str, body: DecisionBody) -> dict[str, Any]:
    return store.decide(proposal_id, body.decision, actor="author on the website")


@app.get("/api/stats")
async def api_stats() -> dict[str, Any]:
    return stats.snapshot()


@app.post("/api/stats/clear")
async def api_stats_clear() -> dict[str, Any]:
    stats.clear()
    return {"ok": True}


@app.post("/api/reset")
async def api_reset() -> dict[str, Any]:
    store.reset()
    stats.record("reset")
    return {"ok": True}


@app.post("/api/probe/report")
async def api_probe_report(request: Request) -> dict[str, Any]:
    stats.record("client_report", via="rest", report=await request.json())
    return {"ok": True}


@app.get("/api/probe/direct")
async def api_probe_direct(request: Request) -> Response:
    """Probe A6: can the embedded editor reach this server directly, carrying a token the AI never saw?"""
    token = request.headers.get("x-probe-token", "")
    known = token in hidden_tokens
    stats.record("direct_fetch", token_present=bool(token), token_valid=known, origin=request.headers.get("origin", ""))
    return JSONResponse({"reached": True, "token_valid": known})


app.mount("/static", StaticFiles(directory=STATIC), name="static")
# Everything else, including /mcp and the sign-in discovery addresses, belongs to the MCP app.
app.mount("/", mcp_app)
