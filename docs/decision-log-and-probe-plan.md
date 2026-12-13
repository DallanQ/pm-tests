# Author Studio decision log and probe plan

> This file is a copy exported on 12 December 2026. The living document is at <https://claude.ai/artifact/DDThAuQSttSJh6bJ5Mn2LF>.

Dec 12, 2026 · Dallan Quass

Seventeen design decisions for Author Studio are settled and recorded here, with the probes that test what is still unknown. Revision 3 of the implementation plan applies the changes listed near the end.

Revision 3 is written: [Author Studio implementation plan, revision 3](https://claude.ai/artifact/3FN79u8bDJbN68eMeN6YBQ).

## Principles

Seven standing rules apply to every decision below.

1. **Simple first release.** Build clean seams for later extension. Build no extension machinery ahead of need.
2. **Two required hosts.** The system works on both Claude and ChatGPT.
3. **Portable core.** Core flows use only the MCP Apps standard and plain MCP tools. Anything one host offers alone is an optional enhancement, and no acceptance criterion depends on it.
4. **Independent self-hosting.** A self-hosted install has no dependency on the hosted site or server: no hardcoded addresses, no calls home, and the embedded editor's code is served by the install itself.
5. **Generic editor.** The core is a Markdown editor for nontechnical authors, with files in any folder layout. Profiles add behaviour per file, as language support does in an IDE.
6. **Proven patterns.** AI review borrows from Cursor and from the suggesting mode of Word and Google Docs.
7. **No sharing yet.** Sharing with other authors is out of scope. Two habits stay: every change records who made it, and every access check goes through one place.

## Decisions

All seventeen were settled by the product owner on 12 December 2026.

### 1. Parity between hosts

A defined core loop must pass on both Claude and ChatGPT before release. Everything else ships per host and surface, with each gap approved by the owner.

- The core loop: open a document, read it, propose a change, review it, accept or reject, and see the result on the website.

### 2. Surfaces

On web and desktop the editor is embedded in the chat; on phones the website is the editor.

- **Web and desktop:** the full embedded loop is core on both hosts.
- **Phones, writing:** the website is the editor. Comfortable typing on real iPhones and Android phones is a release gate.
- **Phones, AI:** the author asks in the Claude or ChatGPT app. Proposals appear as a review card in the chat where the host supports it, with Accept, Reject and an Open in editor link. Reviewing on the website is the guarantee on both hosts.
- **Phones, embedded editor:** not in the first release.
- **Tablets:** no separate category. Layout follows screen width, and one tablet is tested per host.
- The website saves when the author switches away, so the AI reads the latest text.

### 3. AI edits

The AI proposes and the author accepts. There is no direct-edit mode.

- Every change set waits for acceptance, with keep or reject per change and Accept all.
- A standing auto-apply switch is reconsidered after pilot feedback.

### 4. Blind playtest isolation

The server enforces isolation, so it does not depend on either client.

- While a blind playtest runs, the server refuses AI reads of everything in the folder that holds the game file, and of that game's earlier playtest results. Website editing continues, and other folders are unaffected.
- The lock ends when the run finishes, when the author cancels it on the website, or at a timeout.
- Every playtest call carries a run token bound to a role, so a player cannot use narrator tools or see other players' runs.
- Runs start from a fixed launch script, and leak tests run on both hosts. The guide advises keeping each game in its own folder, and starting a playtest warns if the game file sits in the top folder.

### 5. Embedded editor traffic

Saves, refreshes and accepts travel through the host as tool calls only the editor can make.

- Pass mark: a save completes in about one second, and background refreshes cause no visible prompts or throttling.
- Direct access to the server is used only if that pass mark fails on either host.
- The refresh interval is configurable and slows when the editor is idle. Several embedded copies of the editor in one chat all stay live, and each refreshes only while it is visible.

### 6. Profiles

Each file declares its profile and version in a header, and an extension acts on files with its profile.

- One file is one game. This is a rule of the Playable Mysteries extension, enforced by its checker. A reference to another file is reported as an error.
- Images a game uses are pinned with the file version, so playtest records stay reproducible.
- The core allows an extension to consider related files. No extension does so in the first release. A later fiction extension with a story bible will need it.
- The editor carries the header burden: a new file takes the profile of its folder, the header is folded with a small profile label, and an unprofiled file among profiled files gets a prompt.
- Version upgrades run on a whole folder with one preview.

### 7. First usable steps

Phase 1 is split so that writing ships before AI.

- **Step 1a, the website alone:** folders, files, outline, the editor on laptop and phone, autosave, history and restore, and draft safety. Saving and versioning are built the way the AI will need them.
- **Step 1b, AI on both hosts:** the connector, read and search, proposals with accept and reject, the embedded editor on web and desktop, and folder instructions.
- Probes run alongside step 1a.
- Step 1b borrows these patterns: ask the AI about selected text, changes shown in place in red and green, undo everything from one request, a plan in chat before large changes, and AI discussion kept in the chat.
- Comment threads wait until sharing with other people arrives.

### 8. Hosted service

The hosted service is public and free at launch. The product owner is the named operator.

- It opens to everyone at public release, after a private pilot (decision 14). It runs on Neon for the database and AWS S3 for files, using standard PostgreSQL features only. A nightly copy of the database is written to S3, and at public release the Neon plan must give a restore window of at least seven days.
- Accounts carry a plan from the start. Storage, history length and playtest size are per-plan settings, and usage is measured per account.
- Paid offerings, when they come, are hosted-service benefits and are sold on the website, not inside the chat apps.
- Availability and recovery figures are targets until a measured period supports them.

### 9. Draft safety on phones

The website keeps unsaved text on the device as the author types.

- On return or reconnection it sends the text. If the server copy changed, the existing conflict screen shows both versions.
- Local text is cleared once the save succeeds.
- The embedded editor may not be allowed local storage, so it saves to the server more eagerly.

### 10. Login

The app accepts any standard sign-in service and contains no login code of its own.

- The hosted service uses a managed provider. WorkOS AuthKit is tested first and Clerk second, with Stytch in reserve. Both ways a chat app can register itself are switched on: metadata documents (CIMD), which the July 2026 MCP specification prefers, and dynamic registration (DCR), which it keeps for compatibility.
- The self-host package bundles an open-source sign-in server, where the self-hoster creates a username and password. It can be swapped for an outside provider. Keycloak is the server tested.

### 11. Matching quoted text

The server finds a quoted passage tolerantly and applies only what the AI changed.

- If the quoted text has no exact match, the passage is found while treating a fixed list of things as the same: quote styles, dash types, kinds of space including line wraps, an ellipsis character versus three dots, and accents written as one character or two.
- It must match in exactly one place. An exact match always wins. Anything outside the list is refused, and the refusal carries the exact text for a retry.
- The unchanged start and end of the passage stay exactly as the file has them. Only the changed middle comes from the AI.
- When the AI reads a document, the server states its quote and dash style, so new text arrives in matching style.
- This is safe because every change is a proposal the author sees in red and green before it applies (decision 3).
- The harness implements this and strict matching, switchable at run time, so the measurement compares the two.

### 12. Accepting after the author has typed

A proposal still applies if its quoted passage is unchanged.

- If each quoted passage is present exactly once in the current version, the change applies, however much else has changed.
- If the author has altered a quoted passage, the proposal is marked stale and she is told why.
- Several proposals can therefore be accepted one after another, and Accept all works.

### 13. History and the storage limit

History is kept as recent saves plus checkpoints, and does not count toward the storage limit.

- **Recent:** the last 100 saves of each document.
- **Checkpoints:** one at the end of each writing session, and one whenever the author names a version. A session ends after 30 minutes without a save, and the server marks the checkpoint when the next save arrives. A named version covers a file or a folder: single files arrive in step 1a, and folders by public release.
- **Free plan:** 50 checkpoints per document in total, automatic and named together. The oldest automatic one is dropped first. Named ones are removed only by the author. Paid plans keep more.
- **Storage limit:** counts current files and images only.
- **AI changes:** each accepted change is stored as its own record of old and new text, and can be undone later while that passage is intact.
- The numbers are starting values, to adjust from beta data.

### 14. Opening the hosted service

Sign-up is open to everyone from public release, with no waitlist and no cap.

- Before public release, a private pilot runs with authors the operator invites.
- An operator page shows active accounts, storage used, cost per active account and the month's spend.
- The spending ceiling is $400 a month while there is no revenue, with warnings at half and at 80%. It is an alert, not an automatic limit.
- One switch pauses new sign-ups. It is for emergencies such as abuse or a runaway bill, and existing authors are unaffected.
- If usage outgrows the budget, the response is to work out a paid plan, not to restrict access.
- Before public release, a restore from backup has been shown to work.

### 15. Export without Pandoc

Word and PDF export use permissively licensed Python libraries, so the install contains no GPL component.

- **Word:** a converter of our own built on markdown-it-py and python-docx, with a Word template for styles.
- **PDF:** Markdown to HTML, then WeasyPrint. The same HTML serves EPUB later.
- The supported Markdown subset is written down and tested with sample manuscripts: headings, paragraphs, emphasis, quotations, lists, scene breaks, images and footnotes. Anything else comes through as plain text.
- Typst can be added later as a print-quality PDF option.

### 16. Technical settlements

Four smaller points are settled as follows.

- **Text positions:** the server counts in one unit and converts to the browser's unit at the boundary.
- **Repeated requests:** recognised by a key the server derives from the document, its version and the edits, so a retry cannot create a duplicate proposal.
- **Tools:** at most about 15 visible to the AI, in two groups, writing and playtesting. Editor-only tools stay hidden. The list is trimmed if tests show the AI picking the wrong tool.
- **AI editing tests:** three layers. Automated tests with no AI run in every build. Scripted AI runs are used wherever a chat app supports scripting. Otherwise a manual checklist is used, with the server recording outcomes.

### 17. Two devices, one document

When the author's unsaved text meets a change made elsewhere, the two are combined if they are in different paragraphs. Settled on 12 December 2026, after the first phone probe.

- The server compares paragraphs against the version the unsaved text was typed on. If no paragraph was changed by both sides, both sets of changes are saved and the editor says so.
- The author can still keep either side alone.
- If both changed the same paragraph, or the changes touch, nothing is combined or saved. The editor shows both versions and she chooses, as before.
- A paragraph is never mixed: each comes whole from one side.
- Rejected: treating any change elsewhere as a conflict. It is simpler, but shows an alarming screen when the two edits have nothing to do with each other.
- Built in the probe harness, with tests, so the two-device step of probe A8 shows both cases.

### Related choices

- A Claude Desktop bundle for self-hosters comes after the core release.
- The self-host guide documents ngrok and Tailscale Funnel as tested ways to give a home server a public address.

## Probe plan

Probes run alongside step 1a and share one small harness, so most gaps are filled by connecting the same server to each host.

**The harness**

- A small MCP server with sign-in.
- One tool that opens a text editor in the chat.
- One tool that only the editor can call, for saves and refreshes.
- One tool that proposes a change and shows a review card.
- It is deployed at a public HTTPS address the owner controls. A cloud session cannot host it.

The harness is built and is in the [pm-tests repository](https://github.com/DallanQ/pm-tests). Its RUNSHEET.md gives the steps and the evidence to record for each probe. It covers groups A and C and the two measurements. Group B needs the game engine.

**Rules for every probe**

- The question, the pass mark and the consequence of a pass and of a fail are written before the probe runs.
- Results go into one matrix: host (Claude, ChatGPT) by surface (web, desktop, iPhone, Android) by published or unpublished, plus a column for a self-hosted install.
- A gap in any cell goes to the owner for approval under decision 1.

**Order**

1. Group A, which could change the architecture.
2. Group B, which settles playtesting.
3. Group C, which covers self-hosting and tuning.

**What needs the owner**

- Signing in to each host.
- Phone tests, which need a real iPhone and a real Android phone.
- Deploying the harness, from a GitHub repository.

## Probes

Seventeen probes and two measurements cover the open questions. Each row states its pass mark and what the spec says after a pass or a fail.

### Group A: could change the architecture

| Probe | Pass mark | If it passes | If it fails |
| --- | --- | --- | --- |
| A1. Sign-in on both hosts | One sign-in service connects Claude and ChatGPT to the same account, and access can be revoked | Decision 10 stands | Try another service and record any per-host setup |
| A2. Managed sign-in providers for the hosted service | WorkOS AuthKit and Clerk are tested, and at least one completes the connection on both hosts | The owner picks from the shortlist | Test Stytch next. If none passes, the app sits between the provider and the hosts; the owner decides, because that adds login-related code |
| A3. Bundled sign-in server for self-hosting | With Keycloak on a fresh install, a self-hoster creates a username and password and connects both hosts with no manual client setup | It ships in the install package | Document the manual setup, or test another server |
| A4. Embedded editor on web and desktop | The core loop completes on both hosts | Core parity is met | The gap goes to the owner |
| A5. Editor traffic through the host | A save takes about one second, and 30 minutes of refreshes every 3 to 5 seconds cause no prompts or throttling, on both hosts | Decision 5 stands | Switch to direct access and run A6 |
| A6. Direct access, only if A5 fails | Each host lets the embedded editor contact the server and passes it a token the AI cannot see | Direct access is used | The owner chooses between slower refreshes and a per-host path |
| A7. Phone writing on the website | On a real iPhone and Android phone: type a paragraph without losing focus or text, use autocorrect, select and paste, scroll a long chapter, switch apps and return | The release gate is met | Fix before release |
| A8. Draft safety | Text typed with no connection survives an app switch and a discarded tab, then saves or opens the conflict screen | Decision 9 stands | Fix, and test a home-screen install as a more durable store |
| A9. AI on phones | In each host's phone app, a request creates a proposal, it appears on the website, and the review card's buttons and link work | Decision 2 stands | That host uses website review only |
| A10. Hand-off link from website to chat app | One tap opens the chat app with the document identified | An Ask the AI link is added | The link is left out |

A9 starts on ChatGPT by checking whether a plugin added on the web also works in the phone app, which the documentation does not say. If it does not, that cell stays pending until the plugin is published.

For A1 to A3, a candidate sign-in service must offer automatic client registration, which both hosts support.

### Group B: playtesting

| Probe | Pass mark | If it passes | If it fails |
| --- | --- | --- | --- |
| B1. Server lock and leak test | During a run, a player agent's attempts to read the story fail on both clients, and a player token cannot call narrator tools | Decision 4 stands | Fix before any blind run counts |
| B2. Parallel runs | Three concurrent runs on one file version complete on Claude Code and on ChatGPT desktop or Codex, from the fixed launch script | Playtests are supported on both | The gap goes to the owner |
| B3. Codex player without the manuscript connection | A Codex player agent starts with playtest tools and no manuscript connection | ChatGPT gains a second layer of protection | No change, since the lock already covers it |

### Group C: self-hosting and tuning

| Probe | Pass mark | If it passes | If it fails |
| --- | --- | --- | --- |
| C1. Self-hosted server on ChatGPT | A personal account adds its own server, by public address and by OpenAI's tunnel, and the working surfaces are noted | The steps are documented | The gap goes to the owner |
| C2. Tunnels | ngrok and Tailscale Funnel each complete sign-in and the core loop on both hosts | Both recipes are published | Only the working recipe is published |
| C3. Free ngrok tier | The warning page ngrok shows on free addresses does not block host calls | The free tier is documented for trials | The guide says a paid tier is needed |
| C4. Claude Desktop bundle | Claude Desktop shows the embedded editor from a local bundle | The bundle is built after the core release | The bundle is dropped |

Two measurements have no pass mark:

- **Host limits.** Claude documents about 150,000 characters per tool result and 240 seconds per call. ChatGPT's limits are still to measure. Chunked reads are sized to the smaller limit.
- **Exact-text matching on prose.** The share of edits refused on a prose sample with curly quotes and non-breaking spaces, in strict and in tolerant mode, on both hosts. It confirms or reverses decision 11.

## Probe results

Results are added here as each probe runs. The harness is deployed at `https://pm-tests.fly.dev`.

| Probe | Surface | Result | Evidence |
| --- | --- | --- | --- |
| A7. Phone writing | iPhone, Chrome | Pass, 12 December 2026 | Scrolling, typing a paragraph, autocorrect, copy and paste, and switching apps all worked. 16 saves, median 877 ms, slowest 1,034 ms, none failed |
| A7. Phone writing | iPhone, Home Screen (added from Safari) | Pass, 12 December 2026 | The same steps all worked. 11 saves, median 920 ms, slowest 1,192 ms, none failed |
| A7. Phone writing | iPhone, Safari in the browser | Pass, 12 December 2026 | The owner used it at length and reports that it worked well. The recorded session shows 2 saves, none failed |
| A7. Phone writing | Android, Chrome | Planned for 13 December 2026 |  |

Two notes on the timings:

- The server record visible in the results shows a save handled in about 1 ms, so nearly all of each save's time is the connection. These runs were on in-flight Wi-Fi, so the times overstate what a home connection will give. The owner decided not to repeat the test for timing alone; the harness records times on every later use.
- One refresh in Chrome took 7.7 seconds and did not fail. The others were close to the median of about 0.9 seconds.

## Documentation checks

Vendor documentation settles the points below. Two questions it does not answer are tested by probes A6 and A9. Everything here was checked on 12 December 2026.

**Pages read directly**

- [OpenAI subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents): a custom agent keeps its parent's connections and permissions. It can switch off whole categories such as apps and plugins.
- [OpenAI plugin UI guide](https://developers.openai.com/plugins/build/chatgpt-ui), first four-fifths of the page: the UI runs in a frame over the MCP Apps bridge, can call tools itself, and has inline, carousel, fullscreen and picture-in-picture modes. Its per-instance state is not durable.

**From search extracts, to confirm when the probes run**

- [ChatGPT developer mode](https://developers.openai.com/api/docs/guides/developer-mode) and [custom MCP servers](https://developers.openai.com/api/docs/guides/custom-mcp-server): a custom server is added on the web. Sign-in supports preset credentials and two automatic registration methods. A tunnel option sits beside the server address.
- [OpenAI plugin UI changelog](https://developers.openai.com/plugins/changelog): the standard visibility key marks tools as editor-only, hidden data in a tool result reaches the UI, and users choose when plugins ask permission.
- [Claude custom connectors](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) and [connector basics](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities): every plan can add one, Free is limited to one, setup on phones is in beta, and Claude connects from Anthropic's cloud, so the server needs a public address.
- [Claude interactive connectors](https://support.claude.com/en/articles/13454812-use-interactive-connectors-in-claude): embedded UI is available on iPhone and Android. The side panel is on web and desktop only.
- [Claude display modes](https://claude.com/docs/connectors/building/mcp-apps/display-modes.md): inline and fullscreen, with the side panel reported as fullscreen.
- [Claude Code subagents](https://code.claude.com/docs/en/sub-agents): each agent can have its own tool list and connections. Agents shipped in a plugin ignore the connections setting.
- [Claude directory](https://claude.com/docs/directory/publish) and [review criteria](https://claude.com/docs/connectors/building/review-criteria): anyone on a paid plan can submit, and read and write tools must be separate.
- [MCP bundles](https://claude.com/docs/connectors/building/mcpb): a local server installed in Claude Desktop only.
- [ngrok free plan](https://ngrok.com/docs/pricing-limits/free-plan-limits): one fixed address, 20,000 requests a month, and a warning page for browser visitors.
- [Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel): a stable public HTTPS address, with bandwidth limits that cannot be changed.
- [Cursor agent overview](https://cursor.com/docs/agent/overview): the source for the review patterns borrowed in decision 7.

**Single forum reports, unverified**

- [Fullscreen plugin UI ignoring taps on small-screen Safari](https://community.openai.com/t/safari-mobile-full-screen-issue/1420803).
- [Personal ChatGPT accounts missing the option to add a server](https://community.openai.com/t/create-mcp-app-missing-from-plugins-menu-on-personal-chatgpt-accounts/1401436).

**Closed by reading, each from a page read directly**

- **Client registration.** Both hosts accept the same three methods for a server added by address: a client metadata document, automatic registration, or a client ID the user enters. A sign-in service that offers automatic registration therefore works on both with no manual setup. For Claude it must also support S256 PKCE, publish discovery metadata, answer within 10 seconds and accept Claude's fixed callback address. Sources: [Claude authentication](https://claude.com/docs/connectors/building/authentication.md), [ChatGPT custom MCP servers](https://developers.openai.com/api/docs/guides/custom-mcp-server).
- **Payments.** A ChatGPT plugin may not sell digital goods or subscriptions, show plans, promote upgrades or link to a checkout. It may let users sign in to an existing paid account and may link to an informational page about plans. A feature may not be worse in ChatGPT than on the developer's own site. Claude's directory policy does not mention subscriptions; it bans advertising and mainly promotional software. Neither addresses donations. Both require a privacy policy and a support contact. Sources: [OpenAI plugin guidelines](https://developers.openai.com/plugins/plugin-guidelines.md), [Anthropic Software Directory Policy](https://support.claude.com/en/articles/13145358-anthropic-software-directory-policy).
- **ChatGPT's tunnel.** A small client program on the self-hoster's machine makes outbound connections to OpenAI and relays requests to a private server, so ChatGPT needs no public address. It requires an OpenAI Platform organization and an API key, sign-in still applies, and it cannot back a public listing. Stated limits are 600 requests a minute, 10 MiB per message and 120 seconds per request. It does nothing for Claude, which still needs a public address. Source: [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels).
- **iPhone storage.** Safari deletes a site's local storage after seven days of browser use without a visit to that site. A site added to the home screen is exempt and keeps its data separately from Safari. Storage inside an embedded frame is temporary. The website should therefore invite iPhone users to add it to the home screen, and the embedded editor cannot rely on local storage. Source: [WebKit tracking prevention](https://webkit.org/tracking-prevention/).
- **Claude's limits.** About 150,000 characters per tool result and 240 seconds per tool call on claude.ai and desktop, and 25,000 tokens per result by default in Claude Code. Source: [Build an MCP server for Claude](https://claude.com/docs/connectors/building).
- **ChatGPT listing requirements.** A test account that works without two-step verification, five positive and three negative test cases, a video walkthrough, links for privacy policy, terms, support and website, identity verification, and a domain-verification file on the server. Source: [Submit plugins](https://developers.openai.com/plugins/deploy/submission).

**Not settled by documentation**

- **Hidden data for the embedded editor.** The MCP Apps standard provides for it, but neither host's documentation confirms it on the standard route, and [forum reports from spring 2026](https://community.openai.com/t/mcp-apps-in-chatgpt-are-fundamentally-broken-2-critical-bugs/1377697) describe ChatGPT dropping it. It matters only if probe A5 fails, and probe A6 tests it.
- **ChatGPT phone testing before listing.** The documentation says a custom server is added on the web. It does not say whether the resulting plugin then works in the phone app. Probe A9 checks this first.

## Spec changes for revision 3

The decisions change fourteen sections of the implementation plan. Decision numbers are in brackets.

| Section | Change |
| --- | --- |
| 1. Product goals | Name Claude and ChatGPT as the two required hosts, with AI chat on the author's existing plan for either. Add the seven principles. |
| 2. Architecture decisions | Add rows for the portable core and independent self-hosting. Remove direct edits from the patch row \[3\]. State that editor traffic goes through the host \[5\]. |
| 4. Phase 0 | Replace the spike table with the probe tables and the host-by-surface matrix. Drop the direct-edit spike \[3\]. Replace the single mobile gate with the phone rules \[2\]. |
| 5. Product experience | Phones use the website as the editor and a review card in the chat. No embedded editor on phones \[2\]. Add the folded profile header and folder-based profile for new files \[6\]. |
| 6. Data model | Add a plan and usage measures to accounts \[8\]. Add the playtest lock \[4\]. Replace buffer recovery with local draft safety \[9\]. Remove comment threads from the first release and keep the AI's stated reason on each change set \[7\]. |
| 7. AI editing | Delete authorized direct-edit mode \[3\]. Acceptance is the only way a change applies. Add undo everything from one request, and the plan-before-large-changes behaviour \[7\]. Remove the comment tools. Replace strict-only matching with tolerant find, exact apply \[11\]. |
| 9. Profiles | One file is one game, as a Playable Mysteries rule. The core permits related-file context. Version upgrades run per folder \[6\]. |
| 10. Playtests | The compile unit is one file version \[6\]. Add the server lock, role-bound run tokens and the fixed launch script \[4\]. |
| 12. Security and operations | Describe the staged opening, the named operator and per-plan limits \[8\]. Describe login as any standard sign-in service, with a bundled server for self-hosting \[10\]. Add the two tunnel recipes and OpenAI's tunnel. State the hosts' commerce rules: no upgrade prompts or checkout links inside the chat apps. |
| 14. Phased delivery | Split Phase 1 into steps 1a and 1b \[7\]. Split HOST-01 into one requirement per host \[1\]. Rewrite EDIT-06 as proposals only \[3\]. Add requirements for draft safety, independent self-hosting and per-plan limits. |
| 15. Acceptance criteria | Criteria 2 and 5 name both hosts \[1\]. Criterion 1 states the phone rules \[2\]. Criterion 2 drops direct edits \[3\]. |
| 15. Deferred list | Add the embedded editor on phones, comment threads, the auto-apply switch, the Claude Desktop bundle, multi-file games and sharing. |

Decisions 12 to 16 add further changes:

- **Section 6.** Replace the snapshot and retention text with the history model \[13\]. Add the switch that pauses new sign-ups \[14\].
- **Section 7.** State the rule for accepting after the author has typed \[12\], server-derived request keys and the ceiling on visible tools \[16\].
- **Section 11.** Describe the three layers of AI editing tests \[16\], and add test cases for tolerant matching \[11\].
- **Section 12.** Replace staged opening with open sign-up, the operator page, the sign-up pause switch and the $400 monthly alert \[14\]. Reword the storage limit so it counts current files and images only \[13\].
- **Section 13.** Replace Pandoc with the Word converter and WeasyPrint, and define the supported Markdown subset \[15\].
- **Section 16.** Remove the Pandoc reference. Add markdown-it-py, python-docx and WeasyPrint.

Sections 3 and 8 need only wording changes to match.

## Carried forward

Every point from the review of revision 2 is now decided. Two checks carry into later phases.

- [ ] **Scripted AI tests.** Which supported route each chat app offers for running the editing tests automatically.
- [ ] **Starting values.** The save and checkpoint counts in decision 13, reviewed against pilot data.
