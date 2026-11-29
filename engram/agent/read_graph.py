"""Read pipeline: guard -> route -> seed -> expand -> rerank -> sufficiency (retry once) ->
answer -> validate citations / abstain.

Spec: docs/16. A LangGraph ``StateGraph`` whose nodes are thin wrappers over methods of
:class:`ReadPipeline`. Every node appends a ``TraceEvent`` (feeds the "why" panel). Any LLM
failure degrades instead of crashing (docs/16 §8): router/sufficiency fall back to rules and the
answer becomes a template listing the top evidence with citations (``meter.degraded=True``).
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from datetime import datetime
from typing import Any

from langgraph.graph import END, START, StateGraph

from engram.agent.state import ReadState
from engram.config import Settings
from engram.errors import LMUnavailable
from engram.extract import prompts
from engram.extract.lmstudio import LLM, LLMResponse, count_tokens
from engram.graph.schema import EdgeType, utcnow
from engram.graph.store import Store
from engram.guardrails import injection, pii
from engram.guardrails.injection import indexable
from engram.models import (
    AblationFlags,
    AskResult,
    Candidate,
    Citation,
    EvidenceItem,
    Meter,
    QueryPlan,
    Seed,
    SubgraphView,
    TraceEvent,
)
from engram.retrieve import graph_walk as gw
from engram.retrieve import router
from engram.retrieve.corpus import RETRIEVABLE, Doc, fact_docs, render_fact_evidence
from engram.retrieve.fusion import normalize
from engram.retrieve.indexes import Indexes
from engram.retrieve.rerank import Reranker, blend, pack, rerank

LOG = logging.getLogger("engram.read")

CITE_RE = re.compile(r"\[((?:ep|fa)_[0-9a-f]{16})\]")
_EV_PREFIX = re.compile(r"^\[ep_[0-9a-f]{16}\]\s*")
IDK_RE = re.compile(r"\bi (?:don'?t|do not) know\b", re.I)
_MENTION_RE = re.compile(
    r"\+91[\s-]?[\d•]{5}[\s-]?[\d•]{3,5}|[\w.-]+@[a-z]+|\b[A-Z][a-z]+(?: [A-Z][a-z]+)*\b"
)
_Q_STOP = {
    "What",
    "Who",
    "Which",
    "When",
    "Where",
    "How",
    "Why",
    "Is",
    "Are",
    "Did",
    "Does",
    "Do",
    "Can",
    "Could",
    "Should",
    "Would",
    "Has",
    "Have",
    "Tell",
    "List",
    "Using",
    "The",
    "A",
    "An",
    "I",
    "My",
    "And",
    "Or",
    "Was",
    "Were",
}


def _keep_citations(sentence: str, ok: set[str]) -> str:
    def sub(m: re.Match[str]) -> str:
        return m.group(0) if m.group(1) in ok else ""

    return CITE_RE.sub(sub, sentence).strip()


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\[])", text.strip()) if s.strip()]


class ReadPipeline:
    def __init__(
        self,
        store: Store,
        settings: Settings,
        llm: LLM,
        indexes: Indexes,
        reranker: Reranker,
        embedder: object | None = None,
    ) -> None:
        self.store = store
        self.settings = settings
        self.llm = llm
        self.indexes = indexes
        self.reranker = reranker
        self.embedder = embedder
        self.graph = self._build()

    # ================================================================== wiring
    def _build(self) -> Any:
        g: Any = StateGraph(ReadState)
        for name in (
            "guard_in",
            "route",
            "seed",
            "expand",
            "rank",
            "sufficiency",
            "rewrite",
            "answer",
            "validate_citations",
            "abstain",
            "finish",
        ):
            g.add_node(name, getattr(self, f"n_{name}"))
        g.add_edge(START, "guard_in")
        g.add_conditional_edges(
            "guard_in",
            lambda s: "abstain" if s.get("abstained") else "route",
            {"abstain": "abstain", "route": "route"},
        )
        g.add_edge("route", "seed")
        g.add_edge("seed", "expand")
        g.add_edge("expand", "rank")
        g.add_edge("rank", "sufficiency")
        g.add_conditional_edges(
            "sufficiency",
            self._after_sufficiency,
            {"answer": "answer", "rewrite": "rewrite", "abstain": "abstain"},
        )
        g.add_edge("rewrite", "seed")
        g.add_edge("answer", "validate_citations")
        g.add_conditional_edges(
            "validate_citations",
            lambda s: "abstain" if s.get("abstained") else "finish",
            {"abstain": "abstain", "finish": "finish"},
        )
        g.add_edge("abstain", "finish")
        g.add_edge("finish", END)
        return g.compile()

    def _after_sufficiency(self, s: ReadState) -> str:
        if s.get("sufficient"):
            return "answer"
        return "rewrite" if s.get("retries", 0) == 0 else "abstain"

    def run(
        self,
        ns: str,
        question: str,
        *,
        as_of: datetime | None,
        mode: str,
        ablate: AblationFlags | None,
        max_evidence_tokens: int,
        tx_as_of: datetime | None = None,
    ) -> AskResult:
        t0 = time.perf_counter()
        state: ReadState = {
            "ns": ns,
            "question": question,
            "query": question,
            "as_of": as_of or utcnow(),
            "tx_as_of": tx_as_of,
            "mode": mode,
            "ablate": ablate or AblationFlags(),
            "retries": 0,
            "trace": [],
            "meter": Meter(),
            "warnings": [],
            "seeds": [],
            "candidates": [],
            "evidence": [],
            "citations": [],
            "degraded": False,
        }
        self._budget = max_evidence_tokens
        out = self.graph.invoke(state, {"recursion_limit": 40})
        meter: Meter = out["meter"]
        meter.latency_ms = int((time.perf_counter() - t0) * 1000)
        meter.degraded = bool(out.get("degraded"))
        res = AskResult(
            ask_id="ask_" + uuid.uuid4().hex[:16],
            answer=out.get("answer", "I don't know."),
            abstained=bool(out.get("abstained")),
            abstain_reason=out.get("abstain_reason"),
            citations=out.get("citations", []),
            subgraph=self._subgraph(ns, out),
            plan=out.get("plan") or QueryPlan(),
            meter=meter,
            evidence=out.get("evidence", []),
            warnings=out.get("warnings", []),
        )
        q_red = pii.redact(question, owner="user", hmac_key=self.settings.engram_id_hmac_key).text
        self.store.save_ask(
            ns,
            res.ask_id,
            q_red,
            {
                "plan": res.plan.model_dump(mode="json"),
                "trace": [t.model_dump(mode="json") for t in out.get("trace", [])],
                "evidence": [e.model_dump(mode="json") for e in res.evidence],
                "citations": [c.model_dump(mode="json") for c in res.citations],
                "abstained": res.abstained,
                "abstain_reason": res.abstain_reason,
                "seeds": [x.model_dump(mode="json") for x in out.get("seeds", [])],
                "candidates": [c.model_dump(mode="json") for c in out.get("candidates", [])[:40]],
            },
        )
        return res

    # ================================================================== helpers
    def _trace(self, s: ReadState, stage: str, t0: float, **details: Any) -> list[TraceEvent]:
        ms = int((time.perf_counter() - t0) * 1000)
        s["meter"].stages[stage] = s["meter"].stages.get(stage, 0) + ms
        return [*s.get("trace", []), TraceEvent(stage=stage, ms=ms, details=details)]

    def _llm(
        self, s: ReadState, messages: list[dict[str, str]], task: str, max_tokens: int
    ) -> LLMResponse:
        resp = self.llm.chat(
            messages,
            task=task,
            model=self.settings.answer_model,
            max_tokens=max_tokens,
            temperature=0.0,
            stop=["\n\nQuestion:"] if task == "answer" else None,
        )
        m = s["meter"]
        m.tokens_in += resp.tokens_in
        m.tokens_out += resp.tokens_out
        m.llm_calls += 1
        return resp

    # ================================================================== nodes
    def n_guard_in(self, s: ReadState) -> dict[str, Any]:
        t0 = time.perf_counter()
        sc = injection.question_is_injection(s["question"], self.settings.injection_threshold)
        if sc.score >= self.settings.injection_threshold:
            return {
                "abstained": True,
                "abstain_reason": "guardrail",
                "answer": "I can't help with that request.",
                "trace": self._trace(s, "guard_in", t0, blocked=True, reasons=sc.reasons),
            }
        return {"trace": self._trace(s, "guard_in", t0, blocked=False)}

    def n_route(self, s: ReadState) -> dict[str, Any]:
        t0 = time.perf_counter()
        plan = router.route_rules(s["question"], s["as_of"])
        if plan.as_of is None:
            plan.as_of = s["as_of"]
        if router.is_ambiguous(plan) and self.settings.router_llm:
            try:
                r = self._llm(
                    s,
                    [{"role": "user", "content": prompts.ROUTER.format(question=s["question"])}],
                    "router",
                    40,
                )
                plan = router.parse_llm_plan(r.text, plan)
            except LMUnavailable:
                s["warnings"].append("router LLM unavailable; rules only")
        mode = s.get("mode", "auto")
        if mode in ("graph", "rag", "both"):
            plan.mode = mode  # type: ignore[assignment]
        if s["ablate"].no_graph:
            plan.mode = "rag"
        return {
            "plan": plan,
            "as_of": plan.as_of or s["as_of"],
            "trace": self._trace(s, "route", t0, **plan.model_dump(mode="json")),
        }

    def _mentions(self, s: ReadState) -> list[str]:
        q = s["query"]
        out = [m for m in _MENTION_RE.findall(q) if m not in _Q_STOP]
        if self.settings.query_entities_llm:
            try:
                r = self._llm(
                    s,
                    [{"role": "user", "content": prompts.QUERY_ENTITIES.format(question=q)}],
                    "query_entities",
                    64,
                )
                data = json.loads(re.search(r"\{.*\}", r.text, re.S).group(0))  # type: ignore[union-attr]
                out += [str(x) for x in data.get("entities", [])][:6]
            except (LMUnavailable, AttributeError, json.JSONDecodeError):
                pass
        return list(dict.fromkeys(out))

    def n_seed(self, s: ReadState) -> dict[str, Any]:
        t0 = time.perf_counter()
        ns, plan = s["ns"], s["plan"]
        seeds: list[Seed] = []
        mentions = self._mentions(s)
        if plan.mode in ("graph", "both"):
            cfg = gw.LinkConfig(self.settings.link_fuzzy_min, self.settings.link_embed_min)
            seeds += gw.link_entities(self.store, ns, mentions, s["query"], cfg, self.embedder)
        hits = []
        if plan.mode in ("rag", "both"):
            k = int(self.settings.bm25_top_k * (1.5 if s.get("retries") else 1))
            hits = self.indexes.hybrid(ns, s["query"], k=k)
            rrf = normalize({h.node_id: h.rrf for h in hits})
            for h in hits:
                seeds.append(Seed(node_id=h.node_id, score=rrf[h.node_id], source="rrf"))
        self._hits = {h.node_id: h for h in hits}
        return {
            "seeds": seeds,
            "mentions": mentions,
            "trace": self._trace(
                s, "seed", t0, n_seeds=len(seeds), mentions=mentions, n_rrf=len(hits)
            ),
        }

    def _fact_visible(self, attrs: dict[str, Any], s: ReadState) -> tuple[bool, bool]:
        return gw.fact_allowed(
            attrs,
            s["as_of"],
            temporal=s["plan"].temporal,
            ignore_validity=s["ablate"].no_supersession,
            tx_as_of=s.get("tx_as_of"),
        )

    def n_expand(self, s: ReadState) -> dict[str, Any]:
        t0 = time.perf_counter()
        ns, plan = s["ns"], s["plan"]
        g = self.store.graph(ns)
        cands: dict[str, Candidate] = {}
        hist: set[str] = set()
        ppr: dict[str, float] = {}
        if plan.mode in ("graph", "both"):
            view, hist = gw.filtered_view(
                g,
                s["as_of"],
                temporal=plan.temporal,
                ignore_validity=s["ablate"].no_supersession,
                tx_as_of=s.get("tx_as_of"),
            )
            pers: dict[str, float] = {}
            for sd in s.get("seeds", []):
                nid = sd.node_id
                if sd.source == "rrf" and nid.startswith("fa_") and nid in view:
                    a = g.nodes[nid]
                    for ent in (a.get("subject_id"), a.get("object_id")):
                        if ent:
                            pers[ent] = max(pers.get(ent, 0.0), sd.score)
                if nid in view:
                    pers[nid] = max(pers.get(nid, 0.0), sd.score)
            radius = 2 * plan.hops + 1
            nodes = gw.ego_nodes(view, pers.keys(), radius, self.settings.graph_max_nodes)
            ppr = (
                gw.ppr(
                    view,
                    nodes,
                    pers,
                    alpha=self.settings.ppr_alpha,
                    max_iter=self.settings.ppr_max_iter,
                    tol=self.settings.ppr_tol,
                    temporal=plan.temporal,
                )
                if nodes
                else {}
            )
            facts = sorted(
                (n for n in nodes if view.nodes[n].get("kind") == "fact"),
                key=lambda n: (-ppr.get(n, 0.0), n),
            )[: self.settings.candidate_facts]
            eps = sorted(
                (n for n in nodes if view.nodes[n].get("kind") == "episode"),
                key=lambda n: (-ppr.get(n, 0.0), n),
            )[: self.settings.candidate_episodes]
            for n in facts + eps:
                c = self._candidate(ns, n, g, s, n in hist)
                if c is not None:
                    c.ppr = ppr.get(n, 0.0)
                    cands[n] = c
        for nid, h in getattr(self, "_hits", {}).items():
            if nid in cands:
                cands[nid].rrf = h.rrf
                continue
            if nid not in g:
                continue
            keep, historical = (
                self._fact_visible(g.nodes[nid], s)
                if g.nodes[nid].get("kind") == "fact"
                else (True, False)
            )
            if not keep:
                continue
            c = self._candidate(ns, nid, g, s, historical)
            if c is not None:
                c.rrf = h.rrf
                cands[nid] = c
        out = list(cands.values())
        return {
            "candidates": out,
            "subgraph_nodes": list(ppr.keys())[:300],
            "trace": self._trace(
                s,
                "expand",
                t0,
                n_candidates=len(out),
                top_ppr=sorted(((round(v, 4), k) for k, v in ppr.items()), reverse=True)[:10],
            ),
        }

    def _candidate(
        self, ns: str, nid: str, g: Any, s: ReadState, historical: bool
    ) -> Candidate | None:
        a = g.nodes[nid]
        if a.get("kind") == "fact":
            f = self.store.get_fact(ns, nid)
            if f.status not in RETRIEVABLE or f.is_retraction:
                return None
            doc: Doc = fact_docs(self.store, ns, [f])[0]
            eps = [e for e in doc.episode_ids if e in g]
            if not eps:
                return None
            ep = g.nodes[eps[0]]
            if (
                ep.get("occurred_at")
                and ep["occurred_at"] > s["as_of"]
                and not s["ablate"].no_supersession
            ):
                return None
            text = render_fact_evidence(
                doc,
                historical=historical or f.valid_to is not None,
                speaker=ep.get("speaker"),
                occurred=ep.get("occurred_at"),
            )
            return Candidate(
                node_id=nid,
                kind="fact",
                text=text,
                episode_ids=eps,
                historical=historical,
                valid_from=f.valid_from,
                valid_to=f.valid_to,
                trust=int(f.trust),
                occurred_at=ep.get("occurred_at"),
            )
        if a.get("kind") == "episode":
            if (
                a.get("occurred_at")
                and a["occurred_at"] > s["as_of"]
                and not s["ablate"].no_supersession
            ):
                return None
            e = self.store.get_episode(ns, nid)
            body = indexable(e.text_redacted)
            if not body:
                return None
            when = e.occurred_at.date().isoformat() if e.occurred_at else ""
            text = f"({when}, {e.speaker or e.source_type.value}) {body[:600]}"
            return Candidate(
                node_id=nid,
                kind="episode",
                text=text,
                episode_ids=[nid],
                trust=int(e.trust),
                occurred_at=e.occurred_at,
            )
        return None

    def n_rank(self, s: ReadState) -> dict[str, Any]:
        t0 = time.perf_counter()
        cands = list(s.get("candidates", []))
        use_rr = not s["ablate"].no_rerank
        if use_rr and cands:
            rerank(s["query"], cands, self.reranker, self.settings.rerank_top_n)
        blend(cands, self.settings, mode=s["plan"].mode, use_rerank=use_rr)
        cands.sort(key=lambda c: (-c.score, c.node_id))
        top_k = max(s["plan"].top_k, 4)
        items = [(c.node_id, c.text, c.score) for c in cands[: top_k * 2]]
        packed = pack(items, self._budget)[:top_k]
        by_id = {c.node_id: c for c in cands}
        evidence = [
            EvidenceItem(
                ref_id=by_id[k].episode_ids[0],
                node_id=k,
                text=f"[{by_id[k].episode_ids[0]}] {text}",
                tokens=t,
                score=sc,
            )
            for k, text, sc, t in packed
        ]
        return {
            "candidates": cands,
            "evidence": evidence,
            "trace": self._trace(
                s,
                "rerank",
                t0,
                reranker=self.reranker.name,
                used_rerank=use_rr,
                n_evidence=len(evidence),
                top=[(round(c.rerank, 3), round(c.score, 3), c.node_id) for c in cands[:8]],
            ),
        }

    def n_sufficiency(self, s: ReadState) -> dict[str, Any]:
        t0 = time.perf_counter()
        ev = s.get("evidence", [])
        if not ev:
            return {
                "sufficient": False,
                "missing": "no evidence",
                "trace": self._trace(s, "sufficiency", t0, rule=False, llm=None),
            }
        cands = {c.node_id: c for c in s.get("candidates", [])}
        top_rr = max((cands[e.node_id].rerank for e in ev if e.node_id in cands), default=0.0)
        linked = {sd.node_id for sd in s.get("seeds", []) if sd.source == "entity_link"}
        covered = self._entities_in_evidence(s["ns"], ev)
        rule_ok = top_rr >= self.settings.suff_min_score and linked <= covered
        verdict, missing, used_llm = rule_ok, "", None
        needs_llm = (not rule_ok) or s["plan"].hops > 1
        if needs_llm and self.settings.sufficiency_llm and not s.get("degraded"):
            block = "\n".join(e.text for e in ev)
            try:
                r = self._llm(
                    s,
                    [
                        {
                            "role": "user",
                            "content": prompts.SUFFICIENCY.format(
                                evidence=block, question=s["question"]
                            ),
                        }
                    ],
                    "sufficiency",
                    40,
                )
                m = re.search(r"\{.*\}", r.text, re.S)
                data = json.loads(m.group(0)) if m else {}
                verdict = bool(data.get("sufficient", rule_ok))
                missing = str(data.get("missing", ""))[:120]
                used_llm = verdict
            except (LMUnavailable, json.JSONDecodeError):
                s["warnings"].append("sufficiency LLM unavailable; rule gate only")
                verdict = bool(ev)  # degraded: answer from what we have
        return {
            "sufficient": verdict,
            "missing": missing,
            "trace": self._trace(
                s,
                "sufficiency",
                t0,
                rule=rule_ok,
                llm=used_llm,
                top_rerank=round(top_rr, 3),
                uncovered=sorted(linked - covered),
            ),
        }

    def _entities_in_evidence(self, ns: str, ev: list[EvidenceItem]) -> set[str]:
        out: set[str] = set()
        g = self.store.graph(ns)
        for e in ev:
            a = g.nodes.get(e.node_id, {})
            if a.get("kind") == "fact":
                out.update(x for x in (a.get("subject_id"), a.get("object_id")) if x)
            elif a.get("kind") == "episode":
                out.update(
                    d
                    for _, d, k in g.out_edges(e.node_id, keys=True)
                    if g.edges[e.node_id, d, k].get("type") == EdgeType.MENTIONS.value
                )
        return out

    def n_rewrite(self, s: ReadState) -> dict[str, Any]:
        t0 = time.perf_counter()
        q = s["question"]
        try:
            r = self._llm(
                s,
                [
                    {
                        "role": "user",
                        "content": prompts.REWRITE.format(
                            question=s["question"], missing=s.get("missing") or "details"
                        ),
                    }
                ],
                "rewrite",
                60,
            )
            q = r.text.strip().splitlines()[0][:300] if r.text.strip() else q
        except LMUnavailable:
            s["warnings"].append("rewrite LLM unavailable; widened plan only")
        plan = s["plan"].model_copy()
        plan.hops = min(2, plan.hops + 1)
        plan.top_k = int(plan.top_k * 1.5)
        if not s["ablate"].no_graph:
            plan.mode = "both"
        s["meter"].retries += 1
        return {
            "query": q,
            "plan": plan,
            "retries": s.get("retries", 0) + 1,
            "trace": self._trace(s, "rewrite", t0, query=q, hops=plan.hops),
        }

    def n_answer(self, s: ReadState) -> dict[str, Any]:
        t0 = time.perf_counter()
        ev = s["evidence"]
        block = "\n".join(e.text for e in ev)
        try:
            r = self._llm(
                s,
                prompts.answer_messages(s["question"], block, s["as_of"]),
                "answer",
                self.settings.answer_max_tokens,
            )
            answer, degraded = r.text.strip(), False
        except LMUnavailable:
            lines = [f"- {_EV_PREFIX.sub('', e.text)} [{e.ref_id}]" for e in ev[:3]]
            answer = "LM unavailable — showing the most relevant memories:\n" + "\n".join(lines)
            degraded = True
        return {
            "answer": answer,
            "degraded": degraded or s.get("degraded", False),
            "trace": self._trace(s, "answer", t0, degraded=degraded, tokens=count_tokens(answer)),
        }

    def n_validate_citations(self, s: ReadState) -> dict[str, Any]:
        """Every cited id must exist in this namespace *and* be in the evidence (docs/16 §7)."""
        t0 = time.perf_counter()
        ns, ans = s["ns"], s.get("answer", "")
        ev = s.get("evidence", [])
        allowed_eps = {e.ref_id for e in ev}
        ev_fact_eps = {e.node_id: e.ref_id for e in ev if e.node_id.startswith("fa_")}
        if IDK_RE.search(ans) and not CITE_RE.search(ans):
            return {
                "abstained": True,
                "abstain_reason": "insufficient_evidence",
                "answer": "I don't know.",
                "trace": self._trace(s, "validate_citations", t0, idk=True),
            }
        valid: dict[str, set[str]] = {}
        invalid: list[str] = []
        kept_sentences: list[str] = []
        strict_fail = False
        for sent in _sentences(ans) or [ans]:
            ids = CITE_RE.findall(sent)
            ok_here = []
            for cid in ids:
                ep = ev_fact_eps.get(cid) if cid.startswith("fa_") else cid
                if ep and ep in allowed_eps and self.store.has_episode(ns, ep):
                    ok_here.append(cid)
                    valid.setdefault(ep, set())
                    if cid.startswith("fa_"):
                        valid[ep].add(cid)
                else:
                    invalid.append(cid)
            if ids and not ok_here:
                strict_fail = True
                continue
            kept_sentences.append(_keep_citations(sent, set(ok_here)))
        warnings = list(s.get("warnings", []))
        if not valid:
            return {
                "abstained": True,
                "abstain_reason": "invalid_citation",
                "answer": "I don't know.",
                "trace": self._trace(s, "validate_citations", t0, valid=0, invalid=invalid),
            }
        if strict_fail and self.settings.strict_citations:
            return {
                "abstained": True,
                "abstain_reason": "invalid_citation",
                "answer": "I don't know.",
                "trace": self._trace(s, "validate_citations", t0, strict=True, invalid=invalid),
            }
        if invalid:
            warnings.append(f"removed {len(invalid)} citation(s) not present in the evidence")
        answer = " ".join(kept_sentences).strip() if invalid or strict_fail else ans
        if pii.contains_raw_pii(answer):
            answer = pii.redact(
                answer, owner="user", hmac_key=self.settings.engram_id_hmac_key
            ).text
            warnings.append("answer PII redacted by output guard")
        # facts cited implicitly through their source episode
        for e in ev:
            if e.ref_id in valid and e.node_id.startswith("fa_"):
                valid[e.ref_id].add(e.node_id)
        citations = []
        for ep_id in valid:
            ep = self.store.get_episode(ns, ep_id)
            snippet = indexable(ep.text_redacted)[: self.settings.snippet_chars]
            citations.append(
                Citation(
                    episode_id=ep_id,
                    fact_ids=sorted(valid[ep_id]),
                    snippet=snippet,
                    occurred_at=ep.occurred_at,
                )
            )
        citations.sort(key=lambda c: (c.occurred_at, c.episode_id))
        return {
            "answer": answer,
            "citations": citations,
            "abstained": False,
            "warnings": warnings,
            "trace": self._trace(
                s, "validate_citations", t0, valid=len(citations), invalid=invalid
            ),
        }

    def n_abstain(self, s: ReadState) -> dict[str, Any]:
        reason = s.get("abstain_reason") or "insufficient_evidence"
        answer = s.get("answer") if reason == "guardrail" else "I don't know."
        return {"abstained": True, "abstain_reason": reason, "answer": answer, "citations": []}

    def n_finish(self, s: ReadState) -> dict[str, Any]:
        return {}

    # ================================================================== subgraph
    def _subgraph(self, ns: str, out: dict[str, Any]) -> SubgraphView:
        """seeds + cited facts + their entities + their episodes + SUPERSEDES neighbours."""
        g = self.store.graph(ns)
        seeds = [sd.node_id for sd in out.get("seeds", []) if sd.node_id in g]
        nodes: set[str] = set(seeds)
        for c in out.get("citations", []):
            nodes.add(c.episode_id)
            for fid in c.fact_ids:
                if fid not in g:
                    continue
                nodes.add(fid)
                a = g.nodes[fid]
                nodes.update(x for x in (a.get("subject_id"), a.get("object_id")) if x and x in g)
                for u, v, d in list(g.in_edges(fid, data=True)) + list(g.out_edges(fid, data=True)):
                    if d.get("type") == EdgeType.SUPERSEDES.value:
                        nodes.update((u, v))
        edges = sorted(k for u, v, k in g.edges(keys=True) if u in nodes and v in nodes)
        return SubgraphView(node_ids=sorted(nodes), edge_ids=edges, seed_ids=sorted(set(seeds)))
