"""End-to-end check over real HTTP: run with the server started, e.g.

    DATA_DIR=/tmp/probe-data uvicorn harness.main:app --port 8765 &
    HARNESS_URL=http://127.0.0.1:8765 pytest tests/test_protocol.py
"""

import json
import os
import urllib.request

import pytest

from mcp import Client

BASE = os.environ.get("HARNESS_URL", "")
pytestmark = pytest.mark.skipif(not BASE, reason="set HARNESS_URL to a running harness")

UI_MIME = "text/html;profile=mcp-app"
EDITOR_ONLY = {"editor_load", "editor_save", "editor_poll", "decide_proposal", "report_probe"}


def rest(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


@pytest.fixture(autouse=True)
def fresh_state():
    rest("POST", "/api/reset")
    rest("POST", "/api/stats/clear")
    rest("POST", "/api/settings", {"match_mode": "tolerant"})


@pytest.mark.anyio
async def test_tools_carry_standard_ui_metadata():
    async with Client(BASE + "/mcp") as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
        assert {"list_documents", "read_document", "open_editor", "propose_change", "get_proposal"} <= set(tools)
        assert tools["open_editor"].meta["ui"]["resourceUri"].startswith("ui://")
        assert tools["propose_change"].meta["ui"]["resourceUri"].startswith("ui://")
        for name in EDITOR_ONLY:
            assert tools[name].meta["ui"]["visibility"] == ["app"], name
        # No tool lets the AI accept its own proposal.
        visible = [n for n, t in tools.items() if "model" in ((t.meta or {}).get("ui", {}).get("visibility", ["model", "app"]))]
        assert "decide_proposal" not in visible and "editor_save" not in visible
        for name in ("open_editor", "propose_change"):
            uri = tools[name].meta["ui"]["resourceUri"]
            res = await client.read_resource(uri)
            assert res.contents[0].mime_type == UI_MIME
            assert "<html" in res.contents[0].text.lower()


@pytest.mark.anyio
async def test_core_loop_read_propose_accept_and_see_it_on_the_website():
    async with Client(BASE + "/mcp") as client:
        read = await client.call_tool("read_document", {"document_id": "lighthouse"})
        revision = read.structured_content["revision"]
        before = read.structured_content["content"]

        proposed = await client.call_tool("propose_change", {
            "document_id": "lighthouse", "base_revision": revision,
            "edits": [{"old_text": "She open the door.", "new_text": "She opened the door.", "reason": "Past tense."}],
            "rationale": "Fix the verb.",
        })
        assert not proposed.is_error
        proposal = proposed.structured_content["proposal"]
        assert proposal["status"] == "pending"

        # Proposing changes nothing.
        status, doc = rest("GET", "/api/documents/lighthouse")
        assert doc["content"] == before and len(doc["pending_proposals"]) == 1

        # The author accepts on the website.
        status, outcome = rest("POST", f"/api/proposals/{proposal['id']}/decision", {"decision": "accept"})
        assert status == 200 and outcome["proposal"]["status"] == "accepted"

        after = (await client.call_tool("read_document", {"document_id": "lighthouse"})).structured_content
        assert after["revision"] == revision + 1
        assert after["content"] == before.replace("She open the door.", "She opened the door.")
        checked = await client.call_tool("get_proposal", {"proposal_id": proposal["id"]})
        assert checked.structured_content["proposal"]["status"] == "accepted"


@pytest.mark.anyio
async def test_strict_mode_refuses_a_near_miss_with_the_exact_text_to_retry():
    rest("POST", "/api/settings", {"match_mode": "strict"})
    async with Client(BASE + "/mcp") as client:
        result = await client.call_tool("propose_change", {
            "document_id": "lighthouse", "base_revision": 1,
            "edits": [{"old_text": '"You\'re late," said a voice', "new_text": '"You are late," said a voice'}],
            "rationale": "Expand the contraction.",
        })
        assert result.is_error
        assert result.structured_content["error"] == "old_text_not_found_near_miss"
        exact = result.structured_content["candidates"][0]["exact_text"]
        retry = await client.call_tool("propose_change", {
            "document_id": "lighthouse", "base_revision": 1,
            "edits": [{"old_text": exact, "new_text": exact.replace("You\u2019re", "You are")}],
            "rationale": "Expand the contraction.",
        })
        assert not retry.is_error


@pytest.mark.anyio
async def test_tolerant_mode_accepts_plain_quotes_and_keeps_the_documents_own():
    async with Client(BASE + "/mcp") as client:
        read = await client.call_tool("read_document", {"document_id": "lighthouse"})
        before = read.structured_content["content"]
        assert "curly quotation marks" in read.content[0].text  # the AI is told the document's style
        made = await client.call_tool("propose_change", {
            "document_id": "lighthouse", "base_revision": 1, "rationale": "Expand the contraction.",
            "edits": [{"old_text": '"You\'re late," said a voice', "new_text": '"You are late," said a voice'}],
        })
        assert not made.is_error and "matched anyway" in made.content[0].text
        stored = made.structured_content["proposal"]["edits"][0]
        assert stored["match"] == "tolerant"
        assert stored["old_text"] == "\u201cYou\u2019re late,\u201d said a voice"  # the document's own text is what is shown
        status, outcome = rest("POST", f"/api/proposals/{made.structured_content['proposal']['id']}/decision", {"decision": "accept"})
        assert status == 200
        assert outcome["content"] == before.replace("You\u2019re late", "You are late")
    status, snapshot = rest("GET", "/api/stats")
    assert snapshot["patch_by_mode"]["tolerant"]["outcomes"] == {"matched_tolerant": 1}
    assert snapshot["patch_by_mode"]["tolerant"]["miss_rate"] == 0


@pytest.mark.anyio
async def test_results_compare_the_two_modes():
    edit = {"old_text": "paraffin and salt-and something", "new_text": "paraffin and salt, and something"}
    args = {"document_id": "lighthouse", "base_revision": 1, "rationale": "Comma.", "edits": [edit]}
    async with Client(BASE + "/mcp") as client:
        rest("POST", "/api/settings", {"match_mode": "strict"})
        assert (await client.call_tool("propose_change", args)).is_error
        rest("POST", "/api/settings", {"match_mode": "tolerant"})
        assert not (await client.call_tool("propose_change", args)).is_error
    status, snapshot = rest("GET", "/api/stats")
    assert snapshot["patch_by_mode"]["strict"]["miss_rate"] == 1
    assert snapshot["patch_by_mode"]["tolerant"]["miss_rate"] == 0
    assert rest("GET", "/api/config")[1]["match_mode"] == "tolerant"


@pytest.mark.anyio
async def test_stale_revision_and_typing_conflict_are_explicit():
    async with Client(BASE + "/mcp") as client:
        status, saved = rest("PUT", "/api/documents/lighthouse", {"base_revision": 1, "content": "# New\n\nShe open the door.\n"})
        assert status == 200 and saved["revision"] == 2
        stale = await client.call_tool("propose_change", {
            "document_id": "lighthouse", "base_revision": 1,
            "edits": [{"old_text": "She open the door.", "new_text": "She opened the door."}], "rationale": "x",
        })
        assert stale.is_error and stale.structured_content["error"] == "stale_revision"
        # A second writer holding the old revision is refused, and told what is current.
        status, conflict = rest("PUT", "/api/documents/lighthouse", {"base_revision": 1, "content": "mine"})
        assert status == 409 and conflict["error"] == "revision_conflict" and conflict["current_revision"] == 2


@pytest.mark.anyio
async def test_proposal_survives_unrelated_typing_but_goes_stale_if_its_text_changes():
    async with Client(BASE + "/mcp") as client:
        doc = (await client.call_tool("editor_load", {"document_id": "lighthouse"})).structured_content
        args = {"document_id": "lighthouse", "base_revision": doc["revision"], "rationale": "x",
                "edits": [{"old_text": "She open the door.", "new_text": "She opened the door."}]}
        first = (await client.call_tool("propose_change", args)).structured_content["proposal"]
        # Unrelated typing elsewhere, saved through the editor-only tool.
        typed = doc["content"] + "\nA new last line.\n"
        saved = await client.call_tool("editor_save", {"document_id": "lighthouse", "base_revision": doc["revision"], "content": typed})
        assert saved.structured_content["revision"] == doc["revision"] + 1
        ok = await client.call_tool("decide_proposal", {"proposal_id": first["id"], "decision": "accept"})
        assert not ok.is_error and "A new last line." in ok.structured_content["content"]
        assert "She opened the door." in ok.structured_content["content"]

        # Now a proposal whose quoted text the author rewrites before deciding.
        current = (await client.call_tool("editor_load", {"document_id": "lighthouse"})).structured_content
        args2 = {"document_id": "lighthouse", "base_revision": current["revision"], "rationale": "x",
                 "edits": [{"old_text": "Nancy read it twice.", "new_text": "Nancy read it again."}]}
        second = (await client.call_tool("propose_change", args2)).structured_content["proposal"]
        rewritten = current["content"].replace("Nancy read it twice.", "Nancy did not read it.")
        await client.call_tool("editor_save", {"document_id": "lighthouse", "base_revision": current["revision"], "content": rewritten})
        stale = await client.call_tool("decide_proposal", {"proposal_id": second["id"], "decision": "accept"})
        assert stale.is_error and stale.structured_content["error"] == "proposal_stale"
        final = (await client.call_tool("editor_load", {"document_id": "lighthouse"})).structured_content
        assert "Nancy did not read it." in final["content"]


@pytest.mark.anyio
async def test_editor_gets_hidden_data_outside_the_ai_visible_result():
    async with Client(BASE + "/mcp") as client:
        opened = await client.call_tool("open_editor", {"document_id": "sampler"})
        token = opened.meta["probe"]["hidden_token"]
        assert token and token not in json.dumps(opened.structured_content)
        assert all(token not in block.text for block in opened.content)
        req = urllib.request.Request(BASE + "/api/probe/direct", headers={"X-Probe-Token": token})
        assert json.loads(urllib.request.urlopen(req).read()) == {"reached": True, "token_valid": True}


@pytest.mark.anyio
async def test_measurement_tools():
    async with Client(BASE + "/mcp") as client:
        sized = await client.call_tool("measure_result_size", {"characters": 20000})
        assert len(sized.content[0].text) == 20000 and sized.content[0].text.endswith("<<END-OK>>")
        slow = await client.call_tool("measure_delay", {"seconds": 0.2})
        assert slow.structured_content["seconds"] == 0.2
        who = await client.call_tool("whoami", {})
        assert who.structured_content["auth_mode"] == "none"
    status, snapshot = rest("GET", "/api/stats")
    assert any(row["tool"] == "measure_delay" for row in snapshot["tool_summary"])
