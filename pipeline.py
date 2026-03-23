"""
pipeline.py
Text-input pipeline with:
- exact + semantic memory reuse
- priority routing (skip LLM when source evidence is decisive)
- batch LLM verification
- prompt compression
- metrics hooks
"""

import json
import os
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from multiprocessing import cpu_count
from urllib.parse import urlparse

from content_summary import summarize_content
from database import find_claim_memory, upsert_claim_memory
from input_handler import chunk_long_text
from llm import ask, compress_text_block, parse_json
from metrics import incr, set_value, timed
from search import multi_search
from source_classifier import (
    blend_verdict_with_explanation,
    classify_evidence,
    estimate_ai_probability,
    route_without_llm,
    should_stop_early,
)

MAX_WORKERS = int(os.getenv("PIPELINE_MAX_WORKERS", "4"))
MEMORY_MIN_SIM = float(os.getenv("CLAIM_MEMORY_MIN_SIM", "0.84"))
BATCH_VERIFY_SIZE = int(os.getenv("LLM_BATCH_VERIFY_SIZE", "4"))
PRIORITY_ROUTE_MIN_CONF = float(os.getenv("PRIORITY_ROUTE_MIN_CONF", "0.82"))
DUPLICATE_CLAIM_SIM = float(os.getenv("CLAIM_DEDUP_SIM", "0.90"))
MAX_PIPELINE_WORKERS = int(os.getenv("PIPELINE_MAX_DYNAMIC_WORKERS", "8"))

VERDICTS = {"true", "false", "partially_true", "unverifiable"}
WEIGHTS = {"true": 1.0, "partially_true": 0.5, "false": 0.0, "unverifiable": None}


def _safe_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def _normalize_claim_text(text: str) -> str:
    text = (text or "").strip().lower()
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _dedupe_claims(claims: list[str], min_similarity: float = DUPLICATE_CLAIM_SIM) -> list[str]:
    out: list[str] = []
    normed: list[str] = []
    for claim in claims:
        c = re.sub(r"\s+", " ", (claim or "")).strip()
        if len(c) < 10:
            continue
        cn = _normalize_claim_text(c)
        if not cn:
            continue
        dup = False
        for prev in normed:
            if prev == cn:
                dup = True
                break
            # lightweight semantic dedupe
            overlap = len(set(prev.split()) & set(cn.split()))
            short = max(1, min(len(prev.split()), len(cn.split())))
            if short and (overlap / short) >= min_similarity:
                dup = True
                break
        if not dup:
            out.append(c)
            normed.append(cn)
    return out


def _adaptive_profile(claims: list[str]) -> dict:
    total = len(claims)
    avg_len = int(sum(len(c) for c in claims) / max(1, total))
    cores = max(2, int(cpu_count() or 2))

    if total <= 3:
        workers = min(MAX_PIPELINE_WORKERS, max(2, cores // 2))
        batch = 2
        max_queries = 2
    elif total <= 8:
        workers = min(MAX_PIPELINE_WORKERS, max(3, cores))
        batch = max(3, BATCH_VERIFY_SIZE)
        max_queries = 2
    else:
        workers = min(MAX_PIPELINE_WORKERS, max(4, cores + 1))
        batch = max(4, BATCH_VERIFY_SIZE + 1)
        max_queries = 1

    # Short claims need richer search queries, longer claims are already specific
    if avg_len < 80:
        max_queries = min(3, max_queries + 1)

    return {
        "workers": max(1, min(workers, MAX_WORKERS if MAX_WORKERS > 0 else workers)),
        "batch_size": max(1, batch),
        "max_queries": max(1, max_queries),
        "max_per_query": 3 if total <= 6 else 2,
        "route_min_conf": PRIORITY_ROUTE_MIN_CONF if total <= 6 else max(0.76, PRIORITY_ROUTE_MIN_CONF - 0.04),
        "evidence_limit": 5 if total <= 6 else 4,
        "prompt_evidence_items": 3 if total <= 6 else 2,
    }


def _extract_query_entities(claim: str) -> list[str]:
    # Simple query intelligence without extra dependencies.
    entities = re.findall(r"\b[A-Z][a-zA-Z]{2,}\b", claim or "")
    years = re.findall(r"\b(?:19|20)\d{2}\b", claim or "")
    parts = []
    if entities:
        parts.append(" ".join(dict.fromkeys(entities[:3])))
    if years:
        parts.append(" ".join(years[:2]))
    return parts


def _claim_group_key(claim: str) -> str:
    words = [w for w in _normalize_claim_text(claim).split() if len(w) > 3]
    if not words:
        return "misc"
    return " ".join(words[:2])


def _filter_evidence(evidence: list[dict], limit: int = 5) -> list[dict]:
    if not evidence:
        return []
    ranked = classify_evidence(evidence)
    seen_url = set()
    seen_sig = set()
    kept = []
    for e in ranked:
        url = (e.get("url") or "").strip()
        domain = ""
        if url:
            try:
                domain = urlparse(url).netloc.lower().replace("www.", "")
            except Exception:
                domain = ""
        snippet = _normalize_claim_text(str(e.get("snippet", "")))[:80]
        title = _normalize_claim_text(str(e.get("title", "")))[:60]
        sig = f"{domain}|{title}|{snippet}"
        if url and url in seen_url:
            continue
        if sig in seen_sig:
            continue
        # filter weakest noise unless we have too little evidence
        if e.get("tier") == "untrusted" and float(e.get("source_confidence", 0.0)) < 0.18 and len(kept) >= 2:
            continue
        kept.append(e)
        if url:
            seen_url.add(url)
        seen_sig.add(sig)
        if len(kept) >= limit:
            break
    return kept


def _compress_claim_for_prompt(claim: str, max_chars: int = 220) -> str:
    claim = re.sub(r"\s+", " ", (claim or "")).strip()
    return compress_text_block(claim, max_chars=max_chars)


def _compress_evidence_for_prompt(evidence: list[dict], max_items: int = 3, max_chars: int = 140) -> str:
    parts = []
    for i, e in enumerate(evidence[:max_items], start=1):
        title = compress_text_block(str(e.get("title", "")), max_chars=70)
        snippet = compress_text_block(str(e.get("snippet", "")), max_chars=max_chars)
        rank = e.get("rank_score")
        tier = e.get("tier", "unknown")
        rank_str = f" r={rank}" if rank is not None else ""
        parts.append(f"{i})[{tier}] {title}: {snippet}{rank_str}")
    return " | ".join(parts) if parts else "no evidence"


def extract_claims(text: str) -> list[str]:
    with timed("pipeline_extract"):
        chunks = chunk_long_text(text, max_chars=1500)
        all_claims = []
        seen = set()

        for chunk in chunks:
            chunk_prompt_text = compress_text_block(chunk, max_chars=1450)
            prompt = (
                "List every factual claim from this text as a JSON array of strings. "
                "Only objective verifiable facts. No opinions. JSON only. "
                f"Text: {chunk_prompt_text} "
                'Output: ["claim1","claim2"]'
            )
            raw = ask(prompt, max_tokens=520)
            parsed = parse_json(raw)
            if isinstance(parsed, list):
                for c in parsed:
                    c = str(c).strip()
                    norm = _normalize_claim_text(c)
                    if c and norm and norm not in seen and len(c) > 10:
                        seen.add(norm)
                        all_claims.append(c)

        if not all_claims:
            sentences = [s.strip() for s in text.split(".") if len(s.strip()) > 20]
            all_claims = list(dict.fromkeys(sentences))

        all_claims = _dedupe_claims(all_claims)

    incr("claims_extracted", len(all_claims))
    return all_claims


def generate_queries(claim: str) -> list[str]:
    stopwords = {
        "the",
        "a",
        "an",
        "is",
        "are",
        "was",
        "were",
        "in",
        "on",
        "at",
        "to",
        "of",
        "and",
        "or",
        "that",
        "this",
        "it",
        "its",
        "with",
        "by",
        "for",
        "has",
        "have",
        "had",
        "be",
        "been",
        "will",
        "would",
        "can",
        "could",
    }
    words = [w for w in claim.lower().split() if w.isalpha() and w not in stopwords and len(w) > 2][:8]
    if not words:
        words = [w for w in claim.lower().split()[:8] if len(w) > 2]

    base = " ".join(words).strip()
    entities = _extract_query_entities(claim)
    queries = [base] if base else []
    for ent in entities:
        if ent:
            queries.append(f'"{ent}" {base}'.strip())
    if base:
        queries.append(f"{base} site:reuters.com OR site:bbc.com OR site:who.int")

    # Remove blanks/duplicates while preserving order.
    out = []
    seen = set()
    for q in queries:
        qn = re.sub(r"\s+", " ", q).strip()
        if qn and qn not in seen:
            seen.add(qn)
            out.append(qn)
    return out[:3] if out else [claim[:80]]


def search_with_early_stop(
    queries: list[str],
    max_per_query: int = 3,
    max_queries: int = 2,
    evidence_limit: int = 5,
    progress_cb=None,
) -> list[dict]:
    seen, all_ev = set(), []
    for q in queries[: max(1, max_queries)]:
        if progress_cb:
            progress_cb(f"search query: {q[:50]}...")
        with timed("search_round"):
            results = multi_search([q], max_per_query=max_per_query)
        for r in classify_evidence(results):
            url = r.get("url", "")
            if url and url not in seen:
                seen.add(url)
                all_ev.append(r)

        all_ev = _filter_evidence(all_ev, limit=evidence_limit)
        if should_stop_early(all_ev):
            if progress_cb:
                progress_cb("trusted source found; stopping early")
            break

    incr("search_queries", 1)
    incr("evidence_items", len(all_ev))
    return all_ev


def _build_blended_result(llm_verdict: str, llm_conf: float, reasoning: str, evidence: list[dict]) -> dict:
    blended = blend_verdict_with_explanation(llm_verdict, llm_conf, evidence)
    note = blended.get("note", "")
    reason = reasoning.strip()
    if note:
        reason = (reason + f" [{note}]").strip()

    return {
        "verdict": blended["verdict"],
        "confidence": blended["confidence"],
        "ai_probability": blended.get("ai_probability", 0.0),
        "reasoning": reason,
        "confidence_explanation": blended["explanation"],
        "memory_type": None,
        "memory_similarity": None,
    }


def _verify_single_llm(claim: str, evidence: list[dict]) -> dict:
    claim_comp = _compress_claim_for_prompt(claim)
    evidence_comp = _compress_evidence_for_prompt(evidence)

    prompt = (
        f'Claim: "{claim_comp}"\n'
        f"Evidence: {evidence_comp}\n"
        "Return strict JSON only with keys verdict, confidence, reasoning. "
        "verdict must be one of true,false,partially_true,unverifiable."
    )

    raw = ask(prompt, max_tokens=150)
    parsed = parse_json(raw)

    if isinstance(parsed, dict):
        llm_verdict = str(parsed.get("verdict", "unverifiable")).lower()
        llm_verdict = llm_verdict if llm_verdict in VERDICTS else "unverifiable"
        llm_conf = max(0.0, min(1.0, _safe_float(parsed.get("confidence", 0.5), 0.5)))
        reasoning = str(parsed.get("reasoning", "")).strip()
        return _build_blended_result(llm_verdict, llm_conf, reasoning, evidence)

    fallback = _build_blended_result("unverifiable", 0.0, "LLM timeout or parse error.", evidence)
    return fallback


def verify_claim(claim: str, evidence: list[dict]) -> dict:
    """Backward-compatible single-claim verifier used by CLI scripts."""
    return _verify_single_llm(claim, classify_evidence(evidence or []))


def _verify_batch_llm(batch_items: list[dict], evidence_items: int = 3, group_context: str = "") -> dict[int, dict]:
    if not batch_items:
        return {}

    payload = []
    evidence_map = {}
    for item in batch_items:
        idx = int(item["idx"])
        payload.append(
            {
                "i": idx,
                "c": _compress_claim_for_prompt(item["claim_text"]),
                "e": _compress_evidence_for_prompt(item.get("evidence") or [], max_items=evidence_items),
            }
        )
        evidence_map[idx] = item.get("evidence") or []

    ctx = f"Topic hint: {compress_text_block(group_context, max_chars=100)}. " if group_context else ""
    prompt = (
        f"{ctx}Verify each item independently. "
        "Respond as JSON array only with compact keys: "
        "{i:int,v:true|false|partially_true|unverifiable,c:0..1,r:string}.\n"
        f"Input JSON: {json.dumps(payload, ensure_ascii=True)}"
    )

    incr("llm_batch_calls")
    raw = ask(prompt, max_tokens=min(900, 180 + len(batch_items) * 100))
    parsed = parse_json(raw)

    out = {}
    if isinstance(parsed, list):
        for row in parsed:
            if not isinstance(row, dict):
                continue
            idx = int(_safe_float(row.get("i", row.get("id", -1)), -1))
            if idx not in evidence_map:
                continue
            llm_verdict = str(row.get("v", row.get("verdict", "unverifiable"))).lower()
            llm_verdict = llm_verdict if llm_verdict in VERDICTS else "unverifiable"
            llm_conf = max(0.0, min(1.0, _safe_float(row.get("c", row.get("confidence", 0.5)), 0.5)))
            reasoning = str(row.get("r", row.get("reasoning", ""))).strip()
            out[idx] = _build_blended_result(llm_verdict, llm_conf, reasoning, evidence_map[idx])

    return out


def _result_from_memory(memory_hit: dict) -> tuple[list[dict], dict]:
    evidence = classify_evidence(memory_hit.get("evidence") or [])
    memory_type = memory_hit.get("memory_type", "exact")
    similarity = float(memory_hit.get("similarity", 1.0))

    conf = float(memory_hit.get("confidence", 0.0))
    semantic_penalty = 0.0
    if memory_type == "semantic":
        semantic_penalty = max(0.0, (1.0 - similarity) * 0.18)
        conf = max(0.0, round(conf - semantic_penalty, 3))

    explanation = dict(memory_hit.get("confidence_explanation") or {})
    explanation.update(
        {
            "memory_type": memory_type,
            "memory_similarity": round(similarity, 3),
            "memory_penalty": round(semantic_penalty, 3),
            "final_confidence": conf,
        }
    )

    ai_prob = explanation.get("ai_probability")
    if ai_prob is None:
        ai_prob = estimate_ai_probability(memory_hit.get("verdict", "unverifiable"), conf, evidence, explanation)
    ai_prob = float(ai_prob)
    explanation["ai_probability"] = ai_prob

    reason = str(memory_hit.get("reasoning", "")).strip()
    if memory_type == "exact":
        reason = (reason + " [memory: exact match]").strip()
    else:
        reason = (reason + f" [memory: semantic match {similarity:.0%}]").strip()

    result = {
        "verdict": memory_hit.get("verdict", "unverifiable"),
        "confidence": conf,
        "ai_probability": ai_prob,
        "reasoning": reason,
        "confidence_explanation": explanation,
        "memory_type": memory_type,
        "memory_similarity": round(similarity, 3),
    }
    return evidence, result


def _prepare_claim(args):
    idx, claim_text, total, profile = args

    memory_hit = find_claim_memory(claim_text, min_similarity=MEMORY_MIN_SIM)
    if memory_hit:
        evidence, result = _result_from_memory(memory_hit)
        evidence = _filter_evidence(evidence, limit=profile.get("evidence_limit", 5))
        incr("claim_memory_hits")
        return {
            "idx": idx,
            "claim_text": claim_text,
            "group_key": _claim_group_key(claim_text),
            "evidence": evidence,
            "result": result,
            "needs_llm": False,
        }

    queries = generate_queries(claim_text)
    evidence = search_with_early_stop(
        queries,
        max_per_query=int(profile.get("max_per_query", 3)),
        max_queries=int(profile.get("max_queries", 2)),
        evidence_limit=int(profile.get("evidence_limit", 5)),
    )

    routed = route_without_llm(
        evidence,
        min_confidence=float(profile.get("route_min_conf", PRIORITY_ROUTE_MIN_CONF)),
        min_sources=2,
    )
    if routed:
        result = {
            "verdict": routed["verdict"],
            "confidence": float(routed["confidence"]),
            "ai_probability": float(routed.get("ai_probability", 0.0)),
            "reasoning": routed.get("reasoning", "Priority route"),
            "confidence_explanation": routed.get("explanation", {}),
            "memory_type": "priority",
            "memory_similarity": 1.0,
        }
        incr("priority_routed_claims")
        upsert_claim_memory(
            claim_text=claim_text,
            verdict=result["verdict"],
            confidence=result["confidence"],
            reasoning=result["reasoning"],
            evidence=evidence,
            confidence_explanation=result.get("confidence_explanation", {}),
        )
        return {
            "idx": idx,
            "claim_text": claim_text,
            "group_key": _claim_group_key(claim_text),
            "evidence": evidence,
            "result": result,
            "needs_llm": False,
        }

    return {
        "idx": idx,
        "claim_text": claim_text,
        "group_key": _claim_group_key(claim_text),
        "evidence": evidence,
        "needs_llm": True,
    }


def _format_claim_result(row: dict, result: dict) -> dict:
    return {
        "claim_text": row["claim_text"],
        "verdict": result["verdict"],
        "confidence": result["confidence"],
        "ai_probability": result.get("ai_probability", 0.0),
        "reasoning": result["reasoning"],
        "confidence_explanation": result.get("confidence_explanation", {}),
        "memory_type": result.get("memory_type"),
        "memory_similarity": result.get("memory_similarity"),
        "evidence": row.get("evidence", []),
    }


def process_claims_parallel(claims: list[str], progress_cb=None) -> list[dict]:
    deduped_claims = _dedupe_claims(claims)
    total = len(deduped_claims)
    set_value("claims_total", total)
    results = [None] * total
    if total != len(claims):
        incr("claims_deduplicated", len(claims) - total)

    profile = _adaptive_profile(deduped_claims)
    set_value("workers_used", profile["workers"])
    set_value("batch_size_used", profile["batch_size"])
    if progress_cb:
        progress_cb(
            f"adaptive mode: workers={profile['workers']} batch={profile['batch_size']} "
            f"queries={profile['max_queries']}"
        )

    pending_by_group: dict[str, list[dict]] = defaultdict(list)
    verify_futures = {}
    done = 0

    def _dispatch_batch(group_key: str, verify_pool):
        rows = pending_by_group.get(group_key) or []
        if not rows:
            return
        batch_size = int(profile.get("batch_size", BATCH_VERIFY_SIZE))
        if len(rows) < batch_size:
            return
        batch = rows[:batch_size]
        pending_by_group[group_key] = rows[batch_size:]
        fut = verify_pool.submit(
            _verify_batch_llm,
            batch,
            int(profile.get("prompt_evidence_items", 3)),
            group_key,
        )
        verify_futures[fut] = batch
        incr("speculative_verify_dispatch")

    def _flush_remaining(verify_pool):
        for group_key, rows in list(pending_by_group.items()):
            if not rows:
                continue
            fut = verify_pool.submit(
                _verify_batch_llm,
                rows,
                int(profile.get("prompt_evidence_items", 3)),
                group_key,
            )
            verify_futures[fut] = rows
            pending_by_group[group_key] = []

    def _consume_verify_future(fut):
        nonlocal done
        batch = verify_futures.pop(fut)
        try:
            batch_out = fut.result()
        except Exception:
            batch_out = {}

        for row in batch:
            idx = row["idx"]
            claim_text = row["claim_text"]
            evidence = row.get("evidence", [])

            if idx in batch_out:
                result = batch_out[idx]
            else:
                incr("llm_batch_fallback_single")
                result = _verify_single_llm(claim_text, evidence)

            upsert_claim_memory(
                claim_text=claim_text,
                verdict=result["verdict"],
                confidence=result["confidence"],
                reasoning=result["reasoning"],
                evidence=evidence,
                confidence_explanation=result.get("confidence_explanation", {}),
            )

            results[idx] = _format_claim_result(row, result)
            done += 1
            if progress_cb:
                progress_cb(
                    f"claim {idx+1}/{total}: {result['verdict']} "
                    f"({int(float(result['confidence']) * 100)}%)"
                )

    with timed("pipeline_total"):
        with ThreadPoolExecutor(max_workers=int(profile["workers"])) as search_pool, ThreadPoolExecutor(
            max_workers=max(2, int(profile["workers"]) // 2)
        ) as verify_pool:
            args = [(i, c, total, profile) for i, c in enumerate(deduped_claims)]
            search_futures = {search_pool.submit(_prepare_claim, a): a[0] for a in args}

            for sf in as_completed(search_futures):
                row = sf.result()
                if row.get("needs_llm"):
                    gk = row.get("group_key", "misc")
                    pending_by_group[gk].append(row)
                    _dispatch_batch(gk, verify_pool)
                else:
                    idx = row["idx"]
                    results[idx] = _format_claim_result(row, row["result"])
                    done += 1
                    if progress_cb:
                        progress_cb(
                            f"claim {idx+1}/{total}: {row['result']['verdict']} "
                            f"({int(float(row['result']['confidence']) * 100)}%) [memory/priority]"
                        )

                # consume completed verification batches while searches continue
                ready = [vf for vf in list(verify_futures.keys()) if vf.done()]
                for vf in ready:
                    _consume_verify_future(vf)

            _flush_remaining(verify_pool)
            for vf in as_completed(list(verify_futures.keys())):
                _consume_verify_future(vf)

    incr("claims_verified", total)
    return [r for r in results if r]


def compute_score(results):
    scores = [r["confidence"] * WEIGHTS[r["verdict"]] for r in results if WEIGHTS.get(r["verdict"]) is not None]
    return round(sum(scores) / len(scores), 3) if scores else 0.0


def verdict_breakdown(results):
    bd = {"true": 0, "false": 0, "partially_true": 0, "unverifiable": 0}
    for r in results:
        bd[r.get("verdict", "unverifiable")] += 1
    return bd


def generate_overall_reasoning(results, score):
    if not results:
        return "No claims were verified."

    bd = verdict_breakdown(results)
    tier1 = 0
    tier2 = 0
    untrusted = 0
    mem = 0
    avg_ai = 0.0
    for r in results:
        exp = r.get("confidence_explanation") or {}
        tier1 += int(exp.get("tier1_sources", 0))
        tier2 += int(exp.get("tier2_sources", 0))
        untrusted += int(exp.get("untrusted_sources", 0))
        if r.get("memory_type") in ("exact", "semantic", "priority"):
            mem += 1
        avg_ai += float(r.get("ai_probability", exp.get("ai_probability", 0.0)))

    avg_ai = avg_ai / max(1, len(results))
    dominant = max(bd, key=bd.get)
    verdict_label = dominant.replace("_", " ")
    quality = "high" if score >= 0.75 else "moderate" if score >= 0.45 else "low"
    return (
        f"Model judged overall reliability as {quality} confidence ({score:.0%}) with '{verdict_label}' "
        f"as the dominant verdict. Evidence mix: Tier1={tier1}, Tier2={tier2}, untrusted={untrusted}. "
        f"Memory/priority reuse applied on {mem} claim(s). Mean AI probability: {avg_ai:.0%}."
    )


def generate_summary(results, score):
    bd = verdict_breakdown(results)
    total = len(results)
    parts = []
    if bd["true"]:
        parts.append(f"{bd['true']} true")
    if bd["false"]:
        parts.append(f"{bd['false']} false")
    if bd["partially_true"]:
        parts.append(f"{bd['partially_true']} partially true")
    if bd["unverifiable"]:
        parts.append(f"{bd['unverifiable']} unverifiable")

    memory_hits = sum(1 for r in results if r.get("memory_type") in ("exact", "semantic", "priority"))
    avg_ai_prob = 0.0
    if results:
        avg_ai_prob = sum(float(r.get("ai_probability", 0.0)) for r in results) / len(results)

    memory_note = f" Reused/priority route for {memory_hits} claim(s)." if memory_hits else ""
    reasoning = generate_overall_reasoning(results, score)
    return (
        f"Checked {total} claim(s) - {', '.join(parts)}. "
        f"Accuracy: {score:.0%}. Avg AI probability: {avg_ai_prob:.0%}.{memory_note} "
        f"AI reasoning: {reasoning}"
    )


def generate_content_about(text: str, input_type: str = "text") -> str:
    return summarize_content(text, input_type)
