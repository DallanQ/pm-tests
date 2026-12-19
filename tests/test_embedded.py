"""The embedded editor and the review card, run inside a test host over the real
MCP Apps message protocol. Starts its own copy of the harness.

    (cd web && node build-test-host.mjs)   # once
    pytest tests/test_embedded.py
"""

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

playwright_api = pytest.importorskip("playwright.async_api")
REPO = Path(__file__).resolve().parent.parent
HOST_PAGE = REPO / "web" / "dist-test" / "host.html"
pytestmark = pytest.mark.skipif(not HOST_PAGE.exists(), reason="build the test host first: cd web && node build-test-host.mjs")

PORT = int(os.environ.get("EMBEDDED_TEST_PORT", "8766"))
BASE = f"http://127.0.0.1:{PORT}"
SHOTS = os.environ.get("SHOTS_DIR", "")


def rest(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    env = {**os.environ, "PUBLIC_URL": BASE, "DATA_DIR": str(tmp_path_factory.mktemp("data")), "POLL_SECONDS": "1"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "harness.main:app", "--port", str(PORT), "--log-level", "warning"], cwd=REPO, env=env
    )
    try:
        for _ in range(60):
            try:
                rest("GET", "/healthz")
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("the harness did not start")
        yield BASE
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.fixture
async def host(harness):
    rest("POST", "/api/reset")
    rest("POST", "/api/stats/clear")
    async with playwright_api.async_playwright() as p:
        # Chrome stops an isolated frame from calling a server on this same machine. A deployed
        # harness has a public address, where that rule does not apply, so the test browser relaxes it.
        browser = await p.chromium.launch(
            channel=os.environ.get("BROWSER_CHANNEL", "chrome"),
            headless=True,
            args=["--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessSendPreflights"],
        )
        page = await browser.new_page(viewport={"width": 900, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        # Serve the test host page from the harness's own origin without adding a route to the harness.
        await page.route(f"{BASE}/__test_host", lambda route: route.fulfill(body=HOST_PAGE.read_text(encoding="utf-8"), content_type="text/html"))
        await page.goto(f"{BASE}/__test_host")
        names = await page.evaluate("(url) => window.hostConnect(url)", f"{BASE}/mcp")
        assert "open_editor" in names
        yield page
        await browser.close()
        assert not errors, errors


async def open_tool(page, name, args, **options):
    return await page.evaluate("([n, a, o]) => window.hostOpen(n, a, o)", [name, args, options])


async def shot(page, name):
    if SHOTS:
        await page.screenshot(path=f"{SHOTS}/{name}.png")


async def status_is(frame, value, timeout=15000):
    await frame.locator(f".pill[data-status='{value}']").wait_for(timeout=timeout)


@pytest.mark.anyio
async def test_editor_loads_saves_and_reports_through_the_host(host):
    await open_tool(host, "open_editor", {"document_id": "lighthouse"})
    frame = host.frame_locator("iframe")
    await frame.locator(".cm-content").wait_for()
    await status_is(frame, "saved")
    await shot(host, "embedded-inline")
    await frame.locator(".cm-content").click()
    await host.keyboard.press("Control+End")
    await host.keyboard.type("\nTyped inside the chat app.")
    await status_is(frame, "saved")
    doc = rest("GET", "/api/documents/lighthouse")
    assert "Typed inside the chat app." in doc["content"] and "embedded editor" in doc["updated_by"]

    await frame.get_by_text("Probe details").click()
    # Hidden data arrived, and direct access to the server worked with it.
    await frame.get_by_text("reached, hidden token accepted").wait_for()
    details = await frame.locator(".details").inner_text()
    assert "Probe test host" in details
    assert "blocked" in details  # local storage is unavailable in an isolated frame
    await shot(host, "embedded-details")

    # The view reported what it saw, and every editor call went through tool calls.
    for _ in range(60):
        stats = rest("GET", "/api/stats")
        called = {row["tool"] for row in stats["tool_summary"]}
        if "editor_poll" in called and any(r["report"].get("got_hidden_meta") for r in stats["client_reports"]):
            break
        time.sleep(0.25)
    report = next(r["report"] for r in stats["client_reports"] if r["report"].get("got_hidden_meta"))
    assert report["host"].startswith("Probe test host") and report["display_mode"] == "inline"
    assert {"open_editor", "editor_load", "editor_save", "editor_poll", "report_probe"} <= called


@pytest.mark.anyio
async def test_editor_still_works_when_the_host_drops_hidden_data(host):
    await open_tool(host, "open_editor", {"document_id": "sampler"}, stripMeta=True)
    frame = host.frame_locator("iframe")
    await status_is(frame, "saved")
    await frame.get_by_text("Probe details").click()
    await frame.get_by_text("reached, no valid hidden token").wait_for()
    # The details float over the editor; the controls come first so they are always in view.
    assert await frame.get_by_text("Send report to the server").is_visible()
    assert await frame.get_by_text("Keep refreshing at the full rate").is_visible()
    await frame.get_by_role("button", name="Close").click()
    await frame.locator(".cm-content").click()
    await host.keyboard.press("Control+End")
    await host.keyboard.type("\nStill saved.")
    await status_is(frame, "saved")
    assert "Still saved." in rest("GET", "/api/documents/sampler")["content"]


@pytest.mark.anyio
async def test_full_screen_selection_sharing_and_links(host):
    await open_tool(host, "open_editor", {"document_id": "lighthouse"})
    frame = host.frame_locator("iframe")
    await status_is(frame, "saved")
    await frame.get_by_role("button", name="Full screen").click()
    await frame.locator(".studio.fill").wait_for()
    await shot(host, "embedded-fullscreen")
    assert {"type": "display", "mode": "fullscreen"} in await host.evaluate("window.hostLog")

    share = frame.get_by_role("button", name="Share selection")
    assert await share.is_disabled()
    await frame.locator(".cm-line", has_text="She open the door.").click(click_count=3)
    await share.click()
    await frame.get_by_text("Selection shared").wait_for()
    log = await host.evaluate("window.hostLog")
    shared = next(e for e in log if e["type"] == "context")
    assert "She open the door." in shared["params"]["content"][0]["text"]

    await frame.get_by_role("button", name="Ask for a suggestion").click()
    await frame.get_by_role("button", name="Open on website").click()
    await host.wait_for_function("window.hostLog.some(e => e.type === 'open-link')")
    log = await host.evaluate("window.hostLog")
    assert any(e["type"] == "message" and "propose an improvement" in e["params"]["content"][0]["text"] for e in log)
    assert next(e for e in log if e["type"] == "open-link")["url"] == f"{BASE}/doc/lighthouse"


@pytest.mark.anyio
async def test_proposal_shows_in_the_open_editor_and_accept_applies_it(host):
    await open_tool(host, "open_editor", {"document_id": "lighthouse"})
    frame = host.frame_locator("iframe")
    await status_is(frame, "saved")
    from mcp import Client

    async with Client(f"{BASE}/mcp") as client:
        made = await client.call_tool("propose_change", {
            "document_id": "lighthouse", "base_revision": 1, "rationale": "Fix the verb tense.",
            "edits": [{"old_text": "She open the door.", "new_text": "She opened the door.", "reason": "Past tense."}],
        })
        assert not made.is_error
    await frame.locator(".proposal").wait_for(timeout=15000)
    assert await frame.locator(".cm-proposed-del").count() == 1
    await shot(host, "embedded-proposal")
    await frame.locator(".proposal button.primary").click()
    await frame.locator(".proposal").wait_for(state="detached")
    assert "She opened the door." in rest("GET", "/api/documents/lighthouse")["content"]
    assert "She opened the door." in await frame.locator(".cm-content").inner_text()


@pytest.mark.anyio
async def test_review_card_accepts_and_links_to_the_website(host):
    args = {
        "document_id": "lighthouse", "base_revision": 1, "rationale": "Fix the verb tense.",
        "edits": [{"old_text": "She open the door.", "new_text": "She opened the door.", "reason": "Past tense."}],
    }
    result = await open_tool(host, "propose_change", args)
    assert not result["isError"]
    frame = host.frame_locator("iframe")
    await frame.get_by_text("Proposed change to").wait_for()
    assert await frame.locator("del").inner_text() == "open"
    assert await frame.locator("ins").inner_text() == "opened"
    await shot(host, "review-card")
    await frame.get_by_role("button", name="Open in editor").click()
    await host.wait_for_function("window.hostLog.some(e => e.type === 'open-link')")
    await frame.get_by_role("button", name="Accept").click()
    await frame.get_by_text("Accepted. The change is in the document.").wait_for()
    assert "She opened the door." in rest("GET", "/api/documents/lighthouse")["content"]
    await shot(host, "review-card-accepted")


@pytest.mark.anyio
async def test_review_card_follows_a_decision_made_on_the_website(host):
    args = {
        "document_id": "lighthouse", "base_revision": 1, "rationale": "Trim.",
        "edits": [{"old_text": " Then she looked at the lamp, and at the dust on the glass.", "new_text": ""}],
    }
    result = await open_tool(host, "propose_change", args)
    proposal_id = result["structuredContent"]["proposal"]["id"]
    frame = host.frame_locator("iframe")
    await frame.get_by_role("button", name="Reject").wait_for()
    rest("POST", f"/api/proposals/{proposal_id}/decision", {"decision": "reject"})
    await frame.get_by_text("Rejected. The document is unchanged.").wait_for(timeout=15000)


@pytest.mark.anyio
async def test_review_card_explains_a_refused_proposal(host):
    args = {"document_id": "lighthouse", "base_revision": 1, "rationale": "x",
            "edits": [{"old_text": "the lamp", "new_text": "the light"}]}
    result = await open_tool(host, "propose_change", args)
    assert result["isError"]
    frame = host.frame_locator("iframe")
    await frame.get_by_text("This proposal was not recorded").wait_for()
