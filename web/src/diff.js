// Showing one proposed edit as removed (red) and added (green) text.

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return node;
}

// Trim what the old and new text share at each end, on word boundaries, so the
// reader sees the changed words and a little of what surrounds them.
export function splitChange(oldText, newText) {
  let start = 0;
  const max = Math.min(oldText.length, newText.length);
  while (start < max && oldText[start] === newText[start]) start++;
  const solid = (ch) => ch !== undefined && /\S/.test(ch);
  while (start > 0 && solid(oldText[start - 1]) && (solid(oldText[start]) || solid(newText[start]))) start--;
  let endOld = oldText.length;
  let endNew = newText.length;
  while (endOld > start && endNew > start && oldText[endOld - 1] === newText[endNew - 1]) {
    endOld--;
    endNew--;
  }
  while (endOld < oldText.length && solid(oldText[endOld]) && (solid(oldText[endOld - 1]) || solid(newText[endNew - 1]))) {
    endOld++;
    endNew++;
  }
  return {
    before: oldText.slice(0, start),
    removed: oldText.slice(start, endOld),
    added: newText.slice(start, endNew),
    after: oldText.slice(endOld),
  };
}

function clip(text, max, fromEnd) {
  if (text.length <= max) return text;
  return fromEnd ? "…" + text.slice(-max) : text.slice(0, max) + "…";
}

export function renderEdit(edit) {
  const { before, removed, added, after } = splitChange(edit.old_text, edit.new_text);
  const line = el(
    "p",
    { class: "edit-text" },
    clip(before, 80, true),
    removed ? el("del", { text: removed }) : null,
    added ? el("ins", { text: added }) : null,
    clip(after, 80, false),
  );
  return el(
    "div",
    { class: "edit" },
    line,
    edit.reason ? el("p", { class: "edit-reason", text: edit.reason }) : null,
  );
}
