"""
pipeline.py - Ultra-short prompts for maximum speed with llama3.2
"""
from llm    import ask, parse_json
from search import multi_search

def extract_claims(text: str) -> list[str]:
    """Fastest possible extraction - one-shot, minimal prompt."""
    # Truncate input hard to keep context tiny
    prompt = (
        'List all factual claims from this text as a JSON array of strings.\n'
        'Only objective facts. No opinions. JSON only, no explanation.\n'
        'Example: ["Claim 1.","Claim 2."]\n\n'
        f'Text: {text[:1500]}'
    )
    raw    = ask(prompt, max_tokens=300)
    parsed = parse_json(raw)
    if isinstance(parsed, list) and parsed:
        return [str(c).strip() for c in parsed if str(c).strip()][:8]  # max 8 claims
    # fallback: split on full stops as crude claim detector
    sentences = [s.strip() for s in text.replace("\n"," ").split(".") if len(s.strip()) > 20]
    return sentences[:5]

def generate_queries(claim: str) -> list[str]:
    """Single short query - no LLM needed, just use the claim itself."""
    # Strip common filler words for a cleaner search query
    stopwords = {"the","a","an","is","are","was","were","in","on","at","to",
                 "of","and","or","that","this","it","its","with","by","for"}
    words = [w for w in claim.lower().split()
             if w.isalpha() and w not in stopwords and len(w) > 2][:7]
    return [" ".join(words)]           # single query, no LLM call at all

def verify_claim(claim: str, evidence: list[dict]) -> dict:
    """Minimal verify prompt."""
    ev = " | ".join(
        f"{e.get('title','')} {e.get('snippet','')[:80]}"
        for e in evidence[:3]
    ) or "no evidence"

    prompt = (
        f'Claim: "{claim}"\n'
        f'Evidence: {ev[:500]}\n\n'
        'Reply ONLY with JSON: '
        '{"verdict":"true|false|partially_true|unverifiable",'
        '"confidence":0.0-1.0,"reasoning":"one sentence."}'
    )
    raw    = ask(prompt, max_tokens=120)
    parsed = parse_json(raw)

    VERDICTS = {"true","false","partially_true","unverifiable"}
    if isinstance(parsed, dict):
        v = str(parsed.get("verdict","unverifiable")).lower()
        c = max(0.0, min(1.0, float(parsed.get("confidence", 0.5))))
        r = str(parsed.get("reasoning",""))
        return {"verdict": v if v in VERDICTS else "unverifiable",
                "confidence": c, "reasoning": r}
    return {"verdict":"unverifiable","confidence":0.0,"reasoning":"Could not verify."}

WEIGHTS = {"true":1.0,"partially_true":0.5,"false":0.0,"unverifiable":None}

def compute_score(results: list[dict]) -> float:
    scores = [r["confidence"] * WEIGHTS[r["verdict"]]
              for r in results if WEIGHTS.get(r["verdict"]) is not None]
    return round(sum(scores)/len(scores), 3) if scores else 0.0

def verdict_breakdown(results: list[dict]) -> dict:
    bd = {"true":0,"false":0,"partially_true":0,"unverifiable":0}
    for r in results:
        bd[r.get("verdict","unverifiable")] += 1
    return bd

def generate_summary(results: list[dict], score: float) -> str:
    """No LLM call — generate summary from numbers directly."""
    bd    = verdict_breakdown(results)
    total = len(results)
    parts = []
    if bd["true"]:        parts.append(f"{bd['true']} true")
    if bd["false"]:       parts.append(f"{bd['false']} false")
    if bd["partially_true"]: parts.append(f"{bd['partially_true']} partially true")
    if bd["unverifiable"]:   parts.append(f"{bd['unverifiable']} unverifiable")
    breakdown = ", ".join(parts)
    return f"Checked {total} claim(s) — {breakdown}. Overall accuracy: {score:.0%}."