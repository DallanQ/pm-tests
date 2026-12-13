// The editor, shared by the website and by the view embedded in chat apps.
// It never talks to a server itself: it is handed a "transport" with load, save,
// poll and decide. The website's transport uses REST; the embedded one uses tool
// calls relayed by the host. Everything else is the same code.

import { Compartment, EditorState, StateEffect, StateField } from "@codemirror/state";
import { Decoration, EditorView, WidgetType, drawSelection, keymap } from "@codemirror/view";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { markdown } from "@codemirror/lang-markdown";
import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { tags } from "@lezer/highlight";
import { el, renderEdit, splitChange } from "./diff.js";
import { mergeText } from "./merge.js";

export class TransportError extends Error {
  constructor(code, message, data = {}) {
    super(message || code);
    this.code = code;
    this.data = data;
  }
}

const proseHighlight = HighlightStyle.define([
  { tag: tags.heading1, fontWeight: "700", fontSize: "1.4em" },
  { tag: tags.heading2, fontWeight: "700", fontSize: "1.2em" },
  { tag: [tags.heading3, tags.heading4, tags.heading5, tags.heading6], fontWeight: "700" },
  { tag: tags.strong, fontWeight: "700" },
  { tag: tags.emphasis, fontStyle: "italic" },
  { tag: tags.quote, color: "var(--muted)" },
  { tag: tags.monospace, fontFamily: "var(--mono)" },
  { tag: [tags.processingInstruction, tags.meta], color: "var(--muted)" },
  { tag: tags.link, textDecoration: "underline" },
]);

class InsertWidget extends WidgetType {
  constructor(text) {
    super();
    this.text = text;
  }
  eq(other) {
    return other.text === this.text;
  }
  toDOM() {
    const span = document.createElement("span");
    span.className = "cm-proposed-ins";
    span.textContent = this.text.replace(/\n/g, "↵ ");
    return span;
  }
  ignoreEvent() {
    return true;
  }
}

const setProposalMarks = StateEffect.define();
const proposalMarks = StateField.define({
  create: () => Decoration.none,
  update(value, tr) {
    value = value.map(tr.changes);
    for (const effect of tr.effects) if (effect.is(setProposalMarks)) value = effect.value;
    return value;
  },
  provide: (field) => EditorView.decorations.from(field),
});

function median(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  return Math.round(sorted[Math.floor(sorted.length / 2)]);
}

export function createStudio({ root, transport, documentId, options = {} }) {
  const opts = {
    saveDelayMs: 1500,
    pollSeconds: 4,
    idleAfterMs: 120000,
    idleFactor: 3,
    draftStore: null,
    inline: false,
    onStats: null,
    extraButtons: [],
    ...options,
  };

  const state = {
    name: "",
    revision: 0,
    savedContent: "",
    status: "loading", // loading | saved | unsaved | saving | offline | conflict | error
    conflict: null,
    proposals: [],
    saving: false,
    saveAgain: false,
    retryMs: 0,
    lastActivity: Date.now(),
    destroyed: false,
  };
  const stats = {
    saves: 0,
    saveFailures: 0,
    saveMs: [],
    polls: 0,
    pollFailures: 0,
    pollMs: [],
    conflicts: 0,
    merges: 0,
    startedAt: Date.now(),
    lastError: "",
  };
  let saveTimer = null;
  let pollTimer = null;
  let draftTimer = null;
  let view = null;
  const editable = new Compartment();

  // ---- layout ---------------------------------------------------------

  const statusPill = el("span", { class: "pill", text: "Loading…" });
  const title = el("span", { class: "doc-name" });
  const toolbar = el("div", { class: "toolbar" }, title, statusPill, el("span", { class: "spacer" }), ...opts.extraButtons);
  const banner = el("div", { class: "banners" });
  const editorHost = el("div", { class: "editor-host" });
  const proposalsBox = el("div", { class: "proposals" });
  const statsLine = el("div", { class: "stats-line" });
  root.classList.add("studio");
  if (opts.inline) root.classList.add("inline");
  root.replaceChildren(toolbar, banner, editorHost, proposalsBox, statsLine);

  const text = () => (view ? view.state.doc.toString() : "");
  const isDirty = () => text() !== state.savedContent;

  function setStatus(status) {
    state.status = status;
    const labels = {
      loading: "Loading…",
      saved: "Saved",
      unsaved: "Unsaved",
      saving: "Saving…",
      offline: "Offline – will retry",
      conflict: "Changed elsewhere",
      error: "Error",
    };
    statusPill.textContent = labels[status] || status;
    statusPill.dataset.status = status;
  }

  function showBanner(kind, message, actions = [], sticky = true) {
    const node = el(
      "div",
      { class: `banner ${kind}`, role: "status" },
      el("span", { text: message }),
      ...actions.map(([label, handler]) => el("button", { type: "button", text: label, onclick: handler })),
    );
    node.dataset.kind = kind;
    for (const old of banner.querySelectorAll(`[data-kind="${kind}"]`)) old.remove();
    banner.append(node);
    if (!sticky) setTimeout(() => node.remove(), 6000);
    return node;
  }
  const clearBanner = (kind) => banner.querySelectorAll(`[data-kind="${kind}"]`).forEach((n) => n.remove());

  function publishStats() {
    const parts = [];
    if (stats.saves) parts.push(`Saves ${stats.saves} (median ${median(stats.saveMs)} ms, slowest ${Math.round(Math.max(...stats.saveMs))} ms)`);
    if (stats.saveFailures) parts.push(`save failures ${stats.saveFailures}`);
    parts.push(`Refreshes ${stats.polls}` + (stats.pollMs.length ? ` (median ${median(stats.pollMs)} ms)` : ""));
    if (stats.pollFailures) parts.push(`refresh failures ${stats.pollFailures}`);
    parts.push(`${Math.round((Date.now() - stats.startedAt) / 60000)} min open`);
    statsLine.textContent = parts.join(" · ");
    if (opts.onStats) opts.onStats(snapshotStats());
  }

  function snapshotStats() {
    return {
      saves: stats.saves,
      save_failures: stats.saveFailures,
      save_ms_median: median(stats.saveMs),
      save_ms_max: stats.saveMs.length ? Math.round(Math.max(...stats.saveMs)) : null,
      polls: stats.polls,
      poll_failures: stats.pollFailures,
      poll_ms_median: median(stats.pollMs),
      poll_ms_max: stats.pollMs.length ? Math.round(Math.max(...stats.pollMs)) : null,
      conflicts: stats.conflicts,
      merges: stats.merges,
      minutes_open: Math.round((Date.now() - stats.startedAt) / 6000) / 10,
      last_error: stats.lastError,
    };
  }

  // ---- editor ---------------------------------------------------------

  function setEditorText(content) {
    // Keep the author's place: by distance from the start if the text before the cursor is the
    // same, else by distance from the end if the text after it is.
    const old = text();
    let head = view.state.selection.main.head;
    if (!content.startsWith(old.slice(0, head)) && content.endsWith(old.slice(head))) head = content.length - (old.length - head);
    head = Math.max(0, Math.min(head, content.length));
    view.dispatch({
      changes: { from: 0, to: view.state.doc.length, insert: content },
      selection: { anchor: head },
      userEvent: "remote",
    });
  }

  // Saves from the website are all labelled "website", which tells the author nothing.
  const changedBy = (by) => (by && by !== "website" ? "by " + by : "elsewhere");

  function adopt(revision, content) {
    state.revision = revision;
    state.savedContent = content;
  }

  function onDocChanged() {
    state.lastActivity = Date.now();
    if (state.status === "conflict") return;
    if (isDirty()) {
      setStatus("unsaved");
      clearTimeout(saveTimer);
      saveTimer = setTimeout(save, opts.saveDelayMs);
      scheduleDraft();
    } else if (!state.saving) {
      setStatus("saved");
    }
    refreshMarks();
  }

  function scheduleDraft() {
    if (!opts.draftStore) return;
    clearTimeout(draftTimer);
    draftTimer = setTimeout(writeDraft, 300);
  }

  function writeDraft() {
    if (!opts.draftStore || !view) return;
    if (isDirty()) opts.draftStore.write(documentId, { base_revision: state.revision, content: text(), at: Date.now() });
    else opts.draftStore.clear(documentId);
  }

  function buildEditor(content) {
    view = new EditorView({
      parent: editorHost,
      state: EditorState.create({
        doc: content,
        extensions: [
          history(),
          drawSelection(),
          keymap.of([...defaultKeymap, ...historyKeymap]),
          markdown(),
          syntaxHighlighting(proseHighlight),
          EditorView.lineWrapping,
          // Prose, not code: let the phone keyboard capitalise, correct and check spelling.
          EditorView.contentAttributes.of({
            autocapitalize: "sentences",
            autocorrect: "on",
            spellcheck: "true",
            "aria-label": "Document text",
          }),
          editable.of(EditorView.editable.of(true)),
          proposalMarks,
          EditorView.updateListener.of((update) => {
            if (update.docChanged && !update.transactions.some((t) => t.isUserEvent("remote"))) onDocChanged();
            if (update.selectionSet || update.docChanged) {
              const sel = update.state.selection.main;
              if (opts.onSelection) opts.onSelection(update.state.sliceDoc(sel.from, sel.to));
            }
          }),
        ],
      }),
    });
  }

  const setEditable = (on) => view.dispatch({ effects: editable.reconfigure(EditorView.editable.of(on)) });

  // ---- save -----------------------------------------------------------

  async function save({ keepalive = false } = {}) {
    clearTimeout(saveTimer);
    if (state.destroyed || !view || state.status === "conflict") return;
    if (state.saving) {
      state.saveAgain = true;
      return;
    }
    if (!isDirty()) {
      setStatus("saved");
      return;
    }
    const content = text();
    state.saving = true;
    setStatus("saving");
    const started = performance.now();
    try {
      const result = await transport.save(documentId, state.revision, content, { keepalive });
      stats.saves++;
      stats.saveMs.push(performance.now() - started);
      state.retryMs = 0;
      clearBanner("offline");
      if (result.merged) {
        // The document had changed elsewhere, in other paragraphs, and the server kept both.
        // If the author typed on meanwhile, carry that typing over to the combined text.
        const local = text();
        const shown = local === content ? result.content : mergeText(content, local, result.content);
        if (shown === null) {
          stats.conflicts++;
          enterConflict(result.revision, result.content, result.other_by);
          return;
        }
        stats.merges++;
        adopt(result.revision, result.content);
        if (shown !== local) setEditorText(shown);
        noteCombined(content, result);
        if (isDirty()) {
          clearTimeout(saveTimer);
          saveTimer = setTimeout(save, 50);
        }
      } else {
        adopt(result.revision, content);
      }
      setStatus(isDirty() ? "unsaved" : "saved");
      writeDraft();
      refreshMarks();
    } catch (err) {
      if (err instanceof TransportError && err.code === "revision_conflict") {
        stats.conflicts++;
        enterConflict(err.data.current_revision, err.data.current_content, err.data.updated_by);
      } else {
        stats.saveFailures++;
        stats.lastError = String(err && err.message ? err.message : err);
        state.retryMs = Math.min(30000, state.retryMs ? state.retryMs * 2 : 3000);
        setStatus("offline");
        writeDraft();
        saveTimer = setTimeout(save, state.retryMs);
      }
    } finally {
      state.saving = false;
      publishStats();
      if (state.saveAgain) {
        state.saveAgain = false;
        if (isDirty() && state.status !== "conflict") saveTimer = setTimeout(save, 50);
      }
    }
  }

  function enterConflict(serverRevision, serverContent, by) {
    state.conflict = { serverRevision, serverContent };
    setStatus("conflict");
    writeDraft();
    const preview = el("pre", { class: "other-version", hidden: true, text: serverContent });
    const node = showBanner(
      "conflict",
      `This document was changed ${changedBy(by)}, in the same place as your unsaved text. Nothing has been overwritten.`,
      [
        ["Keep my text", () => resolveConflict("mine")],
        ["Use the other version", () => resolveConflict("theirs")],
        ["Show the other version", () => (preview.hidden = !preview.hidden)],
      ],
    );
    node.append(preview);
  }

  // After the server combined the author's text with a change made elsewhere: say so, and let the
  // author take one side alone. `mine` is the text as it was sent.
  function noteCombined(mine, result) {
    const combined = result.content;
    const only = (content) => () => {
      clearBanner("combined");
      if (text() !== combined) {
        showBanner("info", "You have typed since then, so nothing was changed.", [], false);
        return;
      }
      setEditorText(content);
      setStatus("unsaved");
      save();
    };
    showBanner(
      "combined",
      `This document was also changed ${changedBy(result.other_by)}, in a different paragraph. Both changes were kept.`,
      [
        ["OK", () => clearBanner("combined")],
        ["Keep only my text", only(mine)],
        ["Keep only the other version", only(result.other_content)],
      ],
    );
  }

  function resolveConflict(choice) {
    const { serverRevision, serverContent } = state.conflict;
    state.conflict = null;
    clearBanner("conflict");
    adopt(serverRevision, serverContent);
    if (choice === "theirs") {
      setEditorText(serverContent);
      if (opts.draftStore) opts.draftStore.clear(documentId);
      setStatus("saved");
    } else {
      setStatus("unsaved");
      save();
    }
    refreshMarks();
  }

  // ---- refresh --------------------------------------------------------

  function schedulePoll() {
    clearTimeout(pollTimer);
    if (state.destroyed) return;
    const idle = Date.now() - state.lastActivity > opts.idleAfterMs;
    pollTimer = setTimeout(poll, opts.pollSeconds * 1000 * (idle ? opts.idleFactor : 1));
  }

  async function poll() {
    if (state.destroyed) return;
    if (document.visibilityState === "hidden" || state.saving || state.status === "loading") return schedulePoll();
    const started = performance.now();
    try {
      const result = await transport.poll(documentId, state.revision);
      stats.polls++;
      stats.pollMs.push(performance.now() - started);
      if (stats.pollMs.length > 2000) stats.pollMs.shift();
      if (state.status === "offline" && !isDirty()) setStatus("saved");
      if (result.changed && result.revision !== state.revision && state.status !== "conflict" && !state.saving) {
        if (!isDirty()) {
          adopt(result.revision, result.content);
          setEditorText(result.content);
          showBanner("info", `Updated: changed ${changedBy(result.updated_by)}.`, [], false);
        } else {
          // Unsaved text here and a change elsewhere: send the text as it stands. The server
          // combines the two if they are in different paragraphs, or refuses and both are shown.
          clearTimeout(saveTimer);
          saveTimer = setTimeout(save, 0);
        }
      }
      setProposals(result.pending_proposals || []);
    } catch (err) {
      stats.pollFailures++;
      stats.lastError = String(err && err.message ? err.message : err);
    }
    publishStats();
    schedulePoll();
  }

  // ---- proposals ------------------------------------------------------

  function locate(edit) {
    const content = text();
    const first = content.indexOf(edit.old_text);
    if (first < 0 || content.indexOf(edit.old_text, first + 1) >= 0) return null;
    return { from: first, to: first + edit.old_text.length };
  }

  function refreshMarks() {
    if (!view) return;
    const ranges = [];
    for (const proposal of state.proposals) {
      for (const edit of proposal.edits) {
        const at = locate(edit);
        if (!at) continue;
        // Mark only the words that change, not the whole quoted passage.
        const { before, removed, added } = splitChange(edit.old_text, edit.new_text);
        const from = at.from + before.length;
        const to = from + removed.length;
        if (removed) ranges.push(Decoration.mark({ class: "cm-proposed-del" }).range(from, to));
        if (added) ranges.push(Decoration.widget({ widget: new InsertWidget(added), side: 1 }).range(to));
      }
    }
    view.dispatch({ effects: setProposalMarks.of(Decoration.set(ranges, true)) });
  }

  function setProposals(list) {
    const before = state.proposals.map((p) => p.id).join(",");
    const after = list.map((p) => p.id).join(",");
    state.proposals = list;
    if (before !== after) renderProposals();
    refreshMarks();
  }

  function renderProposals() {
    proposalsBox.replaceChildren();
    if (!state.proposals.length) return;
    const many = state.proposals.length > 1;
    proposalsBox.append(
      el(
        "div",
        { class: "proposals-head" },
        el("strong", { text: many ? `${state.proposals.length} proposed changes` : "Proposed change" }),
        many ? el("button", { type: "button", class: "primary", text: "Accept all", onclick: acceptAll }) : null,
      ),
    );
    for (const proposal of state.proposals) {
      const note = el("p", { class: "proposal-note" });
      const card = el(
        "div",
        { class: "proposal", "data-id": proposal.id },
        proposal.rationale ? el("p", { class: "rationale", text: proposal.rationale }) : null,
        ...proposal.edits.map(renderEdit),
        el(
          "div",
          { class: "row" },
          el("button", { type: "button", class: "primary", text: "Accept", onclick: () => decide(proposal, "accept", note) }),
          el("button", { type: "button", text: "Reject", onclick: () => decide(proposal, "reject", note) }),
          el("button", { type: "button", class: "quiet", text: "Show in text", onclick: () => showInText(proposal, note) }),
          el("span", { class: "origin", text: proposal.origin ? `from ${proposal.origin}` : "" }),
        ),
        note,
      );
      proposalsBox.append(card);
    }
  }

  function showInText(proposal, note) {
    const at = locate(proposal.edits[0]);
    if (!at) {
      note.textContent = "That text is no longer in the document as quoted.";
      return;
    }
    view.dispatch({ selection: { anchor: at.from, head: at.to }, effects: EditorView.scrollIntoView(at.from, { y: "center" }) });
    view.focus();
  }

  async function decide(proposal, decision, note) {
    note.textContent = decision === "accept" ? "Applying…" : "Rejecting…";
    setEditable(false);
    try {
      if (decision === "accept" && isDirty()) {
        await save();
        if (isDirty() || state.status === "conflict") throw new TransportError("unsaved", "Your own text could not be saved first, so nothing was applied.");
      }
      const result = await transport.decide(proposal.id, decision);
      if (decision === "accept" && typeof result.content === "string") {
        adopt(result.revision, result.content);
        setEditorText(result.content);
        setStatus("saved");
        showBanner("info", "Change applied.", [], false);
      }
      setProposals(state.proposals.filter((p) => p.id !== proposal.id));
      return true;
    } catch (err) {
      if (err instanceof TransportError && err.code === "proposal_stale") {
        setProposals(state.proposals.filter((p) => p.id !== proposal.id));
        showBanner("warn", "That proposal no longer fits the text, so it was not applied. Ask for a fresh one.", [], false);
      } else {
        note.textContent = `Could not ${decision}: ${err.message || err}`;
      }
      return false;
    } finally {
      setEditable(true);
    }
  }

  async function acceptAll() {
    for (const proposal of [...state.proposals]) {
      const card = proposalsBox.querySelector(`[data-id="${proposal.id}"] .proposal-note`);
      const ok = await decide(proposal, "accept", card || el("p"));
      if (!ok) break;
    }
  }

  // ---- start ----------------------------------------------------------

  async function start() {
    let doc;
    try {
      doc = await transport.load(documentId);
    } catch (err) {
      setStatus("error");
      showBanner("warn", `Could not load the document: ${err.message || err}`, [["Try again", () => { clearBanner("warn"); start(); }]]);
      return;
    }
    state.name = doc.name;
    title.textContent = doc.name;
    adopt(doc.revision, doc.content);
    const draft = opts.draftStore ? opts.draftStore.read(documentId) : null;
    if (!view) buildEditor(doc.content);
    else setEditorText(doc.content);
    setStatus("saved");
    if (draft && typeof draft.content === "string" && draft.content !== doc.content) {
      setEditorText(draft.content);
      // If the document has changed since this text was typed, send it against the version it was
      // typed on. The server combines the two, or refuses and both versions are shown.
      state.revision = draft.base_revision;
      setStatus("unsaved");
      showBanner("info", "Restored text you typed on this device that had not been saved yet.", [], false);
      saveTimer = setTimeout(save, 400);
    } else if (opts.draftStore) {
      opts.draftStore.clear(documentId);
    }
    setProposals(doc.pending_proposals || []);
    publishStats();
    schedulePoll();
  }

  function flush() {
    writeDraft();
    if (view && isDirty() && state.status !== "conflict") save({ keepalive: true });
  }
  const onVisibility = () => {
    if (document.visibilityState === "hidden") flush();
    else poll();
  };
  document.addEventListener("visibilitychange", onVisibility);
  window.addEventListener("pagehide", flush);
  const touch = () => (state.lastActivity = Date.now());
  root.addEventListener("pointerdown", touch);
  root.addEventListener("keydown", touch);

  start();

  return {
    get name() { return state.name; },
    get revision() { return state.revision; },
    get status() { return state.status; },
    selection() {
      if (!view) return "";
      const sel = view.state.selection.main;
      return view.state.sliceDoc(sel.from, sel.to);
    },
    stats: snapshotStats,
    // For the 30-minute refresh test: keep refreshing at the full rate even when idle.
    keepFullRate(on) {
      opts.idleFactor = on ? 1 : 3;
    },
    flush,
    refresh: poll,
    destroy() {
      state.destroyed = true;
      clearTimeout(saveTimer);
      clearTimeout(pollTimer);
      clearTimeout(draftTimer);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("pagehide", flush);
      if (view) view.destroy();
    },
  };
}
