"""
source_classifier.py

Source trust tiers + AI ranking + confidence explanation utilities.
"""

from urllib.parse import urlparse

TIER1_DOMAINS = {
    "un.org",
    "un-ilibrary.org",
    "undp.org",
    "unicef.org",
    "unfpa.org",
    "unep.org",
    "unctad.org",
    "unodc.org",
    "unhcr.org",
    "wfp.org",
    "ilo.org",
    "iom.int",
    "fao.org",
    "imf.org",
    "worldbank.org",
    "oecd.org",
    "wto.org",
    "iaea.org",
    "who.int",
    "europa.eu",
    "cdc.gov",
    "nih.gov",
    "nasa.gov",
    "nist.gov",
    "census.gov",
    "pib.gov.in",
    "nature.com",
    "science.org",
    "pubmed.ncbi.nlm.nih.gov",
    "arxiv.org",
    "thelancet.com",
    "nejm.org",
    "bmj.com",
    "cell.com",
    "reuters.com",
    "apnews.com",
    "bbc.com",
    "bbc.co.uk",
    "nytimes.com",
    "theguardian.com",
    "washingtonpost.com",
    "wsj.com",
    "economist.com",
    "ft.com",
    "bloomberg.com",
    "thehindu.com",
    "ndtv.com",
    "aljazeera.com",
    "npr.org",
    "france24.com",
    "dw.com",
    "cnbc.com",
    "abc.net.au",
    "cbc.ca",
    "worldometers.info",
    "ourworldindata.org",
    "data.worldbank.org",
}

TIER2_DOMAINS = {
    "en.wikipedia.org",
    "britannica.com",
    "snopes.com",
    "factcheck.org",
    "politifact.com",
    "fullfact.org",
    "boomlive.in",
    "altnews.in",
    "vishvasnews.com",
    "newsweek.com",
    "time.com",
    "theatlantic.com",
    "foreignpolicy.com",
    "foreignaffairs.com",
    "statista.com",
    "stats.oecd.org",
    "jstor.org",
    "researchgate.net",
    "springer.com",
    "wiley.com",
    "tandfonline.com",
    "sciencedirect.com",
    "hindustantimes.com",
    "theprint.in",
}

PARTIAL_DOMAINS = {
    "timesofindia.com",
    "deccanherald.com",
    "telegraphindia.com",
    "scroll.in",
    "thewire.in",
    "firstpost.com",
    "news18.com",
    "aajtak.in",
    "abplive.com",
    "zeenews.india.com",
    "indiatoday.in",
    "businesstoday.in",
    "livemint.com",
    "asiatimes.com",
    "asiaone.com",
    "scmp.com",
    "localnews8.com",
    "patch.com",
    "medium.com",
    "substack.com",
    "wionews.com",
    "tv9bharatvarsh.com",
    "theconversation.com",
}

UNTRUSTED_DOMAINS = {
    "twitter.com",
    "x.com",
    "facebook.com",
    "instagram.com",
    "tiktok.com",
    "youtube.com",
    "reddit.com",
    "quora.com",
    "tumblr.com",
    "blogspot.com",
    "wordpress.com",
    "whatsapp.com",
    "telegram.org",
    "t.me",
}

TRUSTED_TLDS = {".gov", ".edu", ".ac", ".int"}
UNTRUSTED_TLDS = {".biz"}


def classify_source(url: str) -> dict:
    try:
        parsed = urlparse(url if url.startswith("http") else "https://" + url)
        domain = parsed.netloc.lower().replace("www.", "")
    except Exception:
        return {
            "tier": "unknown",
            "tier_level": 0,
            "label": "Unknown",
            "domain": "",
            "stop_early": False,
        }

    for td in TIER1_DOMAINS:
        if domain == td or domain.endswith("." + td):
            return {
                "tier": "trusted",
                "tier_level": 1,
                "label": _label(domain),
                "domain": domain,
                "stop_early": True,
            }

    parts = domain.split(".")
    if len(parts) >= 2:
        for tld in TRUSTED_TLDS:
            if "." + parts[-1] == tld or "." + ".".join(parts[-2:]) == tld:
                return {
                    "tier": "trusted",
                    "tier_level": 1,
                    "label": _label(domain),
                    "domain": domain,
                    "stop_early": True,
                }

    for td in TIER2_DOMAINS:
        if domain == td or domain.endswith("." + td):
            return {
                "tier": "trusted",
                "tier_level": 2,
                "label": _label(domain),
                "domain": domain,
                "stop_early": False,
            }

    for td in PARTIAL_DOMAINS:
        if domain == td or domain.endswith("." + td):
            return {
                "tier": "partial",
                "tier_level": 0,
                "label": _label(domain),
                "domain": domain,
                "stop_early": False,
            }

    for ud in UNTRUSTED_DOMAINS:
        if domain == ud or domain.endswith("." + ud):
            return {
                "tier": "untrusted",
                "tier_level": 0,
                "label": _label(domain),
                "domain": domain,
                "stop_early": False,
            }

    for tld in UNTRUSTED_TLDS:
        if domain.endswith(tld):
            return {
                "tier": "untrusted",
                "tier_level": 0,
                "label": _label(domain),
                "domain": domain,
                "stop_early": False,
            }

    return {
        "tier": "unknown",
        "tier_level": 0,
        "label": _label(domain),
        "domain": domain,
        "stop_early": False,
    }


def _label(domain: str) -> str:
    return domain.replace("www.", "").split(".")[0].capitalize()


def _source_confidence_for_row(row: dict) -> float:
    tier = row.get("tier", "unknown")
    level = int(row.get("tier_level", 0))
    if tier == "trusted" and level == 1:
        return 0.92
    if tier == "trusted" and level == 2:
        return 0.74
    if tier == "partial":
        return 0.52
    if tier == "untrusted":
        return 0.12
    return 0.34


def _rank_single_source(row: dict) -> dict:
    score = _source_confidence_for_row(row) * 100.0

    title = str(row.get("title", ""))
    snippet = str(row.get("snippet", ""))
    source = str(row.get("source", ""))

    score += min(8.0, len(title) / 18.0)
    score += min(8.0, len(snippet) / 30.0)
    if source == "searxng":
        score += 2.0
    if not snippet:
        score -= 6.0

    score = max(0.0, min(100.0, score))
    if score >= 85:
        rank_label = "A"
    elif score >= 70:
        rank_label = "B"
    elif score >= 55:
        rank_label = "C"
    elif score >= 35:
        rank_label = "D"
    else:
        rank_label = "E"

    row["source_confidence"] = round(_source_confidence_for_row(row), 3)
    row["rank_score"] = round(score, 1)
    row["rank_label"] = rank_label
    return row


def classify_evidence(evidence: list[dict]) -> list[dict]:
    ranked = []
    for e in evidence:
        c = classify_source(e.get("url", ""))
        row = {**e, **c}
        ranked.append(_rank_single_source(row))

    ranked.sort(key=lambda x: (x.get("rank_score", 0.0), x.get("source_confidence", 0.0)), reverse=True)
    for i, r in enumerate(ranked, start=1):
        r["ai_rank"] = i
    return ranked


def should_stop_early(evidence: list[dict]) -> bool:
    classified = classify_evidence(evidence)
    tier1_n = sum(1 for e in classified if e.get("tier") == "trusted" and e.get("tier_level") == 1)
    trusted_n = sum(1 for e in classified if e.get("tier") == "trusted")
    top_rank = classified[0].get("rank_score", 0.0) if classified else 0.0
    return tier1_n >= 1 or trusted_n >= 2 or top_rank >= 90.0


def _evidence_stats(classified: list[dict]) -> dict:
    tier1_n = sum(1 for e in classified if e.get("tier") == "trusted" and e.get("tier_level") == 1)
    tier2_n = sum(1 for e in classified if e.get("tier") == "trusted" and e.get("tier_level") == 2)
    trusted_n = tier1_n + tier2_n
    partial_n = sum(1 for e in classified if e.get("tier") == "partial")
    untrusted_n = sum(1 for e in classified if e.get("tier") == "untrusted")
    unknown_n = sum(1 for e in classified if e.get("tier") == "unknown")
    return {
        "tier1": tier1_n,
        "tier2": tier2_n,
        "trusted": trusted_n,
        "partial": partial_n,
        "untrusted": untrusted_n,
        "unknown": unknown_n,
    }


def _detect_contradiction(evidence: list[dict]) -> tuple[bool, str]:
    snippets = [
        (
            e.get("title", ""),
            e.get("snippet", "").lower(),
            e.get("tier", "unknown"),
        )
        for e in evidence
    ]

    contra_pairs = [
        ("correct", "incorrect", "correctness"),
        ("accurate", "inaccurate", "accuracy"),
        ("confirmed", "denied", "confirmation"),
        ("verified", "debunked", "authenticity"),
        ("true", "false", "truthfulness"),
        ("real", "fake", "authenticity"),
        ("proven", "disproven", "proof"),
        ("increased", "decreased", "direction of change"),
        ("rose", "fell", "direction of change"),
        ("grew", "shrank", "growth"),
        ("supports", "contradicts", "supporting evidence"),
        ("approved", "rejected", "approval status"),
    ]

    all_text = " ".join(s[1] for s in snippets)
    topics = []
    for a, b, topic in contra_pairs:
        if a in all_text and b in all_text:
            topics.append(topic)

    if not topics:
        return False, ""

    trusted_titles = [s[0] for s in snippets if s[2] == "trusted" and s[0]]
    untrusted_titles = [s[0] for s in snippets if s[2] == "untrusted" and s[0]]
    topic_str = " and ".join(topics[:2])

    if trusted_titles and untrusted_titles:
        explanation = (
            f"Contradicting sources on {topic_str}: trusted source "
            f"'{trusted_titles[0][:40]}' conflicts with "
            f"untrusted source '{untrusted_titles[0][:40]}'"
        )
    else:
        explanation = f"Sources disagree on {topic_str}"

    return True, explanation


def determine_verdict_from_sources(evidence: list[dict]) -> tuple[str, float, str]:
    if not evidence:
        return "unverifiable", 0.0, "No sources found"

    classified = classify_evidence(evidence)
    stats = _evidence_stats(classified)
    has_contra, contra_explain = _detect_contradiction(classified)

    tier1_n = stats["tier1"]
    tier2_n = stats["tier2"]
    trusted_n = stats["trusted"]
    partial_n = stats["partial"]
    untrusted_n = stats["untrusted"]
    unknown_n = stats["unknown"]

    if tier1_n >= 2 and tier1_n >= untrusted_n and not has_contra:
        conf = min(0.95, 0.85 + tier1_n * 0.03)
        note = f"{tier1_n} authoritative source(s)"
        if untrusted_n:
            note += f"; {untrusted_n} untrusted also found"
        return "true", round(conf, 2), note

    if tier1_n == 1 and tier2_n == 0 and untrusted_n == 0 and not has_contra:
        return "true", 0.85, "1 authoritative source"

    if tier1_n >= 1 and tier2_n >= 1 and untrusted_n == 0 and not has_contra:
        return "true", 0.88, f"{tier1_n} authoritative + {tier2_n} reference source(s)"

    if tier1_n >= 1 and tier1_n >= untrusted_n and not has_contra:
        conf = min(0.88, 0.80 + tier1_n * 0.03)
        return "true", round(conf, 2), f"Tier 1 sources dominate ({tier1_n} vs {untrusted_n})"

    if tier2_n >= 2 and trusted_n == tier2_n and untrusted_n == 0 and not has_contra:
        conf = min(0.80, 0.60 + tier2_n * 0.05)
        return "true", round(conf, 2), f"{tier2_n} reference source(s)"

    if tier2_n == 1 and untrusted_n == 0 and not has_contra:
        return "true", 0.65, "1 reference source"

    if tier2_n >= 1 and has_contra:
        return "partially_true", 0.55, f"Reference source found but {contra_explain}"

    if trusted_n >= 1 and has_contra:
        return "partially_true", 0.50, f"Trusted source(s) found but {contra_explain}"

    if trusted_n >= 1 and untrusted_n > trusted_n:
        note = f"{trusted_n} trusted vs {untrusted_n} untrusted"
        if has_contra:
            note += f"; {contra_explain}"
        return "partially_true", 0.52, note

    if partial_n >= 1 and trusted_n == 0:
        conf = min(0.55, 0.38 + partial_n * 0.06)
        return "partially_true", round(conf, 2), f"{partial_n} regional/local source(s) only"

    if untrusted_n >= 1 and trusted_n == 0 and partial_n == 0:
        conf = min(0.82, 0.55 + untrusted_n * 0.06)
        return "false", round(conf, 2), f"Only untrusted sources ({untrusted_n})"

    if unknown_n > 0 and trusted_n == 0 and partial_n == 0 and untrusted_n == 0:
        return "unverifiable", 0.25, f"{unknown_n} unclassified source(s)"

    return "unverifiable", 0.0, "No usable sources found"


def estimate_ai_probability(verdict: str, confidence: float, evidence: list[dict], explanation: dict | None = None) -> float:
    explanation = explanation or {}
    classified = classify_evidence(evidence)
    stats = _evidence_stats(classified)

    base = {
        "true": 0.82,
        "partially_true": 0.56,
        "unverifiable": 0.43,
        "false": 0.18,
    }.get(verdict, 0.43)

    conf = max(0.0, min(1.0, float(confidence)))
    prob = (base * 0.58) + (conf * 0.42)

    prob += min(0.11, stats["tier1"] * 0.04 + stats["tier2"] * 0.02)
    prob -= min(0.15, stats["untrusted"] * 0.05)

    if explanation.get("contradiction_detected"):
        prob -= 0.08

    mem_type = explanation.get("memory_type")
    if mem_type == "exact":
        prob += 0.03
    elif mem_type == "semantic":
        prob += max(0.0, (float(explanation.get("memory_similarity", 0.0)) - 0.80) * 0.08)

    return round(max(0.0, min(1.0, prob)), 3)


def _build_explanation(
    llm_verdict: str,
    llm_confidence: float,
    source_verdict: str,
    source_confidence: float,
    note: str,
    classified: list[dict],
    llm_weight: float,
    source_weight: float,
    final_confidence: float,
    route_mode: str,
) -> dict:
    stats = _evidence_stats(classified)
    has_contra, contra_note = _detect_contradiction(classified)

    explanation = {
        "llm_verdict": llm_verdict,
        "llm_confidence_raw": round(float(llm_confidence), 3),
        "llm_weight": round(llm_weight, 3),
        "llm_weighted": round(float(llm_confidence) * llm_weight, 3),
        "source_verdict": source_verdict,
        "source_confidence_raw": round(float(source_confidence), 3),
        "source_weight": round(source_weight, 3),
        "source_weighted": round(float(source_confidence) * source_weight, 3),
        "final_confidence": round(float(final_confidence), 3),
        "source_note": note,
        "route_mode": route_mode,
        "evidence_count": len(classified),
        "tier1_sources": stats["tier1"],
        "tier2_sources": stats["tier2"],
        "partial_sources": stats["partial"],
        "untrusted_sources": stats["untrusted"],
        "unknown_sources": stats["unknown"],
        "contradiction_detected": has_contra,
        "contradiction_note": contra_note,
    }
    return explanation


def blend_verdict_with_explanation(llm_verdict: str, llm_confidence: float, evidence: list[dict]) -> dict:
    source_verdict, source_conf, note = determine_verdict_from_sources(evidence)
    llm_confidence = max(0.0, min(1.0, float(llm_confidence)))
    final_conf = round((source_conf * 0.70) + (llm_confidence * 0.30), 3)

    classified = classify_evidence(evidence)
    explanation = _build_explanation(
        llm_verdict=llm_verdict,
        llm_confidence=llm_confidence,
        source_verdict=source_verdict,
        source_confidence=source_conf,
        note=note,
        classified=classified,
        llm_weight=0.30,
        source_weight=0.70,
        final_confidence=final_conf,
        route_mode="llm+source",
    )
    ai_prob = estimate_ai_probability(source_verdict, final_conf, classified, explanation)
    explanation["ai_probability"] = ai_prob

    return {
        "verdict": source_verdict,
        "confidence": final_conf,
        "note": note,
        "ai_probability": ai_prob,
        "explanation": explanation,
    }


def route_without_llm(evidence: list[dict], min_confidence: float = 0.82, min_sources: int = 2) -> dict | None:
    if not evidence:
        return {
            "verdict": "unverifiable",
            "confidence": 0.0,
            "reasoning": "No evidence found; skipped LLM.",
            "ai_probability": 0.25,
            "note": "No evidence found",
            "explanation": {
                "route_mode": "priority_no_evidence",
                "llm_weight": 0.0,
                "source_weight": 1.0,
                "llm_weighted": 0.0,
                "source_weighted": 0.0,
                "final_confidence": 0.0,
                "ai_probability": 0.25,
            },
        }

    classified = classify_evidence(evidence)
    source_verdict, source_conf, note = determine_verdict_from_sources(classified)
    stats = _evidence_stats(classified)
    has_contra, _ = _detect_contradiction(classified)

    strong_true = source_verdict == "true" and source_conf >= min_confidence and stats["tier1"] >= 1 and not has_contra
    strong_false = source_verdict == "false" and source_conf >= 0.72 and stats["trusted"] == 0 and stats["untrusted"] >= 2

    if not (strong_true or strong_false):
        return None
    if len(classified) < min_sources and source_verdict == "true":
        return None

    final_conf = round(source_conf, 3)
    explanation = _build_explanation(
        llm_verdict="skipped",
        llm_confidence=0.0,
        source_verdict=source_verdict,
        source_confidence=source_conf,
        note=note,
        classified=classified,
        llm_weight=0.0,
        source_weight=1.0,
        final_confidence=final_conf,
        route_mode="priority_source_only",
    )
    ai_prob = estimate_ai_probability(source_verdict, final_conf, classified, explanation)
    explanation["ai_probability"] = ai_prob

    return {
        "verdict": source_verdict,
        "confidence": final_conf,
        "reasoning": f"Priority route: {note}",
        "ai_probability": ai_prob,
        "note": note,
        "explanation": explanation,
    }


def adjust_verdict_by_source(verdict: str, confidence: float, evidence: list[dict]) -> tuple[str, float, str]:
    if not evidence:
        return "unverifiable", 0.0, "No sources found"
    blended = blend_verdict_with_explanation(verdict, confidence, evidence)
    return blended["verdict"], blended["confidence"], blended["note"]


TIER_BADGE = {
    "trusted_t1": ("Authoritative", "#dcfce7", "#14532d", "#86efac"),
    "trusted_t2": ("Reference", "#dbeafe", "#1e40af", "#93c5fd"),
    "trusted": ("Trusted", "#dcfce7", "#14532d", "#86efac"),
    "partial": ("Local/Regional", "#fef9c3", "#713f12", "#fde047"),
    "untrusted": ("Social/Blog", "#fee2e2", "#7f1d1d", "#fca5a5"),
    "unknown": ("Unknown", "#f1f5f9", "#475569", "#cbd5e1"),
}


def tier_badge_html(tier: str, tier_level: int = 0) -> str:
    key = f"trusted_t{tier_level}" if tier == "trusted" and tier_level in (1, 2) else tier
    label, bg, color, border = TIER_BADGE.get(key, TIER_BADGE["unknown"])
    return (
        f'<span style="display:inline-block;padding:1px 7px;border-radius:999px;'
        f'font-size:9px;font-weight:700;background:{bg};color:{color};'
        f'border:1px solid {border};text-transform:uppercase;letter-spacing:0.04em">'
        f"{label}</span>"
    )
