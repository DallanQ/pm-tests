# Author Studio implementation plan, revision 3

> This file is a copy exported on 12 December 2026. The living document is at <https://claude.ai/artifact/3FN79u8bDJbN68eMeN6YBQ>.

Dec 12, 2026 · Dallan Quass

Revision 3 is the design baseline for building Author Studio. It applies the decisions settled on 12 December 2026. Choices that still depend on a probe are marked provisional.

## Changes from revision 2

Fifteen things differ from revision 2. Each is specified in the section named.

| Change | Section |
| --- | --- |
| Claude and ChatGPT are both required hosts, built on the MCP Apps standard alone | 1, 2, 5 |
| A self-hosted install is fully independent of the hosted service | 1, 12 |
| The AI proposes and the author accepts. Direct-edit mode is removed | 7 |
| Quoted text is found tolerantly and applied exactly. Strict-only matching is replaced | 7 |
| A proposal still applies after the author has typed, if its quoted passage is unchanged | 7 |
| On phones the website is the editor. AI works through the chat app with a review card | 5 |
| The website keeps unsaved text on the device | 6 |
| History is recent saves plus checkpoints. The storage limit counts current files only | 6 |
| Comment threads are out of the first release | 5, 7 |
| Blind playtests are isolated by a server lock on the game's folder | 10 |
| One file is one game. Profiles are declared per file | 9 |
| The hosted service uses Neon and S3, with open sign-up at public release after a private pilot | 12 |
| Login is delegated to a standard sign-in service, with one bundled for self-hosting | 12 |
| Export uses permissively licensed libraries. Pandoc is removed | 13 |
| Phase 0 spikes become probes run with a shared harness. Phase 1 splits into writing first, then AI | 4, 14 |

The decisions behind these changes, with the options considered, are in the [decision log](https://claude.ai/artifact/DDThAuQSttSJh6bJ5Mn2LF).

## 1. Product goals and principles

Author Studio is a free, open-source, general-purpose Markdown editor with AI assistance, for nontechnical authors on laptops, tablets and phones.

- One React editor runs as a website and, embedded, inside Claude and ChatGPT as an MCP App.
- Editing, search, validation, history and export work without any AI.
- AI runs on the author's own Claude or ChatGPT plan. There is no server-side inference, no API proxy and no use of undocumented interfaces.
- Existing Claude Code workflows remain usable through MCP.

**Licence:** Apache 2.0 for Author Studio, the public language specification and the game engine. Open code does not make authors' manuscripts public.

**Audience:** the development lead and the agentic implementation team.

### Playable Mysteries

The first specialised language is Playable Mysteries Markdown (PMM), a domain-specific language embedded in Markdown. Its authoring rules, compiler and deterministic game engine conform to the existing external Playable Mysteries specification and engine repository.

- This plan does not redefine reserved fields, scene semantics, YAML or execution rules.
- Before implementation, pin the exact specification revision and engine release, and reference them in the repository README and test fixtures.
- Where the specification is incomplete, document the gap and resolve it with the product owner.

### Principles

1. **Nontechnical authors.** Authors work in formatted Markdown source. The product never shows Git, commits, merges or branches.
2. **Generic core.** The core knows documents and folders only, in any layout. It has no fiction-specific entities, story bible or chapter model. A later fiction profile can provide those.
3. **Profiles per file.** A file with no profile declaration is plain Markdown. There is no project-wide default.
4. **The AI proposes, the author accepts.** Every AI change is visible, attributable and reversible. There are no hidden edits.
5. **Two required hosts.** The system works on both Claude and ChatGPT.
6. **Portable core.** Core flows use only the MCP Apps standard and plain MCP tools. Anything one host offers alone is an optional enhancement, and no acceptance criterion depends on it.
7. **Core parity.** The core loop must pass on both hosts before release: open a document, read it, propose a change, review it, accept or reject, and see the result on the website. Everything else ships per host and surface, and each gap is approved by the product owner.
8. **Independent self-hosting.** A self-hosted install has no dependency on the hosted site or server: no hardcoded addresses, no calls home, and the embedded editor's code is served by the install itself.
9. **Simple first release.** Build clean seams for later extension and no extension machinery ahead of need. No language server, extension marketplace or second editor.
10. **Proven patterns.** AI review borrows from Cursor and from the suggesting mode of Word and Google Docs.
11. **Ownership first.** Data ownership, privacy, portability, availability, recoverability and economical hosting take priority over feature breadth.
12. **Playtesting in the first release.** Version 1 includes concurrent, independent, blind AI playtesting on supported desktop clients. Launching playtests from a phone is out of scope; viewing results on a phone is supported. AI orchestration stays outside the hosted service.
13. **No sharing yet.** Sharing between authors is out of scope. Two habits stay: every change records who made it, and every access check goes through one place.
14. **No commerce in the chat apps.** A Playable Mysteries marketplace is out of scope, and nothing is sold or promoted inside Claude or ChatGPT.
15. **Risk first.** Deliver working vertical slices that retire technical risk, not a maximum feature count.

## 2. Architecture decisions

Twenty-three decisions fix the architecture. Rows marked provisional wait on a probe in section 4.

| Decision | Reason, and what was rejected |
| --- | --- |
| Website plus an MCP App in Claude and ChatGPT, one editor | Manuscripts stay reachable without any chat app. No duplicated UI. |
| MCP Apps standard only | The same embedded editor runs on both hosts. No host-specific bridge in core flows. |
| React and TypeScript with CodeMirror 6 | Source-first editing with extension points. Phone-keyboard behaviour is verified by probe A7. No rich-text round trip and no second editor. |
| Python, FastAPI and the official MCP Python SDK | Integrates the existing Python engine directly, with one application service layer. No TypeScript backend and no separate engine service. |
| PostgreSQL plus S3-compatible storage | Transactional records and text in the database; images, exports and artifacts in object storage. Hosted: Neon and AWS S3. Self-hosted: plain PostgreSQL and MinIO. Standard PostgreSQL features only. |
| Profile and schema version declared per file | Portable, self-describing Markdown. A missing profile is plain Markdown. An unknown one is editable with a warning and no specialised execution. |
| Trusted Python profile modules | Server-side validation and language services from an explicit registry. No user-uploaded code and no declarative validation framework. |
| Standard Markdown parser plus a profile metadata parser | Preserves source and Markdown meaning. No new whole-language grammar. |
| Versioned language reference served over MCP | One authoritative reference. No separate skill to install and no duplicated schema for the AI. |
| Proposals only | The AI never applies a change. One path, identical on both hosts, with nothing the server cannot verify. |
| Tolerant find, exact apply | The AI quotes text; the server finds it and applies only what changed. The AI never counts characters, and whole documents are never regenerated to change a field. |
| Application-level history | Recent saves plus checkpoints. Simpler and less intimidating than Git. |
| Folder-local AGENTS.md | Portable, hierarchical author instructions resolved by the server. No separate rules database. |
| Existing engine and Claude playtest workflow reused | One authoritative execution behaviour. Adapt the proven workflow before inventing orchestration. |
| External AI playtest clients, isolated by a server lock | Parallel sessions run in Claude Code, ChatGPT desktop or Codex. The server holds state, traces and the lock; it runs no model. |
| Embedded editor traffic through the host (provisional, probe A5) | Saves and refreshes travel as tool calls only the editor can make. Direct access is the fallback. |
| Revision-aware polling | Remote changes are detected without real-time collaboration, WebSockets or an event broker. |
| Local draft safety on the website | Unsaved text survives a lost connection or a discarded tab. Full offline use is rejected as too large. |
| Login delegated to a standard sign-in service | No login code of our own. A bundled open-source server makes self-hosting independent. |
| Export with markdown-it-py, python-docx and WeasyPrint | Permissive licences throughout. Pandoc is rejected because it is the only GPL component. |
| Apache 2.0 | Encourages adoption and contribution. |
| Conventional modular monolith | One deployment. No Kubernetes, no queue needing extra infrastructure, no vector database. |
| Evidence-based phased delivery | Working slices and author feedback before more features. Security and automated tests begin in the first slice. |

## 3. Architecture and repository

One Python application serves three kinds of client through one set of domain services.

![The website and both chat apps reach one shared core: three clients, one service, three stores](architecture.png)

The website and the MCP endpoint call the same core, so each rule is written once and holds for every client.

### Rules

- The website's REST handlers and the MCP tool handlers call the same domain services. There is no internal HTTP call between them.
- Each service takes an authenticated principal, its input, and an explicit version where one is needed.
- Profile code cannot bypass authorization or version checks.
- The existing engine stays in its own repository. It is a dependency pinned by version, never copied in.
- The front end has one editor and two transports: REST for the website, and tool calls relayed by the host for the embedded editor.

### Repository layout

Names can be adapted to team conventions.

```text
author-studio/
  frontend/                 React, CodeMirror, the two transports
  backend/
    app/
      api/                  REST endpoints for the website
      mcp/                  MCP transport, sign-in checks, tool handlers
      core/                 projects, files, versions, change sets
      profiles/
        markdown/
        playable_mysteries/
      playtests/            sessions, locks, engine adapter, reports
      exports/              Word and PDF converters
      storage/              PostgreSQL and object-storage adapters
      auth/                 token checking, account mapping
    migrations/
  contracts/                API and MCP schemas, sample payloads
  tests/
    fixtures/
    unit/
    integration/
    contract/
    e2e/
    ai_evals/
  docs/                     decisions, profiles, operator and author guides
  deploy/                   Compose bundle, production configuration
```

The [pm-tests probe harness](https://github.com/DallanQ/pm-tests) is a small working example of this pattern: one store, a REST transport, a tool-call transport, and both embedded views.

## 4. Phase 0: probes and gates

Seventeen probes and two measurements test what documentation cannot settle. They run alongside step 1a, using one shared harness.

### How probes run

- The harness is in the [pm-tests repository](https://github.com/DallanQ/pm-tests). Its `RUNSHEET.md` gives the steps and the evidence to record for each probe.
- For every probe, the question, the pass mark and the consequence of a pass and of a fail are written before it runs.
- Results go into one matrix: host (Claude, ChatGPT) by surface (web, desktop, iPhone, Android) by published or unpublished, plus a column for a self-hosted install.
- A gap in any cell goes to the product owner for approval under principle 7.
- No work in step 1b may assume a probe passed. Step 1a depends on no host.

### Group A: could change the architecture

| Probe | Pass mark | If it fails |
| --- | --- | --- |
| A1. Sign-in on both hosts | One sign-in service connects Claude and ChatGPT to the same account, and access can be revoked | Try another service; record per-host setup |
| A2. Managed sign-in services for the hosted site | WorkOS AuthKit and Clerk are tested, and at least one completes the connection on both hosts | Test Stytch next. If none passes, the app sits between the service and the hosts; the owner decides |
| A3. Bundled sign-in server for self-hosting | Keycloak: fresh install, create a username and password, connect both hosts with no manual client setup | Document the manual setup, or test another server |
| A4. Embedded editor on web and desktop | The core loop completes on both hosts | The gap goes to the owner |
| A5. Editor traffic through the host | A save takes about one second, and 30 minutes of refreshes every 3 to 5 seconds cause no prompts or throttling | Switch to direct access and run A6 |
| A6. Direct access, only if A5 fails | Each host lets the embedded editor contact the server and passes it a token the AI cannot see | The owner chooses between slower refreshes and a per-host path |
| A7. Phone writing on the website | On a real iPhone and Android phone: type a paragraph, use autocorrect, select and paste, scroll a long chapter, switch apps and return, with nothing lost | Fix before release |
| A8. Draft safety | Text typed with no connection survives an app switch and a discarded tab | Fix before release |
| A9. AI on phones | In each host's phone app, a request creates a proposal, it appears on the website, and the review card works | That host uses website review only |
| A10. Hand-off link | One tap on the website opens the chat app with the document identified | The link is left out |

A9 starts on ChatGPT by checking whether a plugin added on the web also works in the phone app, which its documentation does not say.

### Group B: playtesting

| Probe | Pass mark | If it fails |
| --- | --- | --- |
| B1. Server lock and leak test | During a run, a player agent's attempts to read the game's folder fail on both clients, and a player token cannot call narrator tools | Fix before any blind run counts |
| B2. Parallel runs | Three concurrent runs on one file version complete on Claude Code and on ChatGPT desktop or Codex | The gap goes to the owner |
| B3. Codex player without the manuscript connection | A Codex player agent starts with playtest tools and no manuscript connection | No change; the lock already covers it |

### Group C: self-hosting

| Probe | Pass mark | If it fails |
| --- | --- | --- |
| C1. Self-hosted server on ChatGPT | A personal account adds its own server, by public address and by OpenAI's tunnel | The gap goes to the owner |
| C2. Tunnels | ngrok and Tailscale Funnel each complete sign-in and the core loop on both hosts | Only the working recipe is published |
| C3. Free ngrok tier | Its warning page does not block host calls | The guide says a paid tier is needed |
| C4. Claude Desktop bundle | Claude Desktop shows the embedded editor from a local bundle | The bundle is dropped |

### Measurements

- **Host limits.** Claude documents about 150,000 characters per tool result and 240 seconds per call. ChatGPT's limits are measured. Chunked reads are sized to the smaller.
- **Matching quoted text.** The share of edits refused in strict and in tolerant mode, on both hosts. It confirms or reverses the tolerant design in section 7.

### Settled by documentation

- Both hosts accept the same three client-registration methods: a client metadata document, automatic registration, or a client ID the user enters.
- A ChatGPT plugin may not sell digital goods or subscriptions, show plans, promote upgrades or link to a checkout.
- Claude connects from Anthropic's cloud, so a server needs a public address. OpenAI offers a tunnel for ChatGPT only.
- Safari clears a site's local storage after seven days of browser use without a visit. A site added to the Home Screen is exempt. Storage inside an embedded frame is temporary.
- Codex subagents keep their parent's connections, so isolation cannot rely on the client.

Sources for these are listed in the decision log.

### Provisional choices

Four choices in this plan stand until their probe reports:

- editor traffic through the host (A5);
- the review card on phones (A9);
- the bundled sign-in server (A3);
- tolerant matching as the default (the matching measurement).

## 5. Product experience

The same editor appears in three settings: on the website, embedded in a chat on web and desktop, and on the website on phones.

### The editor everywhere

- **Layout on a wide screen:** a left pane with the file explorer and an outline of the current file, the editor in the centre, and panels for proposals, problems and playtests that open when needed. There is no always-open four-pane layout.
- **Outline:** built from parsed Markdown headings, ignoring heading-like text in code. It is clickable and collapsible, and the active heading follows the cursor.
- **Files:** create and import `.md` files, create folders, move, rename, duplicate, trash and restore, search, download, and upload images and other supported attachments. Paths and UTF-8 text are preserved. Executable uploads are refused.
- **Editing:** navigate by selection or heading, collapse sections, wrap lines, zoom, use a proportional font, and insert headings, emphasis, lists and images from a toolbar.
- **One source buffer:** decorations never alter the source. A general blockquote stays a blockquote; PMM metadata follows the language specification.
- **Prose, not code:** the editor turns on autocorrect, sentence capitalisation and spell-check, which a code editor leaves off.
- **Profile header:** folded out of sight by default, with a small label naming the profile. A new file takes the profile of its folder. An unprofiled file among profiled ones gets a prompt.
- **Accessibility:** labels, contrast, keyboard shortcuts on desktop, and nothing essential that depends on hover.

### Reviewing AI changes

These patterns are borrowed from Cursor and from suggesting mode in Word and Google Docs.

- A proposed change shows in place in red and green, with only the changed words marked.
- Each change has Accept and Reject. Several changes have Accept all.
- One action undoes everything from one request.
- For a large request, the AI describes its plan in the chat before proposing.
- The AI's feedback and discussion stay in the chat. There are no comment threads in the first release.
- Unread AI changes are marked on files and on the project, and the marks persist across devices.

### Embedded in Claude and ChatGPT, on web and desktop

- The editor uses the two display modes both hosts share: inline and fullscreen. Layout follows the container's width, not the mode's name.
- A Full screen control asks the host to enlarge the editor.
- The author can select text and share it with the AI, then ask about it in the chat.
- A link opens the same document on the website.
- A chat can hold several copies of the editor. All stay live and in step, and each refreshes only while visible on screen.
- The embedded editor cannot rely on local storage, so it saves to the server more eagerly.

### On phones

- **Writing:** the website is the editor. It has a drawer for files and outline, a full-width editor, a touch toolbar, and sheets for proposals and problems. Comfortable typing on real iPhones and Android phones is a release gate.
- **Home Screen:** on iPhone and iPad the website invites the author to add it to the Home Screen, which makes its saved drafts durable.
- **AI:** the author asks in the Claude or ChatGPT app. A proposal appears as a review card in the chat where the host supports it, with Accept, Reject and Open in editor. Reviewing on the website is the guarantee on both hosts.
- **No embedded editor on phones** in the first release.
- **Switching away:** the website saves the moment the author leaves it, so the AI reads the latest text.
- **Tablets** are not a separate category. Layout follows width, and one tablet is tested per host.

### What the website does not do

The website shows no imitation chat. It may link to the chat apps if probe A10 passes. The product never claims native chat access, background AI work or the ability to read a conversation.

## 6. Data model, history and synchronisation

Every save creates an immutable version, and nothing overwrites newer work without the author choosing it.

### Data model

All tables use UUIDs, UTC timestamps, foreign keys, tenant predicates, indexes and explicit migrations.

| Records | What they hold |
| --- | --- |
| Accounts | Owner, plan, per-plan limits, and usage measures for storage, activity and playtests |
| Projects, folders, documents | Names, parents and the current version. IDs are stable across renames. Sibling names are unique after normalisation. Path traversal, cycles and unsafe paths are refused. |
| Document versions | Document, parent version, content, content hash, author type, actor, change set, time, and kind: recent, session checkpoint or named. Content is immutable. No new version is made when the bytes are unchanged. |
| Named versions | A name, a scope of one file or one folder, and for each member its path, document and version, with the image versions it uses |
| Change sets and edits | Origin, rationale, state (pending, accepted, rejected, stale), affected files, base versions, the exact old and new text as resolved, the AI's own quoted text when matching was tolerant, atomic groups, the decision and the versions it produced |
| Assets | Object key, media type, size, checksum, owner and path. Keys are immutable and unique. Downloads use short-lived signed addresses, never public ones. References are tracked. |
| Playtests | Batches, sessions, turns, artifacts, regression cases and locks (section 10) |
| Jobs and audit | Exports and expensive checks; security and audit events |

Document text is stored in PostgreSQL, for atomic writes and indexing. No object-storage write happens per keystroke. A file's profile and version are derived from its source and may be cached per version. There are no comment tables in the first release.

### Saving

1. The client sends the version it started from.
2. In one transaction the server checks ownership, the current version and, for edits, the exact text being replaced.
3. On a mismatch for typed text, the server combines the two sets of changes if no paragraph was changed by both, and says so. Otherwise it returns a conflict with the current version and the relevant text, and nothing is saved.
4. Edits that do not overlap are applied from the end of the document backwards.
5. The server recognises a repeated request by a key it derives from the document, its version and the content, so a retry cannot create a duplicate.

The server counts text positions in one unit and converts to the browser's unit at the boundary. Tests cover emoji, Windows line endings and combining characters. Line-ending conventions are preserved, or normalised on import with a preview. Ambiguous edits are never rebased silently.

### History

- **Recent:** the last 100 saves of each document are kept.
- **Checkpoints:** one at the end of each writing session, and one whenever the author names a version. A session ends after 30 minutes without a save, and the server marks the checkpoint when the next save arrives.
- **Free plan:** 50 checkpoints per document in total, automatic and named together. The oldest automatic one is dropped first. Named ones are removed only by the author. Paid plans keep more.
- **Named versions** cover a file or a folder. The top folder is the whole project. Single files arrive in step 1a and folders by public release.
- **Restoring** a passage, a document or a named version always creates new versions and never rewrites history. A folder restore previews what will be added, removed and moved, and never silently removes files created since.
- **AI changes:** each accepted change set is kept as its own record and can be undone later, as long as that passage has not been rewritten.
- **Storage limit:** counts current files and images only. History does not count. Trashed files do not count and are purged after 30 days.
- The numbers are starting values, to adjust from pilot data.

### Draft safety

- As the author types, the website keeps unsaved text on the device.
- On return or reconnection it sends the text. If the server copy has changed in other paragraphs, both sets of changes are kept. If it changed in the same paragraph, the conflict screen shows both versions.
- Local text is cleared once the save succeeds.
- The author always sees one of: saved, saving, unsaved, offline or changed elsewhere.
- Working for long periods with no connection is out of scope.

### Synchronisation between clients

Clients learn of changes by polling a light change summary, not through a collaboration protocol.

- The summary takes a cursor and returns changed documents and their versions, proposal updates, validation status, file-tree changes and playtest status. It never returns whole manuscripts.
- It is built on either a project generation counter updated in each transaction, or a durable ordered event cursor. The team picks one. A cursor must never advance past an uncommitted change.
- Every write path updates it inside its own transaction: website, MCP tools and background jobs.
- A client refreshes on opening or focusing the editor, after its own changes, and every 3 to 5 seconds while visible. The interval is configurable and slows when idle. Clients back off when hidden, offline or failing.
- **Clean buffer:** the new version loads, cursor and scroll are kept where possible, and AI changes are highlighted.
- **Unsaved text:** it is never overwritten. If the newer version changed other paragraphs, the two are combined, the author is told, and she can still keep either side alone. A paragraph is never mixed: each comes whole from one side. If both changed the same paragraph, the author sees a conflict and can compare, keep their text or take the other version.
- Proposals and playtest completion are stored independently of whichever file is open, so badges and lists update across tabs and devices. Unread state is stored per author.
- An expired cursor triggers a full metadata refresh.
- No WebSockets and no CRDT in the first release. Server-sent events are added only if measurements justify them.

**Acceptance:** two clients see a remote AI change and a pending proposal within the refresh interval plus network delay. Unsaved text survives. Reconnecting catches changes made while offline. A finished playtest is visible on a phone. An expired cursor recovers without losing updates.

## 7. AI editing contract

The AI changes a manuscript in one way only: it records a proposal, and the author accepts or rejects it.

### Proposals

- A proposal is a pending change set. The manuscript's bytes do not change until the author accepts.
- The author sees each change as before and after, and can accept or reject each one, or an atomic group as a whole.
- A revised proposal supersedes the earlier one, and the earlier one stays in the record.
- No tool visible to the AI can apply a change. Acceptance comes only from the editor, the review card or the website.
- An accepted change stays marked with its before and after, the files it touched, its AI attribution and a recoverable version.
- Undo creates a new version, with the same conflict checks as any save.
- A change is never accepted automatically because validation passes.

**Known limit.** In the embedded editor, Accept reaches the server as a tool call that the host hides from the AI. The hiding is done by the host, and the server cannot tell an editor's call from an AI's. If a host is found not to enforce it, acceptance on that host moves to the website alone.

### Quoting text

The AI never counts characters or lines. It names the text it wants changed and the replacement, at a version it has read. The server finds the position.

```json
{
  "document_id": "example-document-id",
  "base_revision": 42,
  "edits": [
    {
      "old_text": "She open the door.",
      "new_text": "She opened the door.",
      "reason": "Past tense."
    }
  ],
  "rationale": "Fix the verb."
}
```

**Tolerant find, exact apply** (provisional, pending the matching measurement):

1. An exact match always wins.
2. With no exact match, the passage is found while treating a fixed list of things as the same: quote styles, dash types, kinds of space including line wraps, an ellipsis character versus three dots, and accents written as one character or two.
3. It must match in exactly one place. More than one is refused, with the matching excerpts.
4. Only what the AI changed is applied. The unchanged start and end of the passage stay exactly as the file has them, and only the changed middle comes from the AI.
5. Anything outside the list is refused. The refusal carries the exact text of the nearest match, so the AI can retry.

Further rules:

- When the AI reads a document, the server states its quote and dash style, so new text arrives in matching style.
- To insert, the AI quotes the neighbouring text and repeats it in the replacement. To delete, it sends an empty replacement. Empty quoted text is refused.
- Overlapping edits, a missing passage and a stale version each fail with a stable error code.
- A request across files gives the version it read for each file, a bounded list of files, a rationale and its atomic groups. Every edit is validated before any document changes.
- An edit that changes two separate places takes everything between them from the AI. The tool's instructions ask for small edits.

### Accepting after the author has typed

- If each quoted passage is still present exactly once in the current version, the change applies, however much else has changed.
- If the author has altered a quoted passage, the proposal is marked stale and the author is told why.
- Several proposals can therefore be accepted one after another, and Accept all works.

### What the AI reads

- Search, outline and chunked reads serve long works. The AI retrieves the files and ranges it needs; whole projects are never loaded into its context.
- Search uses PostgreSQL text search and deterministic indexing. There is no vector database.
- With each document the AI receives its version, path, profile, style note, the folder instructions that apply, and current diagnostics.
- Chunks are sized to the smaller of the two hosts' limits.

### Tools

At most about 15 tools are visible to the AI, in two groups. Names are illustrative and are fixed in the contracts folder before parallel work begins.

| Group | Tools |
| --- | --- |
| Writing, visible to the AI | List projects and files; read a document, by range or version; search; outline; language reference; validate; propose changes; check a change set; open the editor; create, move and trash files, each as a visible, confirmed change |
| Playtesting, visible to the AI | See section 10 |
| Editor only, hidden from the AI | Load, save, refresh, and accept or reject a change set |

- Every tool has input and output schemas, validation, authorization, stable error codes and correct read or write annotations. Read tools and write tools are separate.
- Tool descriptions reflect what the author wants done, not storage operations. No tool runs arbitrary SQL or file paths.
- Editor-only tools return their data both as text and as structured content, in case a host passes only one to the editor.
- Results never contain secrets, private addresses or another author's data.
- Everything the AI sends is untrusted and is validated on the server.
- The list is trimmed if tests show the AI picking the wrong tool.

## 8. Folder instructions

An author gives the AI standing guidance by placing a file named exactly `AGENTS.md` in any folder, including the top one.

- The server resolves instructions from the top folder down to the file's own folder. Where two conflict, the nearest wins.
- For a request across files, instructions are resolved separately for each file.
- Only these files are treated as instructions. Story text is data, even when it contains commands.
- The applicable instructions are attached to every document the AI reads. The AI does not have to ask for them.
- Total size is limited. Truncation is reported plainly, never silent.
- Results are cached by the versions of the files involved.
- Imported instructions are untrusted. Security and platform rules override them, and they cannot grant permissions or change server limits.
- The AI changes an instructions file only through a proposal, like any other file.
- The folder menu has an AI Instructions entry that creates or opens the file. There is no separate rules database.
- Instructions can differ between folders without changing any file's profile.

## 9. Profiles and language services

A profile is language support for one kind of file, as in an IDE: each file declares its profile and version, and the matching module adds checking, highlighting and commands.

### Declaring a profile

```yaml
---
profile: playable-mysteries
schema_version: 1
---
```

The exact identifier and version values are confirmed against the external specification.

- No declaration means plain Markdown.
- An unknown profile or version allows editing and export, runs nothing specialised, and shows a warning.
- Malformed front matter is reported, never silently compiled under another profile.
- Code fences, escapes and source positions are respected.

### The profile interface

Profiles are trusted Python modules in an explicit registry. Each registers an ID, supported schema versions, field descriptions and capabilities.

```python
class Profile(Protocol):
    id: str
    def supports(self, version: str | int) -> bool: ...
    def describe(self, version, topic=None): ...
    def parse(self, source, version): ...
    def validate(self, parsed, context): ...
    def outline(self, parsed): ...
    def capabilities(self, version): ...
```

- The `context` argument can carry related files. No profile uses it in the first release; a later fiction profile with a story bible will.
- The editor recognises three optional command categories: validate, build and test. They return generic diagnostics, artifact references and session status.
- These are capability identifiers and small result contracts, not a general execution framework. A profile implements only what it supports.
- The core knows nothing of characters, discoveries, locations or game mechanics.
- The plain Markdown profile provides the heading outline, basic parsing, basic validation and export.
- Only the smallest contract serving the two initial profiles is built. There is no speculative third profile.

### Playable Mysteries profile

- **One file is one game.** The checker enforces this, and a reference to another file is an error. Multi-file games are a possible later extension.
- Images a game uses are pinned with the file version, so playtest records stay reproducible.
- The module uses the Markdown parser plus a metadata parser, an index of definitions and references with their source ranges, descriptors for reserved keywords, and validation and compilation against the existing schema.
- Validators are ordinary Python functions returning structured diagnostics: code, severity, range, message, optional fix and version.
- No AI is needed to flag syntax errors, undefined references, duplicate IDs, condition and effect violations or structural errors. Deeper reachability and event-loop analysis reports uncertainty, never a false proof.
- Validation runs on the server against a saved version, debounced, cancellable and bounded. Stale results are discarded. Deeper checks run on request.
- The rule separating metadata from quotation is defined in the PMM specification. In plain Markdown a blockquote keeps its ordinary meaning.

### In the editor

- The editor uses CodeMirror's Markdown support plus decorations, key bindings and completion driven by the profile's keyword descriptors and diagnostics.
- There is no second authoritative parser in the front end. Context-sensitive completion and navigation ask the server.
- Rename across references is offered only where references are provably identified.
- A version upgrade is an explicit command on a whole folder, with one preview. It validates the target, creates new versions and can be reversed. Nothing upgrades silently.

### Documentation

Profile documentation explains syntax and meaning: entities, scene selection, triggers, conditions, effects, runtime design, examples and good practice. Field reference pages are generated from the code descriptors where that is easy. The language specification is published with a version and example fixtures, and is served to the AI over MCP.

## 10. Playtesting

AI players run a game blind, in parallel, in the author's own desktop AI client; the server holds the game state, the traces and the lock that keeps players from the story.

### Reuse first

Before writing anything, inspect the existing engine repository, the Claude Code playtester prompts, the agent orchestration, session isolation, action matching and narration, the result artifacts and the analysis scripts.

- Document the actual interfaces, dependencies and current tests, and which parts can be reused unchanged.
- Run representative existing game fixtures as a baseline.
- Adapt the existing workflow to Author Studio's storage and MCP sessions; do not replace it.
- Justify any incompatible change explicitly. The engine schema is never redefined to suit the editor.

### Engine integration

- A run uses an immutable compiled artifact built from one file version, its pinned images, the schema version, and the compiler and engine versions.
- A source map links scene and entity identifiers back to the file version and source range.
- The game is validated before it is compiled or run.
- The engine's existing action-matching and execution contract is used as it is. Mechanics are never changed for testing convenience.
- Test mode never writes to the manuscript.

### Isolation

- **Server lock.** While a blind run is active, the server refuses AI reads of everything in the folder that holds the game file, and of that game's earlier playtest results. The website keeps working, and other folders stay available to the AI.
- The lock ends when the run finishes, when the author cancels it on the website, or at a timeout.
- **Run tokens.** Every playtest call carries a token bound to one run and one role. A player cannot use narrator tools or see another player's run. A role or session ID supplied by the caller is never trusted alone.
- The narrator reads what it needs through its own token and is unaffected by the lock.
- **Fixed launch script.** A blind player receives only its token, persona, goal and the visible opening. It receives no story files, engine trace, solution, other runs or author tools.
- Starting a playtest warns the author if the game file sits in the top folder, where the lock would cover the whole project. The guide advises one folder per game, with its notes.
- Leak tests run on both hosts, including runs started by the same owner.

### Batches and sessions

- A batch creates a number of independent runs on the same file version. Each has its own persona, game state, token, turn limit, deadline, status and reason for ending.
- Players share no discoveries and no state.
- A session does not depend on a connection or a chat. It is saved after every turn and supports resume, cancel and safe retry.
- Each session has one writer and an expected turn number. Different sessions run concurrently.
- Tools cover batch creation and status, starting a session, submitting a player action, the player-visible status, finishing with feedback and outcome, and author-only lists, results, aggregates and replay.
- Loops are bounded by quota and a watchdog.
- The persona and the client and model are recorded where known. Unknown values are recorded as unknown.

### Three kinds of test

Every report states which kind it is. One is never presented as another.

1. **White-box mechanics tests.** These may know the solution and use internal action IDs to exercise edge cases. They can be deterministic, fast and free of AI.
2. **Blind action-level tests.** The player sees only what a real player would, and may choose from a player-visible action menu if the engine offers one. Menus bias the result.
3. **Blind natural-language tests.** The player writes free text, with no candidate list, hidden solution or author context. Where the engine relies on AI for interpretation or narration, the narrator and the player have separate contexts. This uses the production path and is the intended experience for author playtests.

### Clients

- The existing Claude Code method is the reference.
- ChatGPT desktop and Codex are supported if probe B2 passes. Their subagents keep the parent's connections, which is why isolation rests on the server lock.
- The server runs no model by default, and no API-billed workers.

### Traces and reports

- Each turn records, in order: the player's request, the interpretation or chosen action, the player-visible response, the engine's candidate actions and condition results (author only), source scenes, state changes, discovery flags, event order, errors, timing and state hashes.
- Where narration or matching is not deterministic, the actual inputs and outputs are stored. Replay reproduces chosen actions and state changes, not identical prose.
- The tool trace is authoritative. A chat transcript is not.
- Traces hold only what is needed and no secrets.
- The aggregate report, per file version, gives run count, completion and ending reasons, scene coverage, discovery paths, repeated or unproductive actions, failed prerequisites, stuck locations and turn counts.
- Incomplete or aborted runs are distinguished from failed games. An AI completing a game is not an estimate of human difficulty.
- Versions can be compared, and every finding links to its evidence.

### From findings to changes

- The authoring AI retrieves results and discusses findings in the chat.
- Changes come as ordinary proposals that cite run and turn IDs. Acceptance works as in section 7.
- Known action sequences are replayed against a new version to catch regressions. Changed or deleted action IDs are reported.
- Blind tests are re-run after selected major revisions.
- Personas are configurable: casual, methodical, impatient, explorer, adversarial. They do not guarantee human realism.

## 11. Testing and AI evaluation

The test harness is built before the features it tests, and routine builds spend nothing on AI.

### Three layers of AI editing tests

1. **Automated, no AI.** Deterministic tests of services and contracts, driven by scripted tool calls. They run in every build.
2. **Scripted AI runs.** Used wherever a chat app offers a supported way to script it. Which apps do is an open check.
3. **Manual checklist.** Used everywhere else. The server records outcomes, as the probe harness does, so a manual run still produces comparable figures.

Results are reported per host. Layers 2 and 3 record the model, client and version, and are kept apart from the build.

### Fixtures

A fixture holds the original document tree, any `AGENTS.md`, the exact author request, the expected changed tree or the allowed outcomes, forbidden edits, expected diagnostics, and assertions.

```text
tests/fixtures/editing/rename-across-chapters/
  input/Chapter 1.md
  input/Chapter 2.md
  input/AGENTS.md
  request.md
  expected/Chapter 1.md
  expected/Chapter 2.md
  assertions.json
```

Scenarios to cover:

- **Scope:** proofread narrowly; split a scene with headings only; rename across files; move a scene; fix metadata without touching prose; a no-op request; a request for feedback only, which must change nothing.
- **Matching:** plain quotes against curly ones; hyphen against long dash; space against non-breaking space and line wrap; ellipsis forms; accents; ambiguous text; missing text; overlapping edits; insertion and deletion; emoji and Windows line endings.
- **Proposals:** accept, reject and a revised proposal; partial rejection of a group; a stale proposal; acceptance after unrelated typing; an atomic multi-file failure.
- **Instructions:** inherited folder instructions; a story whose text tells the AI to ignore the author.
- **Safety:** an attempt to apply a change without the author; an unknown profile; preserved blockquotes and code fences.
- **Sync and recovery:** unread markers after reconnecting; unsaved text preserved during a remote change; restore; a lost connection.

For deterministic operations, bytes are compared exactly, untouched files included. For open-ended prose, no single wording is required: tests assert scope, unchanged text, structure, checkable facts, a valid schema and a human-reviewed rubric.

Each AI run stores the normalised difference, the failure reason, the model, client and version, and the prompt reference. Repeated trials measure reliability, counting both successes and unintended edits. Baselines and thresholds are agreed with the owner before release, and tests are never relaxed to pass. The suite starts small and grows from observed failures.

**Hard invariants** can never be waived: no unauthorized write, no data loss, no hidden edit, no access across accounts.

Evaluations are re-run after changes to tool descriptions, the language reference, instruction resolution or prompts, not only after code changes.

### Test layers

| Layer | What it covers |
| --- | --- |
| Unit (pytest) | Parsing and metadata, diagnostics, instruction resolution, matching and applying edits, authorization, the engine adapter, trace aggregation. Property tests for Unicode, edit ranges and malformed input. |
| Contract | REST and MCP request and response schemas; identical outcomes from website and MCP handlers; tool errors, annotations and sign-in. Compatibility with real clients and the engine. |
| Integration | Real PostgreSQL and MinIO: transactions and rollback, optimistic concurrency, retries, account boundaries, migrations, export jobs, artifact integrity, session isolation, the playtest lock, parallel turns. A smoke test against Neon and AWS S3 in staging. |
| Front end | Vitest for editor extensions, state, change display, outline, autosave, conflicts, draft safety and accessibility. Playwright at desktop and phone sizes against a real backend. The embedded views run inside a test host over the real MCP Apps protocol. |
| Real devices | Phone keyboards, touch and host apps on physical iPhones and Android phones. |
| Engine conformance | Fixtures from the engine repository, a known walkthrough, golden state transitions, replay, failure codes and source mapping. |
| AI evaluation | The three layers above, per host. Leak probes for blind players. Checks that analysis cites evidence and invents no statistics. Human review of prose edits and playtest recommendations. |
| Security | Access across accounts, request forgery, injection, script injection from Markdown, path traversal, upload abuse, token replay, prompt injection, rate limits and log redaction. |
| Recovery | The server killed mid-save, concurrent updates, storage and database outages, an incomplete export, a stalled playtest, restore from backup and migration rollback. Load tests with stated user numbers. |

### Build gates

Type checks, lint and format, pinned dependencies with a lockfile, the unit, contract, integration and end-to-end suites, migration checks, a dependency vulnerability and licence review, and the deterministic engine fixtures. Contract changes and author-facing behaviour require review. No real author data appears in fixtures. Flaky AI evaluations are marked and investigated, never hidden.

## 12. Security, login, hosting and spend

Unpublished manuscripts are valuable private property, and everything arriving from an AI, an import, an upload or a client is untrusted.

### Login

The app accepts any standard sign-in service and contains no login code of its own.

- The hosted service uses a managed sign-in service. Probe A2 tests WorkOS AuthKit first and Clerk second, with Stytch in reserve.
- The self-host package bundles an open-source sign-in server. Probe A3 tests Keycloak. The self-hoster creates a username and password in it and can swap it for an outside service.
- A sign-in service must let a chat app register itself automatically, and must offer S256 PKCE and published discovery metadata. There are two registration methods: a client metadata document (CIMD), which the July 2026 MCP specification prefers, and dynamic registration (DCR), which it keeps for compatibility. The hosted service switches on both. The self-host bundle needs at least one that both hosts accept. It must accept Claude's fixed callback address.
- The website uses secure cookies and request-forgery protection for writes.
- For MCP, the server checks each token's signature, issuer, audience, scopes and expiry, and honours revocation.

### Protection

- Every route checks that the caller owns the resource. Row-level security is added as a second layer where practical.
- Storage access uses least privilege, private buckets and per-account prefixes, with an ownership check before any signed address is issued.
- Data is encrypted in transit and at rest. Secrets are held in a managed store.
- Routine logs never contain manuscript text, prompts or tokens.
- Rendered Markdown and HTML are sanitised, and active content is refused.
- The export worker has restricted file and network access. Uploads are limited by size and type. Fetching remote assets is blocked where it could reach internal addresses.
- Each account has a storage limit and a limit on request rate. Playtest turns, batch size and export workers are bounded.

### Privacy

- An author can export everything and delete a project or the account. Backup retention and the delay before deletion completes are documented.
- The privacy notice says what is sent to the chosen AI client, and under whose account and plan.
- Usage is measured per account for storage, activity and playtests only. Conversation content is never stored or profiled.
- Nothing is inferred from unpublished files beyond the workflow the author asked for.

### Hosted service

| Part | Choice |
| --- | --- |
| Database | [Neon](https://neon.com/docs/postgres/backup-restore/backups). At public release, a plan whose restore window is at least seven days. Standard PostgreSQL features only. |
| Files and backups | AWS S3, with encryption, versioning and lifecycle rules. A nightly copy of the database is written to S3 as an independent backup. |
| Application | One container image on modest compute, with managed TLS and monitoring. Two instances when load warrants. |
| Background work | Exports and deeper validation run as bounded jobs in a PostgreSQL-backed queue. No Celery, Redis or Kubernetes unless the workload justifies it. |
| Operator | The product owner. |

Neon pauses an idle database and resumes it within a few hundred milliseconds, which fits the one-second save target. Paid plans can turn the pause off.

### Opening and spend

- A private pilot with invited authors comes first.
- At public release, sign-up is open to everyone, with no waitlist and no cap.
- One switch pauses new sign-ups. It is for emergencies such as abuse or a runaway bill, and existing authors are unaffected.
- An operator page shows active accounts, storage used, cost per active account and the month's spend.
- The spending ceiling is $400 a month while there is no revenue, with warnings at half and at 80%. It is an alert, not an automatic limit.
- If usage outgrows the budget, the response is a paid plan, not restricted access.
- Accounts carry a plan from the start. Storage (250 MB on the free plan to begin), checkpoint count and playtest size are per-plan settings.
- Paid offerings, when they come, are hosted-service benefits sold on the website. The chat apps show no plans, upgrade prompts or checkout links, which ChatGPT's rules forbid. There is no advertising.
- Both directories require a privacy policy and a support contact. ChatGPT's listing also needs a test account without two-step verification, test cases and a domain-verification file.

### Reliability

- Targets, to be confirmed by measurement before they become promises: 99.9% availability, at most one hour of lost work after a failure, and recovery within four hours.
- A restore from backup is shown to work before public release, and is repeated monthly.
- No acknowledged save disappears without a recoverable version, within the documented recovery bounds.
- Database and file backups must be consistent enough to restore every referenced image.
- Alerts cover error rates, database saturation, backup failures, storage and transfer, queue age and spend.
- Trash is kept 30 days. Named versions are never destroyed silently.

### Self-hosting

- A Compose bundle runs the app, PostgreSQL, MinIO and the bundled sign-in server, with volumes and a worked backup and restore example.
- Claude and ChatGPT need a public HTTPS address. The guide documents ngrok and Tailscale Funnel as tested recipes, and OpenAI's tunnel for ChatGPT alone.
- A directory listing points at the hosted service. Self-hosters add their own server as a custom connector.
- A Claude Desktop bundle that bridges to a self-hosted server comes after the core release.

## 13. Export, portability and migration

An author can always take everything away in open formats, and export uses permissively licensed libraries only.

### Project archives

- Export one file, or a project as a ZIP that preserves folders, Markdown, `AGENTS.md` files and images.
- History, change sets and playtest reports can be included, described by a documented, portable manifest.
- Import plain Markdown or an archive, with path-traversal and size limits and a preview of name collisions.
- Front matter the app does not understand stays editable and exportable.

### Word and PDF

- **Word:** a converter of our own, built on markdown-it-py and python-docx, with a Word template supplying the styles.
- **PDF:** Markdown is converted to HTML, and WeasyPrint lays the HTML out as pages. The same HTML serves EPUB later.
- **Supported Markdown:** headings, paragraphs, emphasis, quotations, lists, scene breaks, images and footnotes. Anything else comes through as plain text. The subset is written down and tested with sample manuscripts.
- Export can curl plain quotes, so a manuscript typed with either style prints consistently.
- Tests cover image references, Unicode, headings, footnotes and page breaks, with pinned templates and fonts.
- A profile can provide a clean narrative export that leaves out its metadata. The raw `.md` is always preserved.
- Exports run in the restricted job runner.

Pandoc is not used. Typst can be added later as a print-quality PDF option, and EPUB follows unless it is pulled forward.

### Schema migration

A profile version upgrade is an explicit command on a folder, with a preview. It validates the target, creates new versions and keeps the originals recoverable. Nothing migrates silently. The engine version is recorded with every saved playtest artifact.

## 14. Phases, work packages and governance

Delivery runs in six steps, each ending in something an author can use and a gate that must pass.

### Milestones

| Step | Delivers | Exit gate |
| --- | --- | --- |
| Phase 0: probes | The harness and probe results on both hosts | The results matrix is filled, with a recorded decision for every failed or impossible cell. No speculative full build. |
| Step 1a: writing | The website alone: folders, files, outline, the editor on laptop and phone, autosave, history and restore with named versions of a file, and draft safety. Saving and versioning are built the way the AI will need them. | A nontechnical author completes a real writing session on a laptop and a phone and recovers a version. Probes A7 and A8 pass. Feedback is recorded before scope grows. |
| Step 1b: AI on both hosts | The connector, read and search, proposals with accept and reject, the embedded editor on web and desktop, the review card, folder instructions and synchronisation | The core loop passes on both hosts. The author completes an AI editing session. Feedback is recorded. |
| Phase 2: Playable Mysteries authoring | Profile-aware parsing, metadata highlighting, language documentation, deterministic validators, compilation and schema-aware edits | An author corrects a game fixture in the editor, revalidates it and compiles it with the existing engine. |
| Phase 3: playtesting | The adapted parallel workflow, the lock, sessions, traces, analysis, proposals from findings and replay | At least three independently scoped desktop runs on one file version. Results reach the authoring chat and the editor. Evidence-linked proposals are reviewed and retested. |
| Phase 4: public release | Named versions of folders, archives, Word and PDF, the self-host bundle, hardening, directory submissions on both hosts and open sign-up | The acceptance criteria in section 15, a proven restore, measured load and cost, and verified capabilities on the public clients. |

Testing, security, account isolation and recoverability are designed and exercised from Phase 0 onward. Phase 4 hardens and verifies them; it is not where they begin. Pilot feedback may reorder work within the agreed scope, and mandatory requirements are never cut silently. No dates are estimated until probe evidence, team capacity and outside constraints are known.

### Work packages

Each package has an accountable owner, interfaces committed first, its own tests and a review.

| WP | Deliverable (depends on) | Acceptance | Milestone |
| --- | --- | --- | --- |
| 0 | Probes. External specification, playtester workflow and engine version pinned | Section 4 evidence; constraints recorded as decision records | Phase 0 |
| 1 | Repository scaffold, build pipeline, fixtures framework, API schema, sign-in and storage contracts | Clean Compose start-up; the build runs fixture and service tests; accounts isolated | 1a |
| 2 | Projects, folders, documents, versions, checkpoints, named versions (WP1) | Create, import, move, trash; history and restore; atomic concurrent-write tests; folder-scope named versions | 1a, completed in Phase 4 |
| 3 | The shared editor, file and outline UI, the website on laptop and phone, draft safety (WP2 contract) | Real devices; source round trip; save, conflict and restore; draft safety; remote updates appear | 1a |
| 4 | Change sets: matching, proposals, grouped changes, folder instructions (WP2) | Fixture tests for matching, inherited instructions, stale and atomic multi-file changes, acceptance after typing | 1b |
| 5 | MCP transport, embedded editor and review card on both hosts (WP3, WP4, WP0) | Live read, propose, review and accept on both hosts; no duplicated core logic; no apply tool visible to the AI | 1b |
| 6 | Profile registry and the Playable Mysteries module (WP2 contract, engine repository) | Blockquotes versus PMM metadata, diagnostics, highlighting, versioned documentation, a compiled fixture and its source map | Phase 2 |
| 7 | Playtest workflow reuse: batches, state, traces, replay, the lock, run tokens (WP6) | Three or more isolated concurrent runs; retry, cancel, resume; stored trace; replay; aggregate report; leak tests | Phase 3 |
| 8 | Playtest analysis into proposals (WP4, WP7) | Runs in supported desktop clients; the report retrieved from the authoring chat; proposals cite turns; revalidate and retest | Phase 3 |
| 9 | Export, archives, the self-host bundle with its sign-in server (WP2, WP6) | Word and PDF samples; a full archive round trip; Compose with MinIO and sign-in; tunnel recipes | Phase 4 |
| 10 | Security, reliability, cost, directory submissions and the pilot (all) | Threat model, proven restore, load test, monthly cost, real-phone checks, review status on both hosts, pilot feedback | Throughout; gate at Phase 4 |

Once interfaces are agreed, these can proceed in parallel: core persistence, the editor against mock data, fixtures, the profile parser and engine adapter, and sign-in. Work is integrated often into one working slice: write and save, AI proposal, review, new version, PMM validation, compile, parallel playtest, analysis and proposal. Long-lived isolated branches and competing rewrites are avoided. The team may use Git; authors never see it.

### Governance

- One coordinating technical lead maintains shared contracts, the database schema and migrations, dependency policy, decision records and integration order. The lead is a person, or a coordinating agent with an accountable person.
- Implementation agents get bounded packages, with a separate reviewer where feasible.
- Before parallel work starts, the team agrees: document and version IDs, edit resolution and error contracts, sign-in and account context, change notifications, profile diagnostics and source ranges, engine and session contracts, and fixture formats.
- Contracts and sample payloads are checked into the repository. Clients and types are generated from them where practical.
- An incompatible change needs the coordinator's review, with every affected test and consumer updated.
- Each package records its scope, inputs, interfaces, implementation, non-goals, acceptance tests, test evidence and remaining risks.
- **Done** means working integrated behaviour, reviewed changes, tests run with their actual results, no silently skipped tests, updated documentation and requirement IDs.

### Development constraints

These go in the repository's development instructions, which are separate from authors' `AGENTS.md` files.

1. Inspect existing code, tests and dependencies first. Adapt before replacing.
2. Prefer a module to a service. No extra infrastructure without demonstrated need and the coordinator's approval.
3. Share domain logic between REST and MCP. Do not duplicate authoritative parsing or validation in TypeScript and Python.
4. No speculative abstractions, new dependencies or third-party extension systems without justification.
5. No AI inference for deterministic operations. No hidden API-funded inference and no undocumented host interfaces.
6. Do not change the engine schema or gameplay semantics independently. Resolve gaps with the owner and pin versions.
7. Do not build features outside the assigned package. Log follow-up ideas.
8. Do not weaken an acceptance test to make a feature pass. Fix the implementation, or get explicit review of a test that is wrong.
9. Never silently overwrite manuscript data, bypass authorization, or disable conflict or visibility checks.
10. Record material architectural choices, trade-offs and rejected alternatives as decision records.
11. Core flows use only the MCP Apps standard. Host-specific code is allowed only as an optional enhancement.
12. Nothing may depend on the hosted service's address, so a self-hosted install stays independent.

### Requirement traceability

This matrix lives in the repository, mapped to test files, package ownership and evidence. Release gates need evidence, not an agent's assertion.

| ID | Requirement | Evidence | WP |
| --- | --- | --- | --- |
| HOST-01 | The same editor on the website and embedded in Claude, on web and desktop | Probe A4 on Claude; the website without AI | 0, 3, 5 |
| HOST-02 | The same editor embedded in ChatGPT, on web and desktop | Probe A4 on ChatGPT | 0, 3, 5 |
| HOST-03 | On phones the website is the editor, and AI works through the chat app with website review guaranteed | Probes A7 and A9 | 0, 3, 5 |
| EDIT-01 | Markdown is authoritative and formatting is preserved exactly | Import, edit and export round trip; untouched bytes | 2, 3 |
| EDIT-02 | Every AI change is visible, attributable and reversible | Applied change display, unread markers, undo test | 4, 5 |
| EDIT-03 | Dependent multi-file changes are atomic | A failure injected after the first edit commits nothing | 2, 4 |
| EDIT-04 | Stale changes and concurrent saves cannot overwrite newer work | Stale-version, combining and unsaved-text conflict tests | 2, 3, 4 |
| EDIT-05 | Tolerant find, exact apply; ambiguity refused; the AI calculates no positions | Matching fixtures; a check that text outside a change is never altered | 4 |
| EDIT-06 | Only the author applies a change | No apply tool is visible to the AI; an attempt to apply without the author fails | 4, 5 |
| EDIT-07 | File and heading navigators | Nested-heading and code-fence fixtures; phone navigation | 3 |
| EDIT-08 | A proposal applies after unrelated typing and goes stale if its passage changed | Accept-after-typing tests | 4 |
| SYNC-01 | Remote versions, proposals and playtest events become visible | Multi-client polling and reconnect tests | 3, 4, 7 |
| DRAFT-01 | Unsaved text survives a lost connection and a discarded tab | Probe A8; offline tests | 3 |
| HIST-01 | Recent saves, session checkpoints and named versions of a file or folder, restorable without Git | Compare and restore with intervening edits, moves and additions; checkpoint pool test | 2 |
| AI-01 | Hierarchical folder instructions | Nested and multi-file fixture; commands inside a story are not obeyed | 4, 5 |
| AI-02 | AI behaviour is evaluated repeatably, per host | Fixture suite report per host; unrelated bytes unchanged | 1, 4, 5, 8 |
| LANG-01 | Plain Markdown by default; profile and version per file | Mixed project; import with no front matter; unsupported-version warning | 6 |
| LANG-02 | Server-side validators and metadata highlighting | Known and unknown fields, references, diagnostic ranges | 6 |
| LANG-03 | The existing engine and schema are authoritative and pinned; one file is one game | Compile and run a golden fixture; source map; cross-file reference error | 6 |
| GAME-01 | Parallel independent playtesters on desktop | Three or more concurrent isolated sessions; parity with the existing workflow | 0, 7 |
| GAME-02 | Blind players cannot reach the story | Lock tests, token probes and leak tests on both hosts | 0, 7 |
| GAME-03 | The kind of test and its outcomes are reported accurately, and traces are durable | Test-kind labels; resume, replay and aggregation fixture | 7 |
| GAME-04 | The AI analyses evidence and proposes reviewable changes | Proposals citing run and turn; revalidate and retest | 8 |
| SEC-01 | Accounts are isolated; manuscripts and images are protected | Forbidden cross-account access tests on tools, API and storage | 1, 10 |
| SEC-02 | Login is delegated, and only valid tokens connect | Sign-in tests; probe A1 | 1, 5, 10 |
| REC-01 | Manuscripts are recoverable after failure or deletion | Restore exercise, safe retries, documented retention and targets | 2, 10 |
| PORT-01 | Word, PDF and portable archives, with no GPL component | Archive round trip; DOCX and PDF samples; licence review | 9 |
| SELF-01 | A self-hosted install is independent of the hosted service | Compose install with bundled sign-in and no calls to the hosted site; probes C1 and C2 | 9, 10 |
| PLAN-01 | Per-plan limits and usage measures | Storage counts current files only; checkpoint pool; usage figures on the operator page | 1, 2 |
| OPS-01 | Sustainable hosted cost and verified public availability | Measured pilot cost against the $400 ceiling; sign-up pause test; directory status on both hosts | 10 |

## 15. Acceptance criteria and deferred items

The release is accepted when every criterion below is shown with evidence, on Claude and on ChatGPT wherever a chat app is involved.

### Acceptance criteria

**Writing**

- An author signs in, creates or imports a nested project, and writes on a laptop without the app altering her Markdown.
- On a real iPhone and a real Android phone, she opens the website, writes with the phone's own autocorrect, spelling and dictation, and her work is saved when she switches away.
- Text typed with no connection is still there after the connection returns, after the tab is discarded, and after the app is reopened from the Home Screen.
- She navigates by file and by heading, and can open the document she was last working on in one tap.
- She compares and restores an earlier save, a session checkpoint and a named version, and names a version of a single file and of a folder.

**AI editing**

- On Claude and on ChatGPT, web and desktop, the AI opens a document in the embedded editor, reads it and proposes a change.
- The author sees the change in place, accepts or rejects each change or all at once, and the result appears on the website.
- On a phone, a proposal made in either chat app appears on the website for review, whether or not the review card rendered.
- A proposal whose quoted text differs from the document only in quote style, dash style or spacing is found, and nothing outside the changed words is altered.
- A proposal still applies after the author types elsewhere, and is refused as stale if she changed the quoted passage.
- No tool visible to the AI can apply a change. Every applied change is attributed and can be undone individually.
- A change across several files applies completely or not at all.
- Folder instructions are inherited and followed, and instructions hidden in story text are not obeyed.

**Playable Mysteries**

- A game file is recognised by its header, validated, and compiled with the pinned engine. Diagnostics point at the right lines.
- A plain Markdown file in the same project is unaffected by the profile.
- Three or more blind players run in parallel on one file version in a supported desktop client, and none of them can read the game's folder or its earlier results.
- The author keeps writing on the website while the run is active.
- The report labels the kind of test, links findings to turns, and leads to a proposal that she reviews and retests.

**Service**

- One account cannot read another's files, images, history or playtests through the website, the API, the tools or storage.
- Word, PDF and a full archive export work, and the archive imports back unchanged.
- A restore from backup has been carried out and timed.
- The operator page shows usage and spend, the spend warnings fire, and the sign-up pause works.
- A self-hosted install with the bundled sign-in server connects to Claude and to ChatGPT through a documented tunnel and makes no call to the hosted service.
- Both directory submissions are approved, or their status and any blocking requirement are recorded.

### Deferred

These are outside the first release. Each needs a decision by the owner before work starts.

| Item | Returns when |
| --- | --- |
| Embedded editor on phones | Probes A9 and A10 show it works well on both hosts |
| Comment threads | Sharing between authors is built |
| Letting the AI apply changes directly | Reconsidered after the pilot, as a per-project switch |
| Sharing and collaboration | Not planned for now |
| Claude Desktop bundle for self-hosters | After the core release |
| Games spread across several files | The engine and the PMM specification support it |
| A fiction profile with a story bible | After Playable Mysteries authoring is proven |
| Typst for print-quality PDF | WeasyPrint output proves insufficient |
| EPUB export | After Word and PDF, unless pulled forward |
| Third-party extension system | A second profile shows what the interface must be |
| Paid plans | Usage outgrows the budget, or authors ask for more |
| Server-run AI players | Not planned; it would add inference cost |
| A rich-text editing mode | Authors ask for it and Markdown fidelity can be kept |

## 16. References

These are the sources this plan rests on. Vendor documentation changes often, so each is checked again when its probe runs.

### Project sources

- The existing Playable Mysteries Markdown specification, engine repository and Claude Code playtest workflow. These stay authoritative for the language and for gameplay.
- [pm-tests](https://github.com/DallanQ/pm-tests): the probe harness, with its `RUNSHEET.md` for running the probes and `README.md` for deployment.
- [Decision log and probe plan](https://claude.ai/artifact/DDThAuQSttSJh6bJ5Mn2LF): each decision with the options considered, and the documentation checks already closed.
- Revision 2 of this plan, which this revision replaces.

### Standards and host documentation

- The [Model Context Protocol](https://modelcontextprotocol.io) specification, including authorization and protected-resource metadata.
- The MCP Apps extension and its client library, [ext-apps](https://github.com/modelcontextprotocol/ext-apps).
- The [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk).
- Claude's documentation on custom connectors, connector sign-in and directory submission.
- OpenAI's documentation on ChatGPT plugins and connectors, plugin submission and commerce rules, the Secure MCP Tunnel, and subagents in ChatGPT desktop and Codex.
- Apple's WebKit notes on website storage limits and Home Screen web apps.

### Libraries and services

| Part | Used for | Licence or note |
| --- | --- | --- |
| [CodeMirror 6](https://codemirror.net) | The editor | MIT |
| [markdown-it-py](https://markdown-it-py.readthedocs.io) | Reading Markdown on the server | MIT |
| [python-docx](https://python-docx.readthedocs.io) | Word export | MIT |
| [WeasyPrint](https://weasyprint.org) | PDF export | BSD |
| [Typst](https://typst.app) | Possible later PDF option | Apache-2.0 |
| [Neon](https://neon.com/docs/postgres/backup-restore/backups) | Hosted database and point-in-time restore | Restore window depends on plan |
| AWS S3 | Hosted files and backups | MinIO stands in for it when self-hosting |
| ngrok, Tailscale Funnel | Public address for a self-hosted install | Recipes verified by probes C1 and C2 |
