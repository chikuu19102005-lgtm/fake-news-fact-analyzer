"""
factcheck.py
Main entry point — orchestrates the full pipeline.
Called by the Streamlit UI and can also be run from the terminal.

Usage (terminal):
    python factcheck.py "India is the largest democracy in the world."
"""

import sys
from database import (
    create_tables, insert_input, insert_claim,
    insert_evidence, insert_result, insert_report, get_full_report
)
from pipeline import (
    extract_claims, generate_queries,
    verify_claim, compute_score, generate_summary
)
from search import multi_search


def run(text: str) -> dict:
    """
    Full pipeline:
      text → extract claims → search evidence → verify → save → return report
    """
    create_tables()

    # ── Step 1: Save input ────────────────────────────────────────────────────
    input_id = insert_input("text", text)
    print(f"\n[DB] Input saved  (id={input_id})")

    # ── Step 2: Extract claims ────────────────────────────────────────────────
    print("\n[1/4] Extracting claims...")
    claims = extract_claims(text)
    if not claims:
        print("  [!] No claims found.")
        return {"input_id": input_id, "overall_score": 0.0,
                "summary": "No verifiable claims found.", "claims": []}

    # ── Step 3: For each claim — search + verify ──────────────────────────────
    all_results = []
    for idx, claim_text in enumerate(claims):
        print(f"\n[2-3/4] Claim {idx+1}/{len(claims)}: {claim_text[:70]}...")

        # Save claim to DB
        claim_id = insert_claim(input_id, claim_text, idx)

        # Generate search queries
        queries = generate_queries(claim_text)
        print(f"  [*] Queries: {queries}")

        # Search DuckDuckGo
        print("  [*] Searching DuckDuckGo...")
        evidence = multi_search(queries, max_per_query=3)
        print(f"  [+] Got {len(evidence)} result(s)")

        # Save evidence to DB
        for e in evidence:
            insert_evidence(claim_id, e["url"], e["title"], e["snippet"])

        # Verify with Llama 3
        print("  [*] Verifying with Llama 3...")
        result = verify_claim(claim_text, evidence)
        print(f"  [+] Verdict: {result['verdict']} ({result['confidence']:.0%})")

        # Save result to DB
        insert_result(
            claim_id,
            result["verdict"],
            result["confidence"],
            result["reasoning"],
            confidence_explanation=result.get("confidence_explanation", {}),
            memory_type=result.get("memory_type"),
            memory_similarity=result.get("memory_similarity"),
        )

        all_results.append({
            "claim_id":   claim_id,
            "claim_text": claim_text,
            "verdict":    result["verdict"],
            "confidence": result["confidence"],
            "reasoning":  result["reasoning"],
            "confidence_explanation": result.get("confidence_explanation", {}),
            "memory_type": result.get("memory_type"),
            "memory_similarity": result.get("memory_similarity"),
            "evidence":   evidence,
        })

    # ── Step 4: Generate report ───────────────────────────────────────────────
    print("\n[4/4] Building report...")
    score   = compute_score(all_results)
    summary = generate_summary(all_results, score)
    insert_report(input_id, score, summary)

    print(f"\n[✓] Done! Overall score: {score:.0%}")
    print(f"    {summary}\n")

    return get_full_report(input_id)


# ── Terminal usage ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python factcheck.py \"Your text here\"")
        sys.exit(1)

    text_input = " ".join(sys.argv[1:])
    report = run(text_input)

    print("=" * 60)
    print(f"OVERALL SCORE : {report['overall_score']:.0%}")
    print(f"SUMMARY       : {report['summary']}")
    print("=" * 60)
    for c in report["claims"]:
        print(f"\nClaim  : {c['claim_text']}")
        print(f"Verdict: {c['verdict'].upper()}  ({c['confidence']:.0%} confidence)")
        print(f"Reason : {c['reasoning']}")
        if c["evidence"]:
            print(f"Sources: {c['evidence'][0]['url']}")
