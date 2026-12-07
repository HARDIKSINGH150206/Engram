/** Subsequence fuzzy score: lower is better; null = no match. */
export function fuzzy(q: string, s: string): number | null {
  if (!q) return 0;
  const a = q.toLowerCase();
  const b = s.toLowerCase();
  const direct = b.indexOf(a);
  if (direct >= 0) return direct;
  let i = 0;
  let gaps = 0;
  for (let j = 0; j < b.length && i < a.length; j++) {
    if (b[j] === a[i]) i++;
    else if (i > 0) gaps++;
  }
  return i === a.length ? 100 + gaps : null;
}

