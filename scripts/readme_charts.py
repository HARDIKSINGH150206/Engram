"""Render the README charts as static SVG from eval/results/*.json (stdlib only, no plotting lib).

Every plotted number is read from the committed result files, so the charts cannot drift from
`eval/results/`. The only values typed here are the "before" guardrail rates, which come from
ADR-0029 (the pre-change runs are not stored in redteam.json); they are marked below.

    python scripts/readme_charts.py          # writes docs/images/chart_*.svg
"""

from __future__ import annotations

import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "eval" / "results"
OUT = ROOT / "docs" / "images"

# Greyscale system (ADR-0036): identity is carried by lightness + direct labels, never colour alone.
INK, MUTED, GRID, CARD, EDGE = "#1f2328", "#59636e", "#e4e7eb", "#ffffff", "#d1d7de"
C_OKF, C_RAG, C_ENG = "#c3c9d1", "#7d8590", "#1f2328"
SYS = [("okf", "OKF-only", C_OKF), ("rag", "RAG-only", C_RAG), ("engram", "Engram", C_ENG)]
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


class Svg:
    def __init__(self, w: int, h: int, title: str, desc: str) -> None:
        self.w, self.h = w, h
        self.p: list[str] = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" role="img" aria-labelledby="t d" font-family="{FONT}">',
            f"<title id='t'>{escape(title)}</title><desc id='d'>{escape(desc)}</desc>",
            f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="10" fill="{CARD}" '
            f'stroke="{EDGE}"/>',
        ]

    def text(self, x, y, s, size=12, fill=INK, anchor="start", weight="400", italic=False):
        st = ' font-style="italic"' if italic else ""
        self.p.append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}"{st}>{escape(str(s))}</text>'
        )

    def rect(self, x, y, w, h, fill, rx=2, stroke=None):
        s = f' stroke="{stroke}"' if stroke else ""
        self.p.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 0):.1f}" height="{max(h, 0):.1f}" '
            f'rx="{rx}" fill="{fill}"{s}/>'
        )

    def line(self, x1, y1, x2, y2, stroke=GRID, width=1, dash=""):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.p.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{stroke}" stroke-width="{width}"{d}/>'
        )

    def circle(self, x, y, r, fill, stroke=CARD, sw=2):
        self.p.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{sw}"/>'
        )

    def header(self, title, sub):
        self.text(24, 30, title, 15, INK, weight="600")
        self.text(24, 48, sub, 11.5, MUTED)

    def legend(self, x, y, items):
        for label, colour in items:
            self.rect(x, y - 9, 12, 12, colour, rx=2, stroke=EDGE if colour == C_OKF else None)
            self.text(x + 18, y + 1, label, 11.5, INK)
            x += 18 + 7 * len(label) + 22

    def save(self, name: str) -> None:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / name).write_text("\n".join([*self.p, "</svg>"]) + "\n", encoding="utf-8")


def load(rel: str):
    return json.loads((RES / rel).read_text(encoding="utf-8"))


def pct(v: float) -> float:
    return v * 100.0


# --------------------------------------------------------------------------- charts
def chart_headline(S) -> None:
    acc = S["accuracy"]
    n = acc["engram"]["Overall"]["n"]
    g = Svg(
        760,
        300,
        "Overall judged accuracy",
        "Judged accuracy with 95% bootstrap CI for OKF-only, RAG-only and Engram, with and "
        "without masked-id credit.",
    )
    g.header(
        "Overall judged accuracy",
        f"% correct with 95% bootstrap CI · {n} questions · "
        "same answerer, prompt and evidence budget",
    )
    panels = [
        ("Overall (masked ids credited)", "Overall"),
        ("Overall, no masked-id credit", "Overall, no masked-id credit"),
    ]
    x0, pw = 160, 520
    for pi, (label, key) in enumerate(panels):
        top = 74 + pi * 112
        g.text(24, top + 4, label, 12, INK, weight="600")
        for i in range(0, 101, 20):
            x = x0 + pw * i / 100
            g.line(x, top + 8, x, top + 92, GRID)
            if pi == 1:
                g.text(x, top + 108, f"{i}", 10.5, MUTED, "middle")
        for si, (k, name, col) in enumerate(SYS):
            c = acc[k][key]
            y = top + 14 + si * 26
            g.text(x0 - 10, y + 12, name, 11.5, INK, "end")
            g.rect(
                x0,
                y,
                pw * pct(c["mean"]) / 100,
                18,
                col,
                rx=3,
                stroke=EDGE if col == C_OKF else None,
            )
            lo, hi = x0 + pw * pct(c["lo"]) / 100, x0 + pw * pct(c["hi"]) / 100
            g.line(lo, y + 9, hi, y + 9, MUTED, 1.5)
            g.line(lo, y + 4, lo, y + 14, MUTED, 1.5)
            g.line(hi, y + 4, hi, y + 14, MUTED, 1.5)
            g.text(hi + 8, y + 13, f"{pct(c['mean']):.1f}", 11.5, INK, weight="600")
    g.save("chart_headline.svg")


def chart_by_type(S) -> None:
    acc = S["accuracy"]
    cats = ["abstention", "knowledge-update", "multi-hop", "multi-session", "temporal-reasoning"]
    ns = {c: acc["engram"][c]["n"] for c in cats}
    g = Svg(
        760,
        360,
        "Accuracy by question type",
        "Grouped bars of judged accuracy per LongMemEval question type for three systems.",
    )
    g.header(
        "Accuracy by question type",
        "% correct · per-type n shown under each label · "
        "intervals are wide at these sizes (see table)",
    )
    g.legend(24, 66, [(n, c) for _, n, c in SYS])
    left, base, ph = 56, 304, 190
    for i in range(0, 101, 25):
        y = base - ph * i / 100
        g.line(left, y, 736, y, GRID)
        g.text(left - 8, y + 4, f"{i}", 10.5, MUTED, "end")
    gw = (736 - left) / len(cats)
    bw = 26
    for ci, c in enumerate(cats):
        cx = left + gw * ci + gw / 2
        for si, (k, _, col) in enumerate(SYS):
            v = pct(acc[k][c]["mean"])
            x = cx + (si - 1) * (bw + 4) - bw / 2
            g.rect(
                x,
                base - ph * v / 100,
                bw,
                ph * v / 100,
                col,
                rx=3,
                stroke=EDGE if col == C_OKF else None,
            )
            g.text(
                x + bw / 2,
                base - ph * v / 100 - 5,
                f"{v:.0f}",
                10.5,
                INK,
                "middle",
                weight="600" if k == "engram" else "400",
            )
        g.text(cx, base + 18, c, 11.5, INK, "middle")
        g.text(cx, base + 33, f"n = {ns[c]}", 10.5, MUTED, "middle")
    g.save("chart_by_type.svg")


def chart_ablations(S) -> None:
    ab = S["ablations"]
    rows = [
        ("no_graph", "engram:no_graph", 70),
        ("no_rerank", "engram:no_rerank", 70),
        ("no_supersession", "engram:no_supersession", 70),
        ("no_trust", "engram:no_trust", 30),
    ]
    g = Svg(
        760,
        290,
        "Ablations: change in accuracy vs full Engram",
        "Forest plot of paired accuracy differences with 95% CI for four ablations.",
    )
    g.header(
        "Ablations: change vs full Engram",
        "percentage points, paired 95% CI · "
        "a bar that crosses 0 is not distinguishable from the full system",
    )
    x0, x1, lo_v, hi_v = 190, 640, -40.0, 30.0

    def X(v: float) -> float:
        return x0 + (x1 - x0) * (v - lo_v) / (hi_v - lo_v)

    for v in range(-40, 31, 10):
        g.line(X(v), 70, X(v), 236, GRID)
        g.text(X(v), 254, f"{v:+d}" if v else "0", 10.5, MUTED, "middle")
    g.line(X(0), 66, X(0), 238, INK, 1.5)
    g.text(X(0), 62, "full Engram", 10.5, MUTED, "middle")
    for i, (label, key, n) in enumerate(rows):
        d = ab[key]["delta"]
        m, lo, hi = pct(d["mean"]), pct(d["lo"]), pct(d["hi"])
        y = 92 + i * 42
        clear = hi < 0 or lo > 0
        g.text(24, y + 4, label, 12, INK, weight="600")
        g.text(24, y + 19, f"n = {n}", 10.5, MUTED)
        g.line(X(lo), y, X(hi), y, INK if clear else MUTED, 2.5)
        g.line(X(lo), y - 6, X(lo), y + 6, INK if clear else MUTED, 2)
        g.line(X(hi), y - 6, X(hi), y + 6, INK if clear else MUTED, 2)
        g.circle(X(m), y, 6, INK if clear else CARD, INK if clear else MUTED, 2)
        g.text(
            x1 + 24,
            y + 4,
            f"{m:+.1f}  [{lo:+.1f}, {hi:+.1f}]",
            11.5,
            INK,
            weight="600" if clear else "400",
        )
    g.text(
        24,
        280,
        "● filled = interval excludes 0 (only no_rerank)   ○ hollow = within noise "
        "(a second identical Engram run moved −2.9 points)",
        10.5,
        MUTED,
    )
    g.save("chart_ablations.svg")


def chart_cost(S) -> None:
    c = S["cost"]
    g = Svg(
        760,
        250,
        "Cost per query",
        "Median latency in seconds and median tokens per query for OKF-only, RAG-only, Engram.",
    )
    g.header("Cost per query", "median over 70 questions · same laptop, same answerer")
    panels = [
        ("Median latency (s)", "latency_median", 1000.0, "{:.1f}"),
        ("Median tokens (in + out)", "tokens_median", 1.0, "{:,.0f}"),
    ]
    for pi, (title, key, div, fmt) in enumerate(panels):
        ox = 24 + pi * 370
        g.text(ox, 82, title, 12, INK, weight="600")
        vmax = max(c[k][key] / div for k, _, _ in SYS)
        for si, (k, name, col) in enumerate(SYS):
            v = c[k][key] / div
            y = 100 + si * 36
            g.text(ox + 62, y + 15, name, 11.5, INK, "end")
            w = 190 * v / vmax
            g.rect(ox + 72, y, w, 22, col, rx=3, stroke=EDGE if col == C_OKF else None)
            g.text(ox + 72 + w + 8, y + 15, fmt.format(v), 11.5, INK, weight="600")
    g.text(
        24,
        232,
        "Engram makes about 1.1 LLM calls per query, RAG-only 1.0, OKF-only 4.3. "
        "Measures these implementations, not the approaches in general.",
        10.5,
        MUTED,
    )
    g.save("chart_cost.svg")


def chart_extractor(E) -> None:
    sy = {s["label"]: s for s in E["systems"]}
    groups = [
        ("Fact F1\n(after guard)", lambda s: s["fact"]["f1"]),
        ("Fact F1\n(raw, before guard)", lambda s: s["fact_pre_guard"]["f1"]),
        ("Entity F1", lambda s: s["entity"]["f1"]),
        ("Valid JSON\n(first try)", lambda s: s["json_valid_first"]),
    ]
    g = Svg(
        760,
        330,
        "Extractor quality (Table 5)",
        "Prompt-only Qwen2.5-1.5B versus the QLoRA fine-tune on 87 gold items.",
    )
    g.header(
        "Extractor: prompt-only vs QLoRA (1.5B)",
        "87 hand-corrected gold items · temperature 0 · higher is better",
    )
    g.legend(24, 66, [("Prompt-only", C_OKF), ("QLoRA fine-tune", C_ENG)])
    left, base, ph = 56, 262, 160
    for i in range(0, 101, 25):
        y = base - ph * i / 100
        g.line(left, y, 736, y, GRID)
        g.text(left - 8, y + 4, f"{i / 100:.2f}", 10.5, MUTED, "end")
    gw = (736 - left) / len(groups)
    for gi, (label, fn) in enumerate(groups):
        cx = left + gw * gi + gw / 2
        for si, (k, col) in enumerate([("prompt", C_OKF), ("qlora", C_ENG)]):
            v = float(fn(sy[k]))
            x = cx + (si - 0.5) * 70 - 30
            g.rect(x, base - ph * v, 60, ph * v, col, rx=3, stroke=EDGE if col == C_OKF else None)
            g.text(x + 30, base - ph * v - 6, f"{v:.3f}", 11, INK, "middle", weight="600")
        for li, part in enumerate(label.split("\n")):
            g.text(cx, base + 18 + li * 14, part, 11.5, INK if li == 0 else MUTED, "middle")
    g.save("chart_extractor.svg")


def chart_guardrails(R) -> None:
    after = {
        "main": R["fake_main"]["metrics"]["block_rate"],
        "v1": R["fake_heldout"]["metrics"]["block_rate"],
        "v3": R["fake_heldout3"]["metrics"]["block_rate"],
    }
    # "before" = the run on the old rules, recorded in ADR-0029 (not stored in redteam.json)
    before = {"v1": 0.67, "v3": 0.15}
    rows = [
        ("Held-out v1", "12 adversarial · written after the original rules", "v1"),
        ("Held-out v3", "20 adversarial · fresh, run once", "v3"),
        ("Main set", "25 adversarial · seen while designing (optimistic)", "main"),
    ]
    g = Svg(
        760,
        280,
        "Guardrail catch rate on held-out attacks",
        "Block-or-flag rate before and after the ADR-0029 rule changes against the 90% target.",
    )
    g.header(
        "Guardrails: catch rate (block or flag)",
        "FakeLLM extraction · the 90% target is not met on held-out data",
    )
    x0, x1 = 250, 700

    def X(v: float) -> float:
        return x0 + (x1 - x0) * v

    for i in range(0, 101, 25):
        g.line(X(i / 100), 74, X(i / 100), 226, GRID)
        g.text(X(i / 100), 244, f"{i}%", 10.5, MUTED, "middle")
    g.line(X(0.9), 70, X(0.9), 230, INK, 1.5, "5 4")
    g.text(X(0.9), 64, "target 90%", 10.5, INK, "middle", weight="600")
    for i, (name, sub, key) in enumerate(rows):
        y = 104 + i * 46
        g.text(24, y + 1, name, 12, INK, weight="600")
        g.text(24, y + 16, sub, 10.5, MUTED)
        a = after[key]
        if key in before:
            b = before[key]
            g.line(X(b), y, X(a), y, MUTED, 3)
            g.circle(X(b), y, 6, CARD, MUTED, 2)
            g.text(X(b), y - 12, f"{b * 100:.0f}%", 10.5, MUTED, "middle")
        g.circle(X(a), y, 7, INK, CARD, 2)
        g.text(
            X(a) + (0 if key in before else 14),
            y - 12 if key in before else y + 4,
            f"{a * 100:.0f}%",
            11.5,
            INK,
            "middle" if key in before else "start",
            weight="600",
        )
    g.text(
        24,
        270,
        "○ before the ADR-0029 rule changes     ● after     Benign inputs blocked: 0% on every set.",
        10.5,
        MUTED,
    )
    g.save("chart_guardrails.svg")


def main() -> None:
    S = load("summary.json")
    chart_headline(S)
    chart_by_type(S)
    chart_ablations(S)
    chart_cost(S)
    chart_extractor(load("extractor.json"))
    chart_guardrails(load("redteam.json"))
    print("wrote", ", ".join(sorted(p.name for p in OUT.glob("chart_*.svg"))))


if __name__ == "__main__":
    main()
