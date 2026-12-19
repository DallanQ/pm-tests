// The editor as it appears inside a chat app. Everything it needs from the
// server travels as tool calls relayed by the host (decision 5). It also records
// what it can observe about the host, for the probe results.

import { App, applyDocumentTheme, applyHostFonts, applyHostStyleVariables } from "@modelcontextprotocol/ext-apps";
import { TransportError, createStudio } from "./core.js";
import { el } from "./diff.js";

const root = document.getElementById("app");
const app = new App(
  { name: "Author Studio probe editor", version: "0.1.0" },
  { availableDisplayModes: ["inline", "fullscreen"] },
);

const observed = {
  view: "editor",
  host: null,
  platform: null,
  display_mode: null,
  available_display_modes: null,
  container: null,
  host_capabilities: null,
  got_tool_input: false,
  got_tool_result: false,
  got_structured_content: false,
  got_hidden_meta: false,
  local_storage: null,
  direct_fetch: "not tried",
  update_model_context: "not tried",
  send_message: "not tried",
  open_link: "not tried",
  fullscreen_request: "not tried",
  user_agent: navigator.userAgent,
};
let studio = null;
let config = { site_url: "", poll_seconds: 4 };
let hidden = null;
let started = false;
let detailsBox = null;
let studioRoot = null;
let fullRate = false;

function parseResult(result) {
  let data = result && result.structuredContent;
  if (data === undefined || data === null) {
    const first = result && result.content && result.content.find((c) => c.type === "text");
    try {
      data = first ? JSON.parse(first.text) : null;
    } catch {
      data = null;
    }
  }
  return data;
}

async function call(name, args) {
  const result = await app.callServerTool({ name, arguments: args });
  const data = parseResult(result);
  if (result.isError) {
    const code = data && data.error ? data.error : "tool_error";
    throw new TransportError(code, (data && data.message) || `The ${name} call failed.`, data || {});
  }
  if (data === null) throw new TransportError("empty_result", `The ${name} call returned nothing readable.`);
  return data;
}

const transport = {
  load: (id) => call("editor_load", { document_id: id }),
  save: (id, baseRevision, content) => call("editor_save", { document_id: id, base_revision: baseRevision, content }),
  poll: (id, knownRevision) => call("editor_poll", { document_id: id, known_revision: knownRevision }),
  decide: (proposalId, decision) => call("decide_proposal", { proposal_id: proposalId, decision }),
};

function testLocalStorage() {
  try {
    localStorage.setItem("probe", "1");
    const ok = localStorage.getItem("probe") === "1";
    localStorage.removeItem("probe");
    return ok ? "works" : "silently fails";
  } catch (err) {
    return `blocked (${err.name})`;
  }
}

async function testDirectFetch() {
  const url = (hidden && hidden.direct_url) || (config.site_url ? `${config.site_url}/api/probe/direct` : "");
  if (!url || !/^https?:/.test(url)) {
    observed.direct_fetch = "no server address known";
    return;
  }
  try {
    const response = await fetch(url, { headers: hidden ? { "X-Probe-Token": hidden.hidden_token } : {} });
    const body = await response.json();
    observed.direct_fetch = body.token_valid ? "reached, hidden token accepted" : "reached, no valid hidden token";
  } catch (err) {
    observed.direct_fetch = `blocked (${err.message || err.name})`;
  }
}

function readHost() {
  const ctx = app.getHostContext() || {};
  const version = app.getHostVersion() || {};
  observed.host = [version.name, version.version].filter(Boolean).join(" ") || null;
  observed.platform = ctx.platform || null;
  observed.display_mode = ctx.displayMode || null;
  observed.available_display_modes = ctx.availableDisplayModes || null;
  observed.container = ctx.containerDimensions || null;
  observed.host_capabilities = Object.keys(app.getHostCapabilities() || {});
  if (ctx.theme) applyDocumentTheme(ctx.theme);
  if (ctx.styles && ctx.styles.variables) applyHostStyleVariables(ctx.styles.variables);
  if (ctx.styles && ctx.styles.css && ctx.styles.css.fonts) applyHostFonts(ctx.styles.css.fonts);
  const insets = ctx.safeAreaInsets;
  if (insets) document.body.style.padding = `${insets.top}px ${insets.right}px ${insets.bottom}px ${insets.left}px`;
  const full = ctx.displayMode === "fullscreen";
  if (studioRoot) {
    studioRoot.classList.toggle("fill", full);
    studioRoot.classList.toggle("inline", !full);
  }
  renderDetails();
}

function report(extra = {}) {
  const payload = { ...observed, stats: studio ? studio.stats() : null, ...extra };
  app.callServerTool({ name: "report_probe", arguments: { report: payload } }).catch(() => {});
}

function renderDetails() {
  if (!detailsBox || detailsBox.hidden) return;
  const mark = (value) => el("span", { class: value ? "yes" : "no", text: value ? "yes" : "no" });
  const rows = [
    ["Host", observed.host || "not reported"],
    ["Platform", observed.platform || "not reported"],
    ["Display mode", `${observed.display_mode || "?"} (offers ${(observed.available_display_modes || []).join(", ") || "?"})`],
    ["Container", JSON.stringify(observed.container)],
    ["Host capabilities", (observed.host_capabilities || []).join(", ")],
    ["Received tool input", mark(observed.got_tool_input)],
    ["Received tool result", mark(observed.got_tool_result)],
    ["Structured content", mark(observed.got_structured_content)],
    ["Hidden data (_meta)", mark(observed.got_hidden_meta)],
    ["Local storage", observed.local_storage],
    ["Direct server access", observed.direct_fetch],
    ["Full-screen request", observed.fullscreen_request],
    ["Share selection", observed.update_model_context],
    ["Send message", observed.send_message],
    ["Open link", observed.open_link],
  ];
  detailsBox.replaceChildren(
    el(
      "div",
      { class: "row" },
      el("button", { type: "button", text: "Close", onclick: () => { detailsBox.hidden = true; } }),
      el("button", { type: "button", text: "Send report to the server", onclick: () => { report({ manual: true }); } }),
      el(
        "label",
        {},
        el("input", {
          type: "checkbox",
          checked: fullRate,
          onchange: (event) => {
            fullRate = event.target.checked;
            if (studio) studio.keepFullRate(fullRate);
            observed.full_rate_refresh = fullRate;
          },
        }),
        " Keep refreshing at the full rate (for the 30-minute test)",
      ),
    ),
    el("table", {}, ...rows.map(([k, v]) => el("tr", {}, el("td", { text: k }), el("td", {}, v)))),
  );
}

async function goFullscreen() {
  try {
    const result = await app.requestDisplayMode({ mode: "fullscreen" });
    observed.fullscreen_request = `host answered ${result.mode}`;
  } catch (err) {
    observed.fullscreen_request = `refused (${err.message || err})`;
  }
  readHost();
}

async function shareSelection() {
  const selection = studio ? studio.selection() : "";
  if (!selection.trim()) return;
  const textBlock = `The author has selected this passage in "${studio.name}" (document ${currentId}, revision ${studio.revision}) and may ask about it next:\n\n${selection}`;
  try {
    await app.updateModelContext({ content: [{ type: "text", text: textBlock }] });
    observed.update_model_context = "accepted";
    note("Selection shared. Type your question in the chat.");
  } catch (err) {
    observed.update_model_context = `refused (${err.message || err})`;
    note("This chat app did not accept the selection.");
  }
  renderDetails();
}

async function askForSuggestion() {
  const selection = studio ? studio.selection() : "";
  if (!selection.trim()) return;
  const textBlock = `In "${studio.name}" (document ${currentId}), please propose an improvement to this passage, as a proposal I can accept or reject:\n\n${selection}`;
  try {
    const result = await app.sendMessage({ role: "user", content: [{ type: "text", text: textBlock }] });
    observed.send_message = result && result.isError ? "rejected" : "accepted";
  } catch (err) {
    observed.send_message = `refused (${err.message || err})`;
  }
  renderDetails();
}

async function openWebsite() {
  if (!config.site_url) return note("The server has no public address configured.");
  try {
    const result = await app.openLink({ url: `${config.site_url}/doc/${encodeURIComponent(currentId)}` });
    observed.open_link = result && result.isError ? "rejected" : "accepted";
  } catch (err) {
    observed.open_link = `refused (${err.message || err})`;
  }
  renderDetails();
}

let noteTimer = null;
let noteBox = null;
function note(message) {
  if (!noteBox) return;
  noteBox.textContent = message;
  noteBox.hidden = false;
  clearTimeout(noteTimer);
  noteTimer = setTimeout(() => (noteBox.hidden = true), 5000);
}

let currentId = "";

function start(documentId) {
  if (started || !documentId) return;
  started = true;
  currentId = documentId;
  observed.local_storage = testLocalStorage();

  const shareButton = el("button", { type: "button", text: "Share selection", disabled: true, onclick: shareSelection });
  const askButton = el("button", { type: "button", text: "Ask for a suggestion", disabled: true, onclick: askForSuggestion });
  const fullButton = el("button", { type: "button", text: "Full screen", onclick: goFullscreen });
  const siteButton = el("button", { type: "button", class: "quiet", text: "Open on website", onclick: openWebsite });
  const detailsButton = el("button", {
    type: "button", class: "quiet", text: "Probe details",
    onclick: () => { detailsBox.hidden = !detailsBox.hidden; renderDetails(); },
  });

  studioRoot = el("div", {});
  noteBox = el("div", { class: "banner", hidden: true });
  detailsBox = el("div", { class: "details", hidden: true });
  root.replaceChildren(studioRoot, noteBox, detailsBox);

  studio = createStudio({
    root: studioRoot,
    transport,
    documentId,
    options: {
      saveDelayMs: 800, // no local draft store in a sandbox, so save sooner
      pollSeconds: config.poll_seconds || 4,
      inline: (app.getHostContext() || {}).displayMode !== "fullscreen",
      extraButtons: [shareButton, askButton, fullButton, siteButton, detailsButton],
      onSelection: (selection) => {
        const has = Boolean(selection.trim());
        shareButton.disabled = !has;
        askButton.disabled = !has;
      },
    },
  });
  readHost();

  testDirectFetch().then(() => { renderDetails(); report({ stage: "start" }); });
  setInterval(() => report({ stage: "periodic" }), 5 * 60 * 1000);
}

app.ontoolinput = (params) => {
  observed.got_tool_input = true;
  const args = (params && params.arguments) || {};
  if (args.document_id) start(args.document_id);
};

app.ontoolresult = (result) => {
  observed.got_tool_result = true;
  const data = result && result.structuredContent;
  if (data) {
    observed.got_structured_content = true;
    config = { ...config, ...data };
  }
  const meta = result && result._meta && result._meta.probe;
  if (meta && meta.hidden_token) {
    observed.got_hidden_meta = true;
    hidden = meta;
  }
  const parsed = parseResult(result) || {};
  if (result && result.isError) {
    root.replaceChildren(el("div", { class: "card" }, el("p", { text: parsed.message || "The document could not be opened." })));
    return;
  }
  if (parsed.document_id) start(parsed.document_id);
  if (started) testDirectFetch().then(() => { renderDetails(); report({ stage: "tool-result" }); });
};

app.onhostcontextchanged = () => readHost();
app.onteardown = async () => {
  if (studio) studio.flush();
  return {};
};
app.onerror = (err) => console.error(err);

root.replaceChildren(el("div", { class: "card" }, el("p", { text: "Waiting for the chat app to say which document to open…" })));
app.connect().then(readHost);
