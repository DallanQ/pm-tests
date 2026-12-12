"""Website behaviour in a phone-sized browser. Needs a running harness and Playwright with Chrome:

    HARNESS_URL=http://127.0.0.1:8765 pytest tests/test_browser.py
"""

import json
import os
import urllib.request

import pytest

BASE = os.environ.get("HARNESS_URL", "")
playwright_api = pytest.importorskip("playwright.async_api")
pytestmark = pytest.mark.skipif(not BASE, reason="set HARNESS_URL to a running harness")

DOC = "/doc/lighthouse"


def rest(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


async def status_is(page, value, timeout=15000):
    await page.wait_for_function(f"document.querySelector('.pill')?.dataset.status === '{value}'", timeout=timeout)


async def type_at_end(page, text):
    await page.click(".cm-content")
    await page.keyboard.press("Control+End")
    await page.keyboard.type(text)


@pytest.fixture
async def phone():
    rest("POST", "/api/reset")
    async with playwright_api.async_playwright() as p:
        browser = await p.chromium.launch(channel=os.environ.get("BROWSER_CHANNEL", "chrome"), headless=True)
        context = await browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        errors = []
        context.on("weberror", lambda e: errors.append(str(e.error)))
        yield context
        await browser.close()
        assert not errors, errors


@pytest.mark.anyio
async def test_typing_is_saved_and_survives_a_reload(phone):
    page = await phone.new_page()
    await page.goto(BASE + DOC)
    await status_is(page, "saved")
    attrs = await page.evaluate("(() => { const c = document.querySelector('.cm-content'); return [c.getAttribute('autocorrect'), c.getAttribute('autocapitalize'), c.getAttribute('spellcheck')]; })()")
    assert attrs == ["on", "sentences", "true"]  # phone keyboards may correct and capitalise prose
    await type_at_end(page, "\nA line typed on the phone.")
    await status_is(page, "unsaved")
    await status_is(page, "saved")
    assert "A line typed on the phone." in rest("GET", "/api/documents/lighthouse")["content"]
    await page.reload()
    await status_is(page, "saved")
    assert "A line typed on the phone." in await page.inner_text(".cm-content")


@pytest.mark.anyio
async def test_proposal_appears_in_place_and_accept_applies_it(phone):
    page = await phone.new_page()
    await page.goto(BASE + DOC)
    await status_is(page, "saved")
    # A proposal arrives from a chat app while the document is open on the phone.
    from mcp import Client

    async with Client(BASE + "/mcp") as client:
        made = await client.call_tool("propose_change", {
            "document_id": "lighthouse", "base_revision": 1, "rationale": "Fix the verb tense.",
            "edits": [{"old_text": "She open the door.", "new_text": "She opened the door.", "reason": "Past tense."}],
        })
        assert not made.is_error
    await page.wait_for_selector(".proposal", timeout=15000)
    assert await page.inner_text(".proposal del") == "open"
    assert await page.inner_text(".proposal ins") == "opened"
    assert await page.locator(".cm-proposed-del").count() == 1  # shown in the text itself, in red
    assert await page.inner_text(".cm-proposed-del") == "open"  # only the changed word is marked
    assert await page.inner_text(".cm-proposed-ins") == "opened"
    await page.click(".proposal button.primary")
    await page.wait_for_selector(".proposal", state="detached")
    assert "She opened the door." in await page.inner_text(".cm-content")
    assert "She opened the door." in rest("GET", "/api/documents/lighthouse")["content"]


@pytest.mark.anyio
async def test_text_typed_offline_is_kept_on_the_device_and_saved_on_return(phone):
    page = await phone.new_page()
    await page.goto(BASE + DOC)
    await status_is(page, "saved")
    await phone.set_offline(True)
    await type_at_end(page, "\nTyped with no connection.")
    await status_is(page, "offline")
    draft = await page.evaluate("JSON.parse(localStorage.getItem('draft:lighthouse'))")
    assert "Typed with no connection." in draft["content"] and draft["base_revision"] == 1
    assert "Typed with no connection." not in rest("GET", "/api/documents/lighthouse")["content"]
    # The browser throws the page away while it is in the background.
    await page.close()
    await phone.set_offline(False)
    page = await phone.new_page()
    await page.goto(BASE + DOC)
    await page.wait_for_selector(".banner.info")
    assert "Restored" in await page.inner_text(".banner.info")
    await status_is(page, "saved")
    assert "Typed with no connection." in rest("GET", "/api/documents/lighthouse")["content"]
    assert await page.evaluate("localStorage.getItem('draft:lighthouse')") is None


@pytest.mark.anyio
async def test_unsaved_text_is_never_overwritten_when_the_document_changes_elsewhere(phone):
    page = await phone.new_page()
    await page.goto(BASE + DOC)
    await status_is(page, "saved")
    await phone.set_offline(True)
    await type_at_end(page, "\nMy unsaved line.")
    await status_is(page, "offline")
    # Meanwhile someone else saves a different version.
    current = rest("GET", "/api/documents/lighthouse")
    rest("PUT", "/api/documents/lighthouse", {"base_revision": 1, "content": current["content"] + "\nTheir line.\n"})
    await phone.set_offline(False)
    await status_is(page, "conflict", timeout=40000)
    assert "My unsaved line." in await page.inner_text(".cm-content")
    assert "Their line." in rest("GET", "/api/documents/lighthouse")["content"]
    await page.click("text=Keep my text")
    await status_is(page, "saved")
    saved = rest("GET", "/api/documents/lighthouse")["content"]
    assert "My unsaved line." in saved and "Their line." not in saved
    assert len(rest("GET", "/api/documents/lighthouse/history")["history"]) == 3  # their version is still in history


@pytest.mark.anyio
async def test_clean_editor_picks_up_a_change_made_elsewhere(phone):
    page = await phone.new_page()
    await page.goto(BASE + DOC)
    await status_is(page, "saved")
    current = rest("GET", "/api/documents/lighthouse")
    rest("PUT", "/api/documents/lighthouse", {"base_revision": 1, "content": current["content"] + "\nAdded from another device.\n"})
    await page.wait_for_function("document.querySelector('.cm-content').innerText.includes('Added from another device.')", timeout=15000)
    assert await page.inner_text(".pill") == "Saved"
