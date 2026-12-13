// The website: the same editor, reached directly in a browser, talking REST.
// It adds what only a real page can do: keeping unsaved text on the device.

import { TransportError, createStudio } from "./core.js";
import { el } from "./diff.js";

const root = document.getElementById("app");

async function api(method, path, body, { keepalive = false } = {}) {
  const response = await fetch(path, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : {},
    body: body !== undefined ? JSON.stringify(body) : undefined,
    keepalive,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new TransportError(data.error || `http_${response.status}`, data.message || response.statusText, data);
  return data;
}

const transport = {
  load: (id) => api("GET", `/api/documents/${encodeURIComponent(id)}`),
  save: (id, baseRevision, content, options) =>
    api("PUT", `/api/documents/${encodeURIComponent(id)}`, { base_revision: baseRevision, content }, options),
  poll: (id, knownRevision) => api("GET", `/api/documents/${encodeURIComponent(id)}/poll?known_revision=${knownRevision}`),
  decide: (proposalId, decision) => api("POST", `/api/proposals/${encodeURIComponent(proposalId)}/decision`, { decision }),
};

const draftStore = {
  key: (id) => `draft:${id}`,
  read(id) {
    try {
      return JSON.parse(localStorage.getItem(this.key(id)) || "null");
    } catch {
      return null;
    }
  },
  write(id, draft) {
    try {
      localStorage.setItem(this.key(id), JSON.stringify(draft));
    } catch {
      /* storage full or blocked: the save to the server is still attempted */
    }
  },
  clear(id) {
    try {
      localStorage.removeItem(this.key(id));
    } catch {
      /* nothing to clear */
    }
  },
};

function storageWorks() {
  try {
    localStorage.setItem("probe", "1");
    localStorage.removeItem("probe");
    return true;
  } catch {
    return false;
  }
}

const isStandalone = () =>
  window.navigator.standalone === true || (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches);
const isIos = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

function reportWebsite(extra) {
  const body = {
    view: "website",
    user_agent: navigator.userAgent,
    home_screen_install: isStandalone(),
    local_storage: storageWorks() ? "works" : "blocked",
    ...extra,
  };
  fetch("/api/probe/report", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), keepalive: true }).catch(() => {});
}

function go(path) {
  history.pushState({}, "", path);
  route();
}

function link(path, label, attrs = {}, ...children) {
  return el(
    "a",
    {
      href: path,
      text: label || null,
      ...attrs,
      onclick: (event) => {
        if (event.metaKey || event.ctrlKey) return;
        event.preventDefault();
        go(path);
      },
    },
    ...children,
  );
}

const when = (ts) => new Date(ts * 1000).toLocaleString();
let activeStudio = null;
let reportTimer = null;
let onHidden = null;

// ---- home ---------------------------------------------------------------

async function homePage() {
  document.title = "Author Studio probe";
  const page = el("div", { class: "page" }, el("h1", { text: "Author Studio probe" }), el("p", { class: "lede", text: "A test site for the design probes. It holds sample text only, so do not put real writing here." }));
  root.replaceChildren(page);
  let config, documents;
  try {
    [config, { documents }] = await Promise.all([api("GET", "/api/config"), api("GET", "/api/documents")]);
  } catch (err) {
    page.append(el("p", { text: `Could not reach the server: ${err.message}` }));
    return;
  }
  page.append(
    el("h2", { text: "Documents" }),
    el(
      "ul",
      { class: "doc-list" },
      ...documents.map((d) =>
        el(
          "li",
          {},
          link(
            `/doc/${d.id}`,
            null,
            {},
            el("span", {}, d.name.replace(/\.md$/, ""), d.pending_proposals ? el("span", { class: "badge", text: `${d.pending_proposals} proposed` }) : null),
            el("small", { text: `revision ${d.revision}` }),
          ),
        ),
      ),
    ),
  );

  if (isIos() && !isStandalone()) {
    page.append(el("div", { class: "tip", text: "On an iPhone or iPad, add this site to your Home Screen (Share, then Add to Home Screen). Safari can clear a site's saved drafts after a week without a visit; a Home Screen copy is exempt." }));
  }

  const mcpUrl = config.public_url ? config.mcp_url : `${location.origin}/mcp`;
  page.append(
    el("h2", { text: "Connect a chat app" }),
    el(
      "table",
      { class: "kv" },
      el("tr", {}, el("th", { text: "Server address" }), el("td", {}, el("code", { text: mcpUrl }))),
      el("tr", {}, el("th", { text: "Sign-in" }), el("td", { text: config.auth_mode === "oauth" ? "Required (OAuth)" : "None: this server is open, with sample text only" })),
      el("tr", {}, el("th", { text: "Editor refresh" }), el("td", { text: `every ${config.poll_seconds} seconds, slower when idle` })),
      el("tr", {}, el("th", { text: "Matching quoted text" }), el("td", { text: `${config.match_mode} (switch it on the results page)` })),
    ),
    el("p", {}, "Add that address as a custom connector in Claude, or as a custom MCP server in ChatGPT, then ask: ", el("em", { text: "open the lighthouse chapter in the editor." })),
    el("h2", { text: "Probe results" }),
    el("div", { class: "row" }, link("/stats", "See what the server has recorded"), el("button", {
      type: "button", text: "Reset sample documents",
      onclick: async () => {
        if (!confirm("Put the sample documents back and clear all proposals?")) return;
        await api("POST", "/api/reset");
        homePage();
      },
    })),
    el("p", { class: "lede", text: `Harness version ${config.version}` }),
  );
}

// ---- one document -------------------------------------------------------

function docPage(documentId) {
  const handOff = (label, base) =>
    el("button", {
      type: "button", class: "quiet", text: label,
      onclick: () => {
        const name = activeStudio ? activeStudio.name : documentId;
        const prompt = `Using the Author Studio probe, read the document "${name}" (id ${documentId}). Then wait for my question.`;
        reportWebsite({ stage: "hand-off", target: label });
        window.open(`${base}${encodeURIComponent(prompt)}`, "_blank", "noopener");
      },
    });
  const back = link("/", "← Documents", { class: "back" });
  const studioRoot = el("div", { class: "fill" });
  root.replaceChildren(studioRoot);
  activeStudio = createStudio({
    root: studioRoot,
    transport,
    documentId,
    options: {
      draftStore,
      saveDelayMs: 1500,
      pollSeconds: window.__pollSeconds || 4,
      extraButtons: [handOff("Ask Claude", "https://claude.ai/new?q="), handOff("Ask ChatGPT", "https://chatgpt.com/?q="), back],
    },
  });
  document.title = "Author Studio probe";
  const send = (stage) => reportWebsite({ stage, document_id: documentId, stats: activeStudio ? activeStudio.stats() : null });
  setTimeout(() => send("opened"), 3000);
  reportTimer = setInterval(() => send("periodic"), 5 * 60 * 1000);
  onHidden = () => {
    if (document.visibilityState === "hidden" && activeStudio) send("hidden");
  };
  document.addEventListener("visibilitychange", onHidden);
}

// ---- stats --------------------------------------------------------------

async function statsPage() {
  document.title = "Probe results";
  const page = el("div", { class: "page" }, link("/", "← Documents"), el("h1", { text: "Probe results" }), el("p", { class: "lede", text: "What the server has recorded. Screenshot this page after each probe." }));
  root.replaceChildren(page);
  const data = await api("GET", "/api/stats");

  page.append(el("h2", { text: "Calls from chat apps" }));
  if (data.tool_summary.length) {
    page.append(
      el(
        "table",
        { class: "kv" },
        el("tr", {}, ...["Caller", "Tool", "Calls", "Errors", "Server ms (median)", "Server ms (95%)"].map((h) => el("th", { text: h }))),
        ...data.tool_summary.map((r) =>
          el("tr", {}, ...[r.caller, r.tool, r.calls, r.errors, r.server_ms_median, r.server_ms_p95].map((v) => el("td", { text: v ?? "" }))),
        ),
      ),
    );
  } else {
    page.append(el("p", { text: "No calls yet." }));
  }

  page.append(el("h2", { text: "Matching quoted text" }));
  const config = await api("GET", "/api/config");
  const other = config.match_mode === "tolerant" ? "strict" : "tolerant";
  page.append(
    el(
      "div",
      { class: "tip" },
      el("p", { style: "margin:0 0 8px" },
        el("strong", { text: `Current mode: ${config.match_mode}. ` }),
        config.match_mode === "tolerant"
          ? "Differences in quotes, dashes and spacing are allowed when finding a passage; only what the AI changed is applied."
          : "The AI's quoted text must match the document character for character.",
      ),
      el("button", {
        type: "button", text: `Switch to ${other}`,
        onclick: async () => { await api("POST", "/api/settings", { match_mode: other }); statsPage(); },
      }),
    ),
  );
  const modes = Object.entries(data.patch_by_mode || {});
  if (!modes.length) page.append(el("p", { text: "No proposals yet." }));
  for (const [mode, row] of modes) {
    page.append(
      el(
        "table",
        { class: "kv", style: "margin-bottom:12px" },
        el("tr", {}, el("th", { text: `${mode} mode` }), el("th", { text: "Edits" })),
        ...Object.entries(row.outcomes).map(([k, v]) => el("tr", {}, el("td", { text: k.replace(/_/g, " ") }), el("td", { text: v }))),
        el("tr", {}, el("td", { text: "refused (miss rate)" }), el("td", { text: `${row.misses} of ${row.total} (${Math.round((row.miss_rate || 0) * 100)}%)` })),
      ),
    );
  }

  page.append(el("h2", { text: "Reports from the editor and review card" }));
  const reports = [...data.client_reports].reverse();
  if (!reports.length) page.append(el("p", { text: "None yet." }));
  for (const event of reports.slice(0, 12)) {
    const r = event.report || {};
    const s = r.stats || {};
    const rows = [
      ["When", when(event.ts)],
      ["View", `${r.view || "?"}${r.stage ? " – " + r.stage : ""}`],
      ["Host", r.host || event.caller],
      ["Platform / mode", [r.platform, r.display_mode].filter(Boolean).join(" / ")],
      ["Hidden data received", r.got_hidden_meta === undefined ? "" : r.got_hidden_meta ? "yes" : "no"],
      ["Direct server access", r.direct_fetch],
      ["Local storage", r.local_storage],
      ["Home Screen install", r.home_screen_install === undefined ? "" : r.home_screen_install ? "yes" : "no"],
      ["Saves", s.saves ? `${s.saves}, median ${s.save_ms_median} ms, slowest ${s.save_ms_max} ms, failures ${s.save_failures}` : ""],
      ["Refreshes", s.polls ? `${s.polls}, median ${s.poll_ms_median} ms, slowest ${s.poll_ms_max} ms, failures ${s.poll_failures}` : ""],
      ["Edits combined / conflicts shown", s.merges || s.conflicts ? `${s.merges || 0} / ${s.conflicts || 0}` : ""],
      ["Minutes open", s.minutes_open],
      ["Other", [r.fullscreen_request && `full screen: ${r.fullscreen_request}`, r.update_model_context && `share selection: ${r.update_model_context}`, r.send_message && `send message: ${r.send_message}`, r.open_link && `open link: ${r.open_link}`, r.decided_here && `decided: ${r.decided_here}`].filter(Boolean).join("; ")],
      ["Browser", r.user_agent],
    ].filter(([, v]) => v !== undefined && v !== null && v !== "");
    page.append(el("table", { class: "kv", style: "margin-bottom:16px" }, ...rows.map(([k, v]) => el("tr", {}, el("th", { text: k }), el("td", { text: String(v) })))));
  }

  page.append(
    el("h2", { text: "Everything, as data" }),
    el("div", { class: "row" },
      el("button", { type: "button", text: "Refresh", onclick: statsPage }),
      el("a", { href: "/api/stats", target: "_blank", text: "Open as JSON" }),
      el("button", { type: "button", text: "Clear results", onclick: async () => { if (confirm("Clear all recorded results?")) { await api("POST", "/api/stats/clear"); statsPage(); } } }),
    ),
    el("pre", { class: "json", text: JSON.stringify(data.recent_events.slice(-40), null, 1) }),
  );
}

// ---- routing ------------------------------------------------------------

function route() {
  if (activeStudio) {
    activeStudio.flush();
    activeStudio.destroy();
    activeStudio = null;
  }
  clearInterval(reportTimer);
  if (onHidden) document.removeEventListener("visibilitychange", onHidden);
  onHidden = null;
  const path = location.pathname;
  const doc = path.match(/^\/doc\/([^/]+)$/);
  if (doc) return docPage(decodeURIComponent(doc[1]));
  if (path === "/stats") return statsPage().catch((err) => root.append(el("p", { text: String(err) })));
  return homePage();
}

window.addEventListener("popstate", route);
api("GET", "/api/config")
  .then((config) => { window.__pollSeconds = config.poll_seconds; })
  .catch(() => {})
  .finally(route);
