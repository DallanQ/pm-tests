// Combining the author's newest typing with a version the server has just combined.
//
// The server does the real work (harness/merge.py). This is for the moment after it: the author
// went on typing while that save was on its way, so the text in the editor is newer than the text
// that was sent. It carries the newer typing over to the combined text, or says it cannot.
//
//   mergeText(base, mine, theirs) -> the combined text, or null when the changes meet
//
// It treats each side's changes as one stretch of paragraphs, from the first that differs to the
// last, and combines the two only when at least one unchanged piece lies between them. Whatever it
// returns holds both sides' changes whole, with everything else as it was in `base`.

const BREAK = /(\r?\n(?:[ \t]*\r?\n)+)/;

export const splitParagraphs = (text) => text.split(BREAK);

function stretch(base, other) {
  let start = 0;
  const limit = Math.min(base.length, other.length);
  while (start < limit && base[start] === other[start]) start++;
  let tail = 0;
  while (tail < limit - start && base[base.length - 1 - tail] === other[other.length - 1 - tail]) tail++;
  return { start, end: base.length - tail, put: other.slice(start, other.length - tail) };
}

export function mergeText(base, mine, theirs) {
  if (mine === theirs || theirs === base) return mine;
  if (mine === base) return theirs;
  const parts = splitParagraphs(base);
  const a = stretch(parts, splitParagraphs(mine));
  const b = stretch(parts, splitParagraphs(theirs));
  const apart = a.end < b.start || b.end < a.start;
  if (!apart) return null;
  const [first, second] = a.start > b.start ? [a, b] : [b, a];
  parts.splice(first.start, first.end - first.start, ...first.put);
  parts.splice(second.start, second.end - second.start, ...second.put);
  return parts.join("");
}
