// The review card: one proposed change, shown in the chat, with Accept and Reject.
// Buttons only, no typing, so it should work in a chat app on a phone.

import { App, applyDocumentTheme, applyHostFonts, applyHostStyleVariables } from "@modelcontextprotocol/ext-apps";
import { el, renderEdit } from "./diff.js";

const root = document.getElementById("app");
const app = new App({ name: "Author Studio probe review card", version: "0.1.0" }, { availableDisplayModes: ["inline"] });

let proposal = null;
let siteUrl = "";
let message = "";
let busy = false;
let timer = null;
const observed = { view: "review", host: null, platform: null, open_link: "not tried", decided_here: null, user_agent: navigator.userAgent };

function parse(result) {
  let data = result && result.structuredContent;
  if (data === undefined || data === null) {
    const first = result && result.content && result.content.find((c) => c.type === "text");
    try {
      data = first ? JSON.parse(first.text) : null;
    } catch {
      data = null;
    }
  }
  return data || {};
}

function applyHost() {
  const ctx = app.getHostContext() || {};
  const version = app.getHostVersion() || {};
  observed.host = [version.name, version.version].filter(Boolean).join(" ") || null;
  observed.platform = ctx.platform || null;
  if (ctx.theme) applyDocumentTheme(ctx.theme);
  if (ctx.styles && ctx.styles.variables) applyHostStyleVariables(ctx.styles.variables);
  if (ctx.styles && ctx.styles.css && ctx.styles.css.fonts) applyHostFonts(ctx.styles.css.fonts);
}

function report(extra) {
  app.callServerTool({ name: "report_probe", arguments: { report: { ...observed, proposal_id: proposal && proposal.id, ...extra } } }).catch(() => {});
}

async function decide(decision) {
  if (busy || !proposal) return;
  busy = true;
  message = decision === "accept" ? "Applying…" : "Rejecting…";
  render();
  try {
    const result = await app.callServerTool({ name: "decide_proposal", arguments: { proposal_id: proposal.id, decision } });
    const data = parse(result);
    if (data.proposal) proposal = data.proposal;
    message = result.isError ? data.message || "That did not work." : "";
    observed.decided_here = result.isError ? `error: ${data.error || "unknown"}` : decision;
    report({ stage: "decided" });
  } catch (err) {
    message = `The chat app did not pass the request on: ${err.message || err}`;
    observed.decided_here = `blocked: ${err.message || err}`;
  }
  busy = false;
  render();
}

async function refresh() {
  if (!proposal || proposal.status !== "pending" || busy || document.visibilityState === "hidden") return;
  try {
    const data = parse(await app.callServerTool({ name: "get_proposal", arguments: { proposal_id: proposal.id } }));
    if (data.proposal && data.proposal.status !== proposal.status) {
      proposal = data.proposal;
      render();
    }
  } catch {
    /* try again next time */
  }
}

async function openEditor() {
  try {
    const result = await app.openLink({ url: `${siteUrl}/doc/${encodeURIComponent(proposal.document_id)}` });
    observed.open_link = result && result.isError ? "rejected" : "accepted";
  } catch (err) {
    observed.open_link = `refused (${err.message || err})`;
  }
  report({ stage: "open-link" });
}

function render() {
  if (!proposal) {
    root.replaceChildren(el("div", { class: "card" }, el("p", { text: message || "Waiting for the proposal…" })));
    return;
  }
  const states = {
    accepted: "Accepted. The change is in the document.",
    rejected: "Rejected. The document is unchanged.",
    stale: "Not applied: the text it quotes has since changed.",
  };
  const pending = proposal.status === "pending";
  root.replaceChildren(
    el(
      "div",
      { class: "card" },
      el("h2", { text: `Proposed change to ${proposal.document_name}` }),
      proposal.rationale ? el("p", { class: "rationale", text: proposal.rationale }) : null,
      ...proposal.edits.map(renderEdit),
      pending
        ? el(
            "div",
            { class: "row" },
            el("button", { type: "button", class: "primary", text: "Accept", disabled: busy, onclick: () => decide("accept") }),
            el("button", { type: "button", text: "Reject", disabled: busy, onclick: () => decide("reject") }),
            siteUrl ? el("button", { type: "button", class: "quiet", text: "Open in editor", onclick: openEditor }) : null,
          )
        : el("p", { class: "state", text: states[proposal.status] || proposal.status }),
      !pending && siteUrl ? el("div", { class: "row" }, el("button", { type: "button", class: "quiet", text: "Open in editor", onclick: openEditor })) : null,
      message ? el("p", { class: "proposal-note", text: message }) : null,
    ),
  );
}

app.ontoolresult = (result) => {
  const data = parse(result);
  if (result && result.isError) {
    message = `This proposal was not recorded: ${data.message || "the server refused it."}`;
    render();
    return;
  }
  if (data.proposal) {
    proposal = data.proposal;
    siteUrl = data.site_url || "";
    render();
    report({ stage: "shown" });
    refresh();
    clearInterval(timer);
    timer = setInterval(refresh, 5000);
  }
};
app.onhostcontextchanged = applyHost;
app.onteardown = async () => {
  clearInterval(timer);
  return {};
};
app.onerror = (err) => console.error(err);

render();
app.connect().then(applyHost);
