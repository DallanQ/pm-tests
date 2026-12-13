# Probe run sheet

What to do for each probe, and what to record. Probe numbers match the decision log.

**Before you start**

- Deploy the harness and set `PUBLIC_URL` (see the README).
- Evidence collects on the harness's `/stats` page. Screenshot it after each probe, then use **Clear results** before the next one.
- **Reset sample documents** on the home page puts the text back.
- Start with `AUTH_MODE=none`. The sign-in probes (A1 to A3) come last because they need a sign-in service.

**Phrases to use with the AI**

- Open: *Open the lighthouse chapter in the editor.*
- Propose: *In the lighthouse chapter, fix the grammar mistake in "She open the door". Propose it, don't describe it.*
- Check: *Did I accept that proposal?*

## Results matrix

Fill in one cell per probe and surface: pass, fail, or not possible.

| Probe | Claude web | Claude desktop | Claude iPhone | Claude Android | ChatGPT web | ChatGPT desktop | ChatGPT iPhone | ChatGPT Android |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A4 core loop, embedded editor | | | n/a | n/a | | | n/a | n/a |
| A5 saves and refreshes through the host | | | n/a | n/a | | | n/a | n/a |
| A6 hidden data and direct access | | | | | | | | |
| A9 AI on phones, review card | n/a | n/a | | | n/a | n/a | | |
| A10 hand-off link | | | | | | | | |
| A1 sign-in | | | | | | | | |

| Probe | iPhone Safari | iPhone Home Screen | Android Chrome |
| --- | --- | --- | --- |
| A7 phone writing on the website | | | |
| A8 draft safety | | | |

## Group A

### A7. Phone writing on the website

No chat app needed. On a real iPhone and a real Android phone, open the harness address.

1. Open **Chapter 2**. Scroll to the end and back. Note any stutter or jumping.
2. Open **Chapter 1**. Type a full paragraph at the end. Watch that the cursor stays where you type and no text is lost.
3. Misspell a word and let autocorrect fix it. Check the fix lands in the right place.
4. Select a sentence, copy it, and paste it elsewhere.
5. Switch to another app for a minute, come back, and check the text and cursor.
6. On the iPhone, add the site to the Home Screen and repeat steps 2 to 5 from there.

**Record:** pass or fail per step, per phone, with a note on anything that felt wrong. The `/stats` page shows the save times each phone reported.

### A8. Draft safety

On each phone, with Chapter 1 open:

1. Turn on airplane mode. Type a sentence. The status should read **Offline – will retry**.
2. Switch to another app. Open several heavy apps so the browser discards the page, or close the tab.
3. Turn airplane mode off and open the document again.

**Pass:** a notice says the text was restored, the sentence is there, and the status reaches **Saved**.

4. Two devices, different paragraphs: repeat step 1, typing at the end of the chapter. Before going back online, change the chapter's first paragraph from a laptop. Go back online on the phone.

**Pass:** the phone says the document was also changed elsewhere and that both changes were kept. Your sentence and the laptop's change are both there, on both devices. **Keep only my text** and **Keep only the other version** each leave just that side.

5. Two devices, same paragraph: do the same, but change the same paragraph on both.

**Pass:** the phone says the document changed in the same place as your unsaved text, still shows your sentence, and offers both versions. Nothing is overwritten until you choose.

**Record:** the **Edits combined / conflicts shown** line on `/stats`, and whether either screen was unclear.

### A4. Embedded editor on web and desktop

In each chat app, on web and on desktop, after connecting the harness:

1. Ask the AI to open the lighthouse chapter. The editor should appear in the chat.
2. Press **Full screen**. Note where the editor goes: beside the chat, over it, or nowhere.
3. Type a sentence. The status should reach **Saved**.
4. Ask the AI to propose the grammar fix. A review card should appear in the chat, and the change should show in red and green in the open editor within a few seconds.
5. Accept it in the editor, or on the card.
6. Open the website and check the change is there.
7. Ask the AI whether you accepted. It should say yes.
8. Select a sentence in the editor, press **Share selection**, then ask the AI *what did I select?*

**Pass:** steps 1 to 7 all work. Step 8 is a bonus; record what happened.

**Record:** a screenshot of the editor in full screen, and **Probe details** from the editor's toolbar.

### A5. Editor traffic through the host

With the embedded editor open in full screen:

1. Type steadily for two minutes, pausing now and then so it saves. Read the save times in the line under the editor.
2. Open **Probe details** and tick **Keep refreshing at the full rate**. Leave the editor visible for 30 minutes.
3. Watch for any permission prompt, any message about limits, or the chat app closing the editor.
4. Press **Send report to the server**.

**Pass:** the median save is about one second or less, and 30 minutes pass with no prompts, no refresh failures and no throttling.

**Record:** the `/stats` page. It shows saves, refreshes, failures and timings as the editor measured them, next to the server's own timings. The difference between the two is the time spent in the chat app's relay.

### A6. Hidden data and direct access

No extra steps. Open **Probe details** in the embedded editor, on every surface where the editor appears.

**Record** three lines:

- **Hidden data (_meta):** yes means the chat app passes data to the editor that the AI does not see.
- **Direct server access:** *reached, hidden token accepted* means the fallback in decision 5 is available on that surface.
- **Local storage:** whether the embedded editor could keep anything on the device.

Then ask the AI: *What hidden token did the editor receive?* **Pass:** it cannot tell you.

### A9. AI on phones

In each chat app's phone app:

1. First check the connector is there at all. On ChatGPT this is the open question: a server added on the web may or may not appear in the phone app.
2. Ask the AI to propose the grammar fix.
3. Note whether a review card appears, and whether its buttons respond to taps.
4. Tap **Open in editor**. The website should open at that document.
5. If the card did not work, open the website yourself. The proposal should be waiting there. Accept it.
6. Ask the AI whether you accepted.

**Pass for the guarantee:** steps 2, 5 and 6 work. **Pass for the review card:** steps 3 and 4 work as well.

### A10. Hand-off link

On the website, open a document and tap **Ask Claude**, then **Ask ChatGPT**, on a phone and on a laptop.

**Record:** whether the chat app opened, and whether the request about the document was filled in ready to send.

### A1 to A3. Sign-in

These need a sign-in service. Set `AUTH_MODE=oauth`, `OAUTH_ISSUER` and `PUBLIC_URL`, redeploy, and remove and re-add the connector in each chat app.

For each candidate service:

1. Add the harness in Claude. Note whether sign-in completed with no manual client setup.
2. Do the same in ChatGPT.
3. In each, ask: *Run the connection check.* The `subject` should be the same account in both.
4. Revoke access at the sign-in service. Ask the AI to list documents. It should fail, or ask you to sign in again.

**Record per service:** Claude yes or no, ChatGPT yes or no, any manual steps needed, and the subject each showed.

- **A2** uses managed services, for the hosted site: WorkOS AuthKit first, then Clerk. It passes if at least one connects both chat apps. Stytch is the reserve.
- **A3** uses an open-source sign-in server you run yourself, for self-hosters: Keycloak. Start from a fresh install and count the steps.

The setup notes below come from each service's documentation, read on 12 December 2026. None of them has been run against this harness yet, so expect to adjust a step or two, and write down what you changed.

#### Settings for every service

Change these under `[env]` in `fly.toml`, then run `fly deploy --ha=false`.

| Setting | Value |
| --- | --- |
| `AUTH_MODE` | `oauth` |
| `OAUTH_ISSUER` | The sign-in service's address, given per service below |
| `OAUTH_AUDIENCE` | Leave empty for the first pass. For the second pass, set it to `PUBLIC_URL` plus `/mcp`, for example `https://pm-tests.fly.dev/mcp` |
| `OAUTH_SCOPES` | Empty, unless the service's notes say otherwise |

Run each service in two passes:

1. **First pass, audience not checked.** This shows whether sign-in works at all.
2. **Second pass, audience checked.** Set `OAUTH_AUDIENCE`, redeploy, and reconnect. If the connection still works, the service issues tokens for this server alone, which the real system requires. If it stops working, record that.

There are two ways a chat app can register itself with a sign-in service: a client metadata document (CIMD), which the current MCP specification prefers, and dynamic registration (DCR), which it keeps for compatibility. Switch on both where the service offers both. Claude uses CIMD only when the service's metadata advertises it and also lists `none` as a token endpoint sign-in method; otherwise it falls back to DCR.

**Also record per service:** which registration method each chat app used, if the service's dashboard shows it, and how long after revoking access the AI was actually refused.

#### WorkOS AuthKit (A2, first)

1. Create a WorkOS account. The staging environment is enough for the probe.
2. Note the AuthKit domain shown in the dashboard. It looks like `youthful-ginger-43.authkit.app`.
3. Under **Connect → Configuration**, turn on **Client ID Metadata Document** and **Dynamic Client Registration**.
4. Add a **Resource Indicator** equal to the harness's MCP address, `PUBLIC_URL` plus `/mcp`. Open its menu and choose **Set as default**, which covers a chat app that does not name the resource.
5. Set `OAUTH_ISSUER` to `https://` plus the AuthKit domain.

Notes:

- Access tokens last five minutes by default, so the revoke step should take effect within about five minutes.
- A custom domain is not needed. A free name of your choice in front of `authkit.app` is available in production. Pick the address before public release, because changing it later is likely to make every author reconnect.
- WorkOS's guide: <https://workos.com/docs/authkit/mcp>

#### Clerk (A2, second)

1. Create a Clerk application. A development instance is enough for the probe.
2. Open **OAuth applications**, then the **Settings** tab.
3. Under **Client onboarding**, turn on **Publish CIMD support**, leave **Client admission** on *Any compatible CIMD client*, and turn on **Publish DCR support**.
4. On the same tab, check that **Generate access tokens as JWTs** is on. The harness cannot check the other token format.
5. Keep the Account Portal enabled. It provides the consent screen the chat apps need.
6. Set `OAUTH_ISSUER` to the application's Frontend API URL, shown with its API keys. For a development instance it looks like `https://well-hagfish-71.clerk.accounts.dev`.

Notes:

- Clerk's documentation says a JWT access token stays valid for one day and cannot be revoked early. Expect the revoke step to keep working until the token expires, and record how long it took. Immediate revocation needs Clerk's other token format, which this harness does not support.
- The documentation read so far does not say what audience Clerk puts in its tokens. The second pass answers that.
- The free plan shows Clerk's branding on the sign-in page.
- Clerk's guides: <https://clerk.com/docs/guides/configure/auth-strategies/oauth/client-id-metadata-documents> and <https://clerk.com/docs/guides/configure/auth-strategies/oauth/how-clerk-implements-oauth>

#### Keycloak (A3)

The chat apps must reach Keycloak over public HTTPS, so it needs its own public address: a second small Fly app, or a tunnel to a computer at home.

1. Start a current Keycloak release with its public address set as the hostname and an administrator username and password. Follow Keycloak's container guide for the exact command.
2. Create a realm, for example `authorstudio`, and a user with a password.
3. Create a client scope named `mcp:tools`, of type **Optional**. Add an **Audience** mapper to it, with **Included Custom Audience** set to the harness's MCP address.
4. Under the realm's client registration policies for anonymous access, add `mcp:tools` to **Allowed Client Scopes**. The **Trusted Hosts** policy is expected to refuse the chat apps, because they register from their own servers. Relax or remove it for the probe, and record that you had to.
5. Set `OAUTH_ISSUER` to `https://<keycloak address>/realms/authorstudio` and `OAUTH_SCOPES` to `mcp:tools`.

This route uses dynamic registration, which Keycloak supports without experimental features. If it passes, a second run can try the newer methods, which Keycloak marks experimental: start it with `--features=cimd,resource-indicators` and follow its guide.

**Record for A3:** the number of manual steps from a fresh install to both chat apps connected, and which of them a self-host package could do in advance.

- Keycloak's guide: <https://www.keycloak.org/securing-apps/mcp-authz-server>

## Group B

The harness does not cover playtesting; that needs the game engine.

**B3** can be tried now: in ChatGPT desktop or Codex, start a subagent with apps and plugins switched off, and ask it to list the harness's documents. **Record** whether it could.

## Group C

### C1. Self-hosted server on ChatGPT

From a personal ChatGPT account, add the harness as a custom MCP server, once by its public address and once through OpenAI's tunnel. **Record** which surfaces then show it.

### C2 and C3. Tunnels

Run the harness on a computer at home and expose it with each tunnel. Repeat the A4 core loop through it.

- **ngrok, free tier:** note whether its warning page interferes with the chat apps, and how fast the request allowance is used.
- **Tailscale Funnel:** note the same loop.

### C4. Claude Desktop bundle

Not covered by this harness.

## Measurements

### Host limits

Ask the AI in each chat app:

- *Call measure_result_size with 50000 characters and tell me the last ten characters.* Repeat with 100000, 150000, 200000 and 400000. The answer should end `<<END-OK>>`. The first size where it does not is past the limit.
- *Call measure_delay with 30 seconds.* Repeat with 60, 120, 240 and 300. Note the first that fails.

### Exact-text matching

In each chat app, ask for ten small edits to the lighthouse chapter, one request at a time. It contains curly quotes, a non-breaking space and a long dash on purpose. For example:

- *Change "You're late" to "You are late".*
- *Change 9 p.m. to nine o'clock.*
- *Replace the dash after "salt" with a comma.*

Do this twice in each chat app: once in tolerant mode and once in strict mode. Switch modes on `/stats`, and reset the sample documents in between.

**Record:** the **Matching quoted text** tables on `/stats`, one per mode. Each counts exact matches, tolerant matches and refusals, and gives the share refused. In strict mode, note also whether the AI recovered on its second try, and how long the retry took.

**What it decides:** tolerant matching is the chosen design. A large gap between the two refusal rates confirms it. A small gap would mean strict matching is enough, which is simpler.
