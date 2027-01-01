// Word-level diff (longest common subsequence) between the current and the suggested value.

function tokens(text) {
  return (text || "").split(/(\s+)/).filter((t) => t !== "");
}

// Words that differ only in letter case are matched, then shown as "recased" rather than removed and added.
const same = (x, y) => x.toLowerCase() === y.toLowerCase();

export function diffWords(before, after) {
  const a = tokens(before);
  const b = tokens(after);
  const lcs = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      lcs[i][j] = same(a[i], b[j]) ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }
  const parts = [];
  let i = 0;
  let j = 0;
  const push = (type, text) => {
    const last = parts[parts.length - 1];
    if (last && last.type === type) last.text += text;
    else parts.push({ type, text });
  };
  while (i < a.length && j < b.length) {
    if (same(a[i], b[j])) {
      push(a[i] === b[j] ? "same" : "recased", b[j]);
      i++;
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) {
      push("removed", a[i++]);
    } else {
      push("added", b[j++]);
    }
  }
  while (i < a.length) push("removed", a[i++]);
  while (j < b.length) push("added", b[j++]);
  return parts;
}

export default function Diff({ before, after }) {
  return (
    <span className="diff">
      {diffWords(before, after).map((part, index) =>
        part.type === "same" ? (
          <span key={index}>{part.text}</span>
        ) : part.type === "recased" ? (
          <span key={index} className="recased" title="Letter case changed">
            {part.text}
          </span>
        ) : part.type === "removed" ? (
          <del key={index}>{part.text}</del>
        ) : (
          <ins key={index}>{part.text}</ins>
        ),
      )}
    </span>
  );
}
