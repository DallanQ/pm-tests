# pm-tests: the Author Studio probe harness

A small test server for the Author Studio design probes. It answers one kind of
question: does this part of the design work on Claude and on ChatGPT, on each
surface, before the real system is built?

It holds three sample documents and nothing private. Do not put real writing in it.

- **Run sheet:** [RUNSHEET.md](RUNSHEET.md) says what to do for each probe and what to record.
- **Results:** the `/stats` page of the running harness shows what the server saw.
- **Plans:** [docs/implementation-plan-revision-3.md](docs/implementation-plan-revision-3.md) is the Author Studio implementation plan, and [docs/decision-log-and-probe-plan.md](docs/decision-log-and-probe-plan.md) records each decision and the probes. Both are exported copies; each file links to its living document.

## What is in it

| Part | What it is |
| --- | --- |
| Website | The editor at a normal web address. Saves over REST and keeps unsaved text on the device. |
| MCP server at `/mcp` | What Claude and ChatGPT connect to. |
| Embedded editor | The same editor shown inside a chat. Loads, saves and refreshes through tool calls relayed by the chat app. |
| Review card | One proposed change shown in the chat, with Accept, Reject and Open in editor. |
| Stats page | Call counts and timings per chat app, exact-text match results, and what each view observed about its host. |

It follows the decisions in the decision log:

- Only the standard MCP Apps metadata is used. Nothing is specific to one chat app.
- The AI proposes; only the author accepts. No tool visible to the AI can apply a change.
- The AI quotes the text it wants changed. The server finds the position and refuses ambiguous or missing text. See "Matching quoted text" below.
- The website and the chat apps call the same functions in `harness/store.py`.

### Two devices, one document

When a save arrives for a version that has since changed, the server compares paragraphs (`harness/merge.py`):

- **Different paragraphs:** both sets of changes are kept, and the editor says so. The author can still keep either side alone.
- **The same paragraph, or changes that touch:** nothing is combined or saved. The editor shows both versions and the author chooses.

A paragraph is never mixed: each one comes whole from one side. The text of the last 20 versions is kept for this; an edit made against an older version is treated as a conflict.

### Matching quoted text

An AI often quotes a passage with plain quotes, hyphens and spaces where the document has curly quotes, long dashes, non-breaking spaces or line wraps. The harness has two modes, switched on the `/stats` page:

- **Tolerant (the default).** If there is no exact match, the passage is found while treating a short, fixed list of things as the same: quote styles, dash types, kinds of space including line wraps, an ellipsis character versus three dots, and accents written as one character or two. It must match in exactly one place. Only what the AI changed is then applied: the unchanged start and end of the passage stay exactly as the document has them.
- **Strict.** The quoted text must match character for character. A near miss is refused, and the refusal carries the exact text to retry with.

In both modes an exact match always wins, anything outside the list is refused, and the author sees the real before and after in red and green before anything is applied. When the AI reads a document it is also told which quote and dash style the document uses, so new text arrives in matching style.

### Tools

| Tool | Who can call it | Purpose |
| --- | --- | --- |
| `list_documents`, `read_document` | AI | Find and read documents. |
| `open_editor` | AI | Show the editor in the chat. |
| `propose_change` | AI | Record a proposal and show the review card. |
| `get_proposal` | AI and views | See what the author decided. |
| `whoami` | AI | Show how the connection is signed in. |
| `measure_result_size`, `measure_delay` | AI | Find a chat app's size and time limits. |
| `editor_load`, `editor_save`, `editor_poll`, `decide_proposal`, `report_probe` | Embedded views only | Hidden from the AI. Used by the editor and the review card. |

## Deploy it

The chat apps connect from their own servers, so the harness needs a public HTTPS address.
Any service that builds a `Dockerfile` from a GitHub repository will do.

1. Create a new web service from this repository. It builds from the `Dockerfile` at the top level.
2. Run exactly one instance. Documents are held in memory.
3. After the first deploy, set `PUBLIC_URL` to the address you were given, such as `https://pm-tests.example.com`, and redeploy.
4. Open that address in a browser. You should see three documents.

Optional: attach a small disk at `/data` so documents and results survive a restart.

### On Fly.io

A `fly.toml` is included. It runs one small machine with a 1 GB disk at `/data`.

1. `fly.toml` is set for an app named `pm-tests`. For any other name, change `app` and `PUBLIC_URL` in `fly.toml` to match it before you launch. Launched from the Fly dashboard with a name that does not match, Fly writes its own settings with a different port, and the deploy times out.
2. Either launch the repository from the Fly dashboard's GitHub option, or from a computer with the Fly command line:

   ```bash
   fly launch --copy-config --ha=false
   ```

3. Later changes deploy with `fly deploy --ha=false`.
4. Open `https://<app>.fly.dev`. The server address for chat apps is that plus `/mcp`.

`--ha=false` asks for a single machine. The harness must not run as two, because each would hold its own copy of the documents.

### Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `PUBLIC_URL` | empty | The harness's public address, with no trailing slash. Needed for links, for the direct-access probe and for sign-in. |
| `AUTH_MODE` | `none` | `none` leaves the server open. `oauth` requires sign-in for chat apps. |
| `OAUTH_ISSUER` | empty | The sign-in service's address. Required when `AUTH_MODE=oauth`. |
| `OAUTH_AUDIENCE` | empty | If set, tokens must be issued for this audience. Usually `PUBLIC_URL` plus `/mcp`. |
| `OAUTH_SCOPES` | empty | Space-separated scopes a token must carry. |
| `MATCH_MODE` | `tolerant` | Starting mode for matching quoted text: `tolerant` or `strict`. Can be switched on the `/stats` page. |
| `POLL_SECONDS` | `4` | How often an open editor checks for changes. It slows to a third of that rate after two idle minutes. |
| `DATA_DIR` | `data` (`/data` in Docker) | Where state and results are written. |
| `PORT` | `8000` | Port to listen on. Most hosting services set this. |

## Connect a chat app

The server address is your `PUBLIC_URL` followed by `/mcp`. The website's home page shows it.

- **Claude:** add it as a custom connector, on the web or desktop app.
- **ChatGPT:** on the web, open Plugins, choose the plus button, then Add custom MCP server. With `AUTH_MODE=none`, choose No authentication.

Then ask: *open the lighthouse chapter in the editor*, or *fix the grammar in the lighthouse chapter*.

## Sign-in mode

With `AUTH_MODE=oauth` the harness checks access tokens issued by the service in `OAUTH_ISSUER`.
It holds no passwords and has no login code of its own.

A sign-in service must:

- publish discovery metadata with a `jwks_uri`;
- issue access tokens as signed JWTs (opaque tokens are not supported by this harness);
- support S256 PKCE;
- for zero setup on both chat apps, support automatic client registration (Dynamic Client Registration or Client ID Metadata Documents);
- accept Claude's callback address, `https://claude.ai/api/mcp/auth_callback`.

In this mode the website stays open, because it holds sample text only. The real system will not do that.

## Run it on your own computer

```bash
pip install -r requirements.txt
uvicorn harness.main:app --port 8000
```

Open http://127.0.0.1:8000. A chat app cannot reach this address; use a tunnel for that.

## Tests

```bash
pip install -r requirements-dev.txt
pytest tests/test_patches.py tests/test_auth.py          # no server needed

uvicorn harness.main:app --port 8765 &                     # then, against a running copy:
HARNESS_URL=http://127.0.0.1:8765 pytest tests/test_protocol.py tests/test_browser.py

(cd web && npm install && node build-test-host.mjs)       # once, then:
pytest tests/test_embedded.py
```

| File | What it checks |
| --- | --- |
| `test_patches.py` | Matching quoted text in both modes: curly quotes, non-breaking spaces, dashes, line wraps, ellipses and accents; ambiguity; overlap; emoji. Includes a check over hundreds of passages that tolerant mode never alters text outside the change. |
| `test_protocol.py` | The core loop over real HTTP: read, propose, accept, see it on the website. Stale revisions and conflicts. |
| `test_auth.py` | Sign-in mode against a stand-in sign-in service: refusals, discovery, a valid token. |
| `test_merge.py` | Combining edits made in different paragraphs: the rule, the store's use of it, and the editor's copy. |
| `test_browser.py` | The website in a phone-sized browser: saving, proposals in place, text typed offline, conflicts. |
| `test_embedded.py` | The embedded editor and review card inside a test host, over the real MCP Apps message protocol. |

The browser tests need Chrome. `test_embedded.py` starts its own copy of the harness.

## Changing the front end

The pages in `harness/static` are built files and are committed, so deploying needs no Node.

```bash
cd web
npm install
node build.mjs
```

`web/src/core.js` is the editor. `site.js` gives it a REST transport for the website;
`embedded.js` gives it a tool-call transport for chat apps. Everything else is shared.

## What building this settled, and what it left open

Findings for the implementation plan:

- **Accepting after the document has moved on.** If the author has typed since the AI read the document, a proposal still applies when each quoted text is present exactly once. Otherwise it is marked stale. The plan should say whether that is the intended rule.
- **Hidden data.** `open_editor` passes a token to the editor in the tool result's `_meta`, outside what the AI sees. The editor reports whether it arrived and whether it could reach the server directly with it. This is the evidence for the direct-access fallback.
- **Editor-only tools return their data twice,** as text and as structured content, in case a chat app passes only one of them to the view.
- **Page size.** The embedded editor is about 1.1 MB as a single page and the review card about 0.6 MB, most of it the MCP Apps library. If a chat app limits the size of a UI page, this is where it will show.
- **Phone keyboards.** The editor turns on autocorrect, sentence capitalisation and spell-check, which a code editor leaves off. The phone probes test whether that behaves well.
- **SDK detail.** In version 2.3 of the MCP Python SDK, tools that show a UI must be registered before the server object is created.

Not covered here: playtesting (it needs the game engine), a login for the website, and anything about hosting cost.
