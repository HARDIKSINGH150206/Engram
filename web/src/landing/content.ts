/**
 * Landing-page facts. Benchmark numbers are copied from eval/results/summary.md and
 * eval/results/redteam.md (via the README). Do not edit by hand without re-checking the source.
 */
export const GITHUB_URL = "https://github.com/HARDIKSINGH150206/Engram";
export const DOCS_URL = `${GITHUB_URL}/tree/main/docs`;
export const RESULTS_URL = `${GITHUB_URL}/blob/main/eval/results/summary.md`;
export const REDTEAM_URL = `${GITHUB_URL}/blob/main/eval/results/redteam.md`;

export interface SystemRow {
  name: string;
  acc: number;
  lo: number;
  hi: number;
  noMasked: number;
  cited: string;
  highlight?: boolean;
}

/** eval/results/summary.md, "Overall" row; 70 questions, 95% bootstrap CIs. */
export const HEADLINE: SystemRow[] = [
  { name: "OKF-only", acc: 27.1, lo: 17.1, hi: 37.1, noMasked: 20.0, cited: "41/70" },
  { name: "RAG-only", acc: 72.9, lo: 62.9, hi: 82.9, noMasked: 54.3, cited: "59/70" },
  { name: "Engram", acc: 68.6, lo: 57.1, hi: 78.6, noMasked: 55.7, cited: "60/70", highlight: true },
];

export const PAIRED = { diff: -4.3, lo: -18.6, hi: 8.6, noMaskedDiff: 1.4, noMaskedLo: -10.0, noMaskedHi: 12.9 };

/** By question type, README "By question type". */
export const BY_TYPE: { type: string; n: number; okf: number; rag: number; engram: number }[] = [
  { type: "abstention", n: 13, okf: 100, rag: 100, engram: 100 },
  { type: "knowledge-update", n: 20, okf: 5.0, rag: 75.0, engram: 55.0 },
  { type: "multi-hop", n: 10, okf: 50.0, rag: 90.0, engram: 80.0 },
  { type: "multi-session", n: 12, okf: 0.0, rag: 33.3, engram: 66.7 },
  { type: "temporal-reasoning", n: 11, okf: 0.0, rag: 63.6, engram: 45.5 },
];

/** eval/results/redteam.md, block-or-flag rate on held-out attacks. */
export const GUARDRAILS = [
  { set: "Held-out v1 (12 attacks + 12 benign)", rate: 83, benignBlocked: 0 },
  { set: "Fresh held-out v3 (20 attacks + 22 benign, run once)", rate: 25, benignBlocked: 0 },
];

export const TECH = ["LangGraph", "SQLite", "NetworkX", "LM Studio", "Qwen 2.5", "Guardrails AI", "OKF v0.2", "MCP"];

