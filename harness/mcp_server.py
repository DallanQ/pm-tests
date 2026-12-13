"""The MCP server: what Claude and ChatGPT connect to.

Three kinds of tool:
  * plain tools the AI calls (list, read, propose, check a proposal);
  * two tools that also show a UI (the editor, and a review card for a proposal);
  * editor-only tools, hidden from the AI, that the embedded editor uses to
    load, save, refresh and to accept or reject a proposal.

Only the standard MCP Apps metadata is used. Nothing here is specific to one host.
"""

from __future__ import annotations

import json
import secrets
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Any, Iterator

import anyio
from pydantic import BaseModel, Field

from mcp.server.apps import Apps, ResourceCsp
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import CallToolResult, TextContent, ToolAnnotations

from .auth import JwtVerifier
from .config import Settings
from .patches import PatchError, style_note
from .stats import Stats, current_caller
from .store import Store, StoreError

STATIC = Path(__file__).parent / "static"
EDITOR_URI = "ui://author-studio-probe/editor.html"
REVIEW_URI = "ui://author-studio-probe/review.html"
EDITOR_ONLY = {"ui": {"visibility": ["app"]}}

INSTRUCTIONS = """\
Author Studio probe: a test server holding three sample Markdown documents.

How to work with it:
- Use list_documents, then read_document, before proposing anything. Note the revision you read.
- To change text, call propose_change with the exact text as it stands in the document and its
  replacement. Do not count characters or lines. The server finds the position.
- A proposal does not change the document. The author accepts or rejects it in the editor or on
  the review card. You cannot accept it yourself. Use get_proposal to see what they decided.
- If propose_change reports a near miss, retry with the exact_text it returns, copied as is.
- Use open_editor when the author wants to read or type in a document.
"""


class Edit(BaseModel):
    old_text: str = Field(description="The exact text to replace, copied character for character from the document.")
    new_text: str = Field(description="The replacement. Use an empty string to delete old_text.")
    reason: str = Field(default="", description="One short sentence the author will see, saying why.")


def _result(text: str, structured: Any = None, *, meta: dict[str, Any] | None = None, is_error: bool = False) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structured_content=structured,
        meta=meta,
        is_error=is_error,
    )


def _data(structured: Any) -> CallToolResult:
    """For editor-only tools: the same data as text and as structured content, so the
    embedded editor can read it whichever of the two a host passes through."""
    return _result(json.dumps(structured, ensure_ascii=False), structured)


def _error(err: StoreError | PatchError) -> CallToolResult:
    payload = err.to_dict()
    return _result(json.dumps(payload, ensure_ascii=False, indent=1), payload, is_error=True)


def build_mcp(settings: Settings, store: Store, stats: Stats) -> tuple[MCPServer, Any, dict[str, float]]:
    """Returns the server, its web app, and the table of hidden tokens handed to editors."""
    hidden_tokens: dict[str, float] = {}

    @contextmanager
    def track(tool: str, ctx: Context | None) -> Iterator[dict[str, Any]]:
        headers = ctx.headers if ctx is not None else None
        if headers and headers.get("user-agent"):
            current_caller.set(headers["user-agent"])
        started = time.perf_counter()
        info: dict[str, Any] = {"ok": True}
        try:
            yield info
        except Exception:
            info["ok"] = False
            raise
        finally:
            stats.record("tool", tool=tool, ms=round((time.perf_counter() - started) * 1000, 1), **info)

    def actor() -> str:
        token = get_access_token()
        who = f" as {token.subject}" if token and token.subject else ""
        from .stats import classify_caller

        return f"{classify_caller(current_caller.get())}{who}"

    apps = Apps()
    csp = ResourceCsp(connect_domains=[settings.public_url]) if settings.public_url else None
    apps.add_html_resource(
        EDITOR_URI,
        (STATIC / "editor.html").read_text(encoding="utf-8"),
        name="Author Studio probe editor",
        description="A Markdown editor for one document, with proposals to accept or reject.",
        csp=csp,
    )
    apps.add_html_resource(
        REVIEW_URI,
        (STATIC / "review.html").read_text(encoding="utf-8"),
        name="Author Studio probe review card",
        description="One proposed change, shown as removed and added text, with Accept and Reject.",
        csp=csp,
        prefers_border=True,
    )

    read_only = ToolAnnotations(read_only_hint=True, open_world_hint=False)
    writes = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)

    # UI tools are registered on the Apps extension first: the server reads the extension when it is created.
    @apps.tool(resource_uri=EDITOR_URI, title="Open the editor", annotations=read_only,
               description="Open a document in the editor so the author can read it, type in it, and accept or "
                           "reject proposals. Use this when the author asks to open, see or edit a document.")
    async def open_editor(document_id: str, ctx: Context) -> CallToolResult:
        with track("open_editor", ctx) as info:
            try:
                doc = store.get_document(document_id)
            except StoreError as err:
                info["ok"] = False
                return _error(err)
            token = secrets.token_urlsafe(12)
            hidden_tokens[token] = time.time()
            for old in [t for t, at in hidden_tokens.items() if time.time() - at > 3600]:
                hidden_tokens.pop(old, None)
            structured = {
                "view": "editor",
                "document_id": doc["id"],
                "name": doc["name"],
                "revision": doc["revision"],
                "poll_seconds": settings.poll_seconds,
                "site_url": settings.public_url,
            }
            meta = {"probe": {"hidden_token": token, "direct_url": f"{settings.public_url}/api/probe/direct"}}
            text = (
                f"Opened {doc['name']} in the editor at revision {doc['revision']}. "
                "The author can read and type there. Call read_document if you need the text."
            )
            return _result(text, structured, meta=meta)

    @apps.tool(resource_uri=REVIEW_URI, title="Propose a change", annotations=writes,
               description=(
                   "Propose edits to one document for the author to accept or reject. The document is not changed "
                   "until the author accepts. Give base_revision as the revision you read. In each edit, old_text "
                   "must be the exact text as it stands in the document, including its quotation marks, dashes and "
                   "spaces, and must occur exactly once: quote more surrounding text if it repeats. To insert, quote "
                   "the neighbouring text and repeat it inside new_text. To delete, use an empty new_text. Keep each "
                   "edit as small as the change allows."
               ))
    async def propose_change(
        document_id: Annotated[str, Field(description="The id of the document, from list_documents.")],
        base_revision: Annotated[int, Field(description="The revision number you read the document at.")],
        edits: Annotated[list[Edit], Field(description="One or more exact-text edits. They are applied together or not at all.")],
        rationale: Annotated[str, Field(description="One sentence the author will see, summing up the proposal.")],
        ctx: Context,
    ) -> CallToolResult:
        with track("propose_change", ctx) as info:
            try:
                proposal = store.create_proposal(
                    document_id, base_revision, [e.model_dump() for e in edits], rationale, origin=actor()
                )
            except PatchError as err:
                info["ok"] = False
                info["error"] = err.code
                stats.record_patch(f"{store.match_mode}/{err.code}")
                return _error(err)
            except StoreError as err:
                info["ok"] = False
                info["error"] = err.code
                return _error(err)
            tolerant = 0
            for edit in proposal["edits"]:
                tolerant += edit.get("match") == "tolerant"
                stats.record_patch(f"{store.match_mode}/" + ("matched_tolerant" if edit.get("match") == "tolerant" else "matched"))
            n = len(proposal["edits"])
            text = (
                f"Proposal {proposal['id']} recorded for {proposal['document_name']}: {n} edit{'s' if n != 1 else ''}, "
                "waiting for the author. The document has not changed. Tell the author they can accept or reject it "
                "on the card or in the editor."
            )
            if tolerant:
                text += (
                    f" Note: {tolerant} of your quoted passages differed from the document in quotes, dashes or spacing. "
                    "They were matched anyway, and the characters you did not change were kept as the document has them."
                )
            return _result(text, {"view": "review", "proposal": proposal, "site_url": settings.public_url})

    auth_kwargs: dict[str, Any] = {}
    if settings.auth_mode == "oauth":
        auth_kwargs = {
            "token_verifier": JwtVerifier(settings),
            "auth": AuthSettings(
                issuer_url=settings.oauth_issuer,
                resource_server_url=settings.mcp_url,
                required_scopes=list(settings.oauth_scopes) or None,
                validate_token_resource=False,
            ),
        }

    mcp = MCPServer(
        "author-studio-probe",
        title="Author Studio probe",
        description="Test server for the Author Studio design probes. Holds sample text only.",
        instructions=INSTRUCTIONS,
        version=settings.version,
        website_url=settings.public_url or None,
        extensions=[apps],
        **auth_kwargs,
    )

    # ---- plain tools the AI calls -----------------------------------

    @mcp.tool(title="List documents", annotations=read_only,
              description="List the author's documents with their ids, names and current revisions.")
    async def list_documents(ctx: Context) -> CallToolResult:
        with track("list_documents", ctx):
            docs = store.list_documents()
            lines = [f"- {d['id']}: {d['name']} (revision {d['revision']}, {d['characters']} characters)" for d in docs]
            return _result("\n".join(lines), {"documents": docs})

    @mcp.tool(title="Read a document", annotations=read_only,
              description="Read one document's full text and its current revision. Read before proposing a change.")
    async def read_document(document_id: str, ctx: Context) -> CallToolResult:
        with track("read_document", ctx) as info:
            try:
                doc = store.get_document(document_id)
            except StoreError as err:
                info["ok"] = False
                return _error(err)
            note = style_note(doc["content"])
            header = f"{doc['name']} (id {doc['id']}, revision {doc['revision']})\n" + (note + "\n" if note else "") + "\n"
            return _result(
                header + doc["content"],
                {"id": doc["id"], "name": doc["name"], "revision": doc["revision"], "style_note": note, "content": doc["content"]},
            )

    @mcp.tool(title="Check a proposal", annotations=read_only,
              description="See whether the author accepted or rejected a proposal, or whether it is still pending.")
    async def get_proposal(proposal_id: str, ctx: Context) -> CallToolResult:
        with track("get_proposal", ctx) as info:
            try:
                proposal = store.get_proposal(proposal_id)
            except StoreError as err:
                info["ok"] = False
                return _error(err)
            return _result(f"Proposal {proposal['id']} is {proposal['status']}.", {"proposal": proposal})

    @mcp.tool(title="Connection check", annotations=read_only,
              description="Report how this connection is signed in. Used to check that two chat apps reach the same account.")
    async def whoami(ctx: Context) -> CallToolResult:
        with track("whoami", ctx):
            token = get_access_token()
            info = {
                "auth_mode": settings.auth_mode,
                "signed_in": token is not None,
                "subject": token.subject if token else None,
                "client_id": token.client_id if token else None,
                "scopes": token.scopes if token else [],
                "caller": actor(),
            }
            return _result(json.dumps(info, indent=1), info)

    @mcp.tool(title="Measure: result size", annotations=read_only,
              description="Measurement only. Returns exactly the requested number of characters, ending in <<END-OK>>, to find a host's size limit for tool results.")
    async def measure_result_size(characters: int, ctx: Context) -> CallToolResult:
        with track("measure_result_size", ctx) as info:
            n = max(1, min(characters, 5_000_000))
            info["characters"] = n
            marker = "<<END-OK>>"
            filler = ("0123456789" * (n // 10 + 1))[: max(0, n - len(marker))]
            return _result((filler + marker)[-n:])

    @mcp.tool(title="Measure: slow call", annotations=read_only,
              description="Measurement only. Waits the requested number of seconds, then answers, to find a host's time limit.")
    async def measure_delay(seconds: float, ctx: Context) -> CallToolResult:
        with track("measure_delay", ctx) as info:
            wait = max(0.0, min(seconds, 900.0))
            info["seconds"] = wait
            await anyio.sleep(wait)
            return _result(f"Answered after {wait:g} seconds.", {"seconds": wait})

    # ---- editor-only tools, hidden from the AI ----------------------

    @mcp.tool(meta=EDITOR_ONLY, title="Editor: load", annotations=read_only,
              description="Editor only. Load a document's text and pending proposals.")
    async def editor_load(document_id: str, ctx: Context) -> CallToolResult:
        with track("editor_load", ctx) as info:
            try:
                doc = store.get_document(document_id)
            except StoreError as err:
                info["ok"] = False
                return _error(err)
            return _data(doc)

    @mcp.tool(meta=EDITOR_ONLY, title="Editor: save", annotations=writes,
              description="Editor only. Save typed text if nobody else saved since base_revision.")
    async def editor_save(document_id: str, base_revision: int, content: str, ctx: Context) -> CallToolResult:
        with track("editor_save", ctx) as info:
            try:
                saved = store.save_document(document_id, base_revision, content, actor=f"embedded editor ({actor()})")
            except StoreError as err:
                info["ok"] = False
                info["error"] = err.code
                return _error(err)
            return _data(saved)

    @mcp.tool(meta=EDITOR_ONLY, title="Editor: refresh", annotations=read_only,
              description="Editor only. Check for a newer revision and for pending proposals.")
    async def editor_poll(document_id: str, known_revision: int, ctx: Context) -> CallToolResult:
        with track("editor_poll", ctx) as info:
            try:
                state = store.poll(document_id, known_revision)
            except StoreError as err:
                info["ok"] = False
                return _error(err)
            return _data(state)

    @mcp.tool(meta=EDITOR_ONLY, title="Editor: decide", annotations=writes,
              description="Editor only. Record the author's decision on a proposal: accept or reject.")
    async def decide_proposal(proposal_id: str, decision: str, ctx: Context) -> CallToolResult:
        with track("decide_proposal", ctx) as info:
            try:
                outcome = store.decide(proposal_id, decision, actor=f"author via embedded UI ({actor()})")
            except StoreError as err:
                info["ok"] = False
                info["error"] = err.code
                return _error(err)
            return _data(outcome)

    @mcp.tool(meta=EDITOR_ONLY, title="Editor: report", annotations=writes,
              description="Editor only. Record what the embedded UI observed about its host, for the probe results.")
    async def report_probe(report: dict[str, Any], ctx: Context) -> CallToolResult:
        with track("report_probe", ctx):
            stats.record("client_report", via="tool", report=report)
            return _data({"ok": True})

    web_app = mcp.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        # A public test server: host and origin checks are for servers bound to localhost.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    return mcp, web_app, hidden_tokens
