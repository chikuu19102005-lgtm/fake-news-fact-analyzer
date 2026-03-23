"""
database.py
Creates and manages the SQLite database.
All SQL is written here (no ORM).
"""

import hashlib
import json
import os
import re
import sqlite3
from difflib import SequenceMatcher

DB_PATH = os.path.join(os.path.dirname(__file__), "factcheck.db")
CLAIM_MEMORY_TTL_DAYS = int(os.getenv("CLAIM_MEMORY_TTL_DAYS", "30"))


def _normalize_claim_text(text: str) -> str:
    text = (text or "").strip().lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _claim_key(normalized_claim: str) -> str:
    return hashlib.sha1(normalized_claim.encode("utf-8")).hexdigest()


def _token_jaccard(a: str, b: str) -> float:
    ta = set(a.split())
    tb = set(b.split())
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    union = len(ta | tb)
    return inter / union if union else 0.0


def _combined_similarity(a: str, b: str) -> float:
    seq = SequenceMatcher(None, a, b).ratio()
    jac = _token_jaccard(a, b)
    return (seq * 0.7) + (jac * 0.3)


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _column_exists(conn, table: str, column: str) -> bool:
    cols = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(c["name"] == column for c in cols)


def _ensure_results_schema(conn) -> None:
    if not _column_exists(conn, "results", "confidence_explanation"):
        conn.execute("ALTER TABLE results ADD COLUMN confidence_explanation TEXT")
    if not _column_exists(conn, "results", "memory_type"):
        conn.execute("ALTER TABLE results ADD COLUMN memory_type TEXT")
    if not _column_exists(conn, "results", "memory_similarity"):
        conn.execute("ALTER TABLE results ADD COLUMN memory_similarity REAL")


def _ensure_claim_memory_table(conn) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS claim_memory (
            id                     INTEGER PRIMARY KEY AUTOINCREMENT,
            claim_key              TEXT NOT NULL UNIQUE,
            claim_text             TEXT NOT NULL,
            normalized_claim       TEXT NOT NULL,
            verdict                TEXT NOT NULL,
            confidence             REAL NOT NULL,
            reasoning              TEXT,
            evidence_json          TEXT,
            confidence_explanation TEXT,
            hits                   INTEGER DEFAULT 1,
            created_at             TEXT DEFAULT (datetime('now')),
            updated_at             TEXT DEFAULT (datetime('now')),
            last_used_at           TEXT DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_claim_memory_norm
            ON claim_memory(normalized_claim);
        CREATE INDEX IF NOT EXISTS idx_claim_memory_last_used
            ON claim_memory(last_used_at DESC);
        """
    )


def _ensure_analysis_history_table(conn) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS analysis_history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            input_id    INTEGER NOT NULL UNIQUE,
            input_type  TEXT    NOT NULL,
            raw_content TEXT    NOT NULL,
            output_json TEXT    NOT NULL,
            created_at  TEXT    DEFAULT (datetime('now')),
            updated_at  TEXT    DEFAULT (datetime('now')),
            FOREIGN KEY (input_id) REFERENCES inputs(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_analysis_history_created
            ON analysis_history(created_at DESC);
        """
    )


def _memory_ttl_modifier() -> str:
    return f"-{max(1, CLAIM_MEMORY_TTL_DAYS)} days"


def _cleanup_claim_memory(conn) -> None:
    conn.execute(
        "DELETE FROM claim_memory WHERE updated_at < datetime('now', ?)",
        (_memory_ttl_modifier(),),
    )


def create_tables():
    conn = get_connection()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS inputs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            input_type  TEXT    NOT NULL,
            raw_content TEXT    NOT NULL,
            status      TEXT    DEFAULT 'pending',
            created_at  TEXT    DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS claims (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            input_id    INTEGER NOT NULL,
            claim_text  TEXT    NOT NULL,
            claim_index INTEGER NOT NULL,
            created_at  TEXT    DEFAULT (datetime('now')),
            FOREIGN KEY (input_id) REFERENCES inputs(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS evidence (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            claim_id        INTEGER NOT NULL,
            source_url      TEXT,
            source_title    TEXT,
            snippet         TEXT,
            retrieved_at    TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (claim_id) REFERENCES claims(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS results (
            id                     INTEGER PRIMARY KEY AUTOINCREMENT,
            claim_id               INTEGER NOT NULL UNIQUE,
            verdict                TEXT,
            confidence             REAL,
            reasoning              TEXT,
            confidence_explanation TEXT,
            memory_type            TEXT,
            memory_similarity      REAL,
            created_at             TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (claim_id) REFERENCES claims(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS reports (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            input_id      INTEGER NOT NULL UNIQUE,
            overall_score REAL,
            summary       TEXT,
            created_at    TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (input_id) REFERENCES inputs(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_claims_input   ON claims(input_id);
        CREATE INDEX IF NOT EXISTS idx_evidence_claim ON evidence(claim_id);
        CREATE INDEX IF NOT EXISTS idx_results_claim  ON results(claim_id);
        """
    )

    _ensure_results_schema(conn)
    _ensure_claim_memory_table(conn)
    _ensure_analysis_history_table(conn)
    _cleanup_claim_memory(conn)

    conn.commit()
    conn.close()


def insert_input(input_type, raw_content):
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO inputs (input_type, raw_content, status) VALUES (?, ?, 'processing')",
        (input_type, raw_content),
    )
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id


def insert_claim(input_id, claim_text, claim_index):
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO claims (input_id, claim_text, claim_index) VALUES (?, ?, ?)",
        (input_id, claim_text, claim_index),
    )
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id


def insert_evidence(claim_id, url, title, snippet):
    conn = get_connection()
    conn.execute(
        "INSERT INTO evidence (claim_id, source_url, source_title, snippet) VALUES (?, ?, ?, ?)",
        (claim_id, url, title, snippet),
    )
    conn.commit()
    conn.close()


def insert_result(
    claim_id,
    verdict,
    confidence,
    reasoning,
    confidence_explanation=None,
    memory_type=None,
    memory_similarity=None,
):
    conn = get_connection()
    explanation_json = json.dumps(confidence_explanation or {}, ensure_ascii=True)
    conn.execute(
        """INSERT INTO results
           (claim_id, verdict, confidence, reasoning, confidence_explanation, memory_type, memory_similarity)
           VALUES (?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(claim_id) DO UPDATE SET
               verdict=excluded.verdict,
               confidence=excluded.confidence,
               reasoning=excluded.reasoning,
               confidence_explanation=excluded.confidence_explanation,
               memory_type=excluded.memory_type,
               memory_similarity=excluded.memory_similarity""",
        (
            claim_id,
            verdict,
            confidence,
            reasoning,
            explanation_json,
            memory_type,
            memory_similarity,
        ),
    )
    conn.commit()
    conn.close()


def insert_report(input_id, overall_score, summary):
    conn = get_connection()
    conn.execute(
        """INSERT INTO reports (input_id, overall_score, summary)
           VALUES (?, ?, ?)
           ON CONFLICT(input_id) DO UPDATE SET
               overall_score=excluded.overall_score,
               summary=excluded.summary""",
        (input_id, overall_score, summary),
    )
    conn.execute("UPDATE inputs SET status='done' WHERE id=?", (input_id,))
    conn.commit()
    conn.close()


def upsert_analysis_history(input_id: int, input_type: str, raw_content: str, output_payload):
    if isinstance(output_payload, str):
        output_json = output_payload
    else:
        output_json = json.dumps(output_payload or {}, ensure_ascii=True)

    conn = get_connection()
    conn.execute(
        """INSERT INTO analysis_history (input_id, input_type, raw_content, output_json)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(input_id) DO UPDATE SET
               input_type=excluded.input_type,
               raw_content=excluded.raw_content,
               output_json=excluded.output_json,
               updated_at=datetime('now')""",
        (input_id, input_type, raw_content or "", output_json),
    )
    conn.commit()
    conn.close()


def get_analysis_history_output(input_id: int):
    conn = get_connection()
    row = conn.execute(
        "SELECT output_json FROM analysis_history WHERE input_id=?",
        (input_id,),
    ).fetchone()
    conn.close()

    if not row:
        return None

    try:
        parsed = json.loads(row["output_json"])
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def insert_claims_with_results(input_id: int, claim_rows: list[dict]) -> list[dict]:
    """
    Fast path: insert claims + evidence + results in one DB transaction.
    Mutates each claim row with `claim_id` and returns the list.
    """
    conn = get_connection()
    cur = conn.cursor()
    try:
        for idx, row in enumerate(claim_rows):
            cur.execute(
                "INSERT INTO claims (input_id, claim_text, claim_index) VALUES (?, ?, ?)",
                (input_id, row.get("claim_text", ""), idx),
            )
            claim_id = cur.lastrowid
            row["claim_id"] = claim_id

            for e in row.get("evidence", []) or []:
                cur.execute(
                    "INSERT INTO evidence (claim_id, source_url, source_title, snippet) VALUES (?, ?, ?, ?)",
                    (
                        claim_id,
                        e.get("url", ""),
                        e.get("title", ""),
                        e.get("snippet", ""),
                    ),
                )

            explanation_json = json.dumps(row.get("confidence_explanation", {}) or {}, ensure_ascii=True)
            cur.execute(
                """INSERT INTO results
                   (claim_id, verdict, confidence, reasoning, confidence_explanation, memory_type, memory_similarity)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(claim_id) DO UPDATE SET
                       verdict=excluded.verdict,
                       confidence=excluded.confidence,
                       reasoning=excluded.reasoning,
                       confidence_explanation=excluded.confidence_explanation,
                       memory_type=excluded.memory_type,
                       memory_similarity=excluded.memory_similarity""",
                (
                    claim_id,
                    row.get("verdict", "unverifiable"),
                    float(row.get("confidence", 0.0)),
                    row.get("reasoning", ""),
                    explanation_json,
                    row.get("memory_type"),
                    row.get("memory_similarity"),
                ),
            )

        conn.commit()
    finally:
        conn.close()

    return claim_rows


def _parse_json_field(raw, fallback):
    if not raw:
        return fallback
    try:
        parsed = json.loads(raw)
        return parsed
    except Exception:
        return fallback


def get_full_report(input_id):
    conn = get_connection()

    inp = conn.execute("SELECT * FROM inputs WHERE id=?", (input_id,)).fetchone()
    history_row = conn.execute(
        "SELECT output_json FROM analysis_history WHERE input_id=?",
        (input_id,),
    ).fetchone()
    if history_row:
        try:
            payload = json.loads(history_row["output_json"])
            if isinstance(payload, dict):
                if "input_id" not in payload:
                    payload["input_id"] = input_id
                if "input" not in payload and inp:
                    payload["input"] = dict(inp)
                conn.close()
                return payload
        except Exception:
            pass

    report = conn.execute("SELECT * FROM reports WHERE input_id=?", (input_id,)).fetchone()
    claims = conn.execute(
        "SELECT * FROM claims WHERE input_id=? ORDER BY claim_index", (input_id,)
    ).fetchall()

    claim_ids = [c["id"] for c in claims]
    evidence_by_claim = {cid: [] for cid in claim_ids}
    result_by_claim = {}

    if claim_ids:
        placeholders = ",".join(["?"] * len(claim_ids))
        evidence_rows = conn.execute(
            f"""SELECT claim_id, source_url, source_title, snippet
                FROM evidence
                WHERE claim_id IN ({placeholders})""",
            claim_ids,
        ).fetchall()
        for e in evidence_rows:
            evidence_by_claim[e["claim_id"]].append(
                {
                    "url": e["source_url"],
                    "title": e["source_title"],
                    "snippet": e["snippet"],
                }
            )

        result_rows = conn.execute(
            f"""SELECT claim_id, verdict, confidence, reasoning,
                       confidence_explanation, memory_type, memory_similarity
                FROM results
                WHERE claim_id IN ({placeholders})""",
            claim_ids,
        ).fetchall()
        result_by_claim = {r["claim_id"]: r for r in result_rows}

    full_claims = []
    for c in claims:
        result = result_by_claim.get(c["id"])
        explanation = _parse_json_field(result["confidence_explanation"], {}) if result else {}
        ai_probability = float(explanation.get("ai_probability", 0.0)) if explanation else 0.0

        full_claims.append(
            {
                "claim_id": c["id"],
                "claim_text": c["claim_text"],
                "verdict": result["verdict"] if result else "unverifiable",
                "confidence": result["confidence"] if result else 0.0,
                "ai_probability": ai_probability,
                "reasoning": result["reasoning"] if result else "",
                "confidence_explanation": explanation,
                "memory_type": result["memory_type"] if result else None,
                "memory_similarity": result["memory_similarity"] if result else None,
                "evidence": evidence_by_claim.get(c["id"], []),
            }
        )

    conn.close()
    return {
        "input_id": input_id,
        "overall_score": report["overall_score"] if report else 0.0,
        "summary": report["summary"] if report else "",
        "claims": full_claims,
        "input": dict(inp) if inp else None,
    }


def find_claim_memory(claim_text: str, min_similarity: float = 0.84, candidate_limit: int = 350):
    normalized = _normalize_claim_text(claim_text)
    if not normalized:
        return None

    key = _claim_key(normalized)
    conn = get_connection()

    _cleanup_claim_memory(conn)

    exact = conn.execute(
        """SELECT claim_text, verdict, confidence, reasoning,
                  evidence_json, confidence_explanation
           FROM claim_memory
           WHERE claim_key=?
             AND updated_at >= datetime('now', ?)""",
        (key, _memory_ttl_modifier()),
    ).fetchone()

    if exact:
        conn.execute(
            """UPDATE claim_memory
               SET hits=hits+1, last_used_at=datetime('now')
               WHERE claim_key=?""",
            (key,),
        )
        conn.commit()
        conn.close()
        return {
            "memory_type": "exact",
            "similarity": 1.0,
            "claim_text": exact["claim_text"],
            "verdict": exact["verdict"],
            "confidence": float(exact["confidence"]),
            "reasoning": exact["reasoning"] or "",
            "evidence": _parse_json_field(exact["evidence_json"], []),
            "confidence_explanation": _parse_json_field(exact["confidence_explanation"], {}),
        }

    rows = conn.execute(
        """SELECT claim_key, claim_text, normalized_claim, verdict, confidence,
                  reasoning, evidence_json, confidence_explanation
           FROM claim_memory
           WHERE updated_at >= datetime('now', ?)
           ORDER BY last_used_at DESC
           LIMIT ?""",
        (_memory_ttl_modifier(), candidate_limit),
    ).fetchall()

    best = None
    best_score = 0.0
    for row in rows:
        candidate_norm = row["normalized_claim"] or ""
        if not candidate_norm:
            continue

        length_gap = abs(len(candidate_norm) - len(normalized))
        if length_gap > int(max(len(candidate_norm), len(normalized)) * 0.45):
            continue

        score = _combined_similarity(normalized, candidate_norm)
        if score > best_score:
            best = row
            best_score = score

    if not best or best_score < min_similarity:
        conn.close()
        return None

    conn.execute(
        """UPDATE claim_memory
           SET hits=hits+1, last_used_at=datetime('now')
           WHERE claim_key=?""",
        (best["claim_key"],),
    )
    conn.commit()
    conn.close()

    return {
        "memory_type": "semantic",
        "similarity": round(float(best_score), 4),
        "claim_text": best["claim_text"],
        "verdict": best["verdict"],
        "confidence": float(best["confidence"]),
        "reasoning": best["reasoning"] or "",
        "evidence": _parse_json_field(best["evidence_json"], []),
        "confidence_explanation": _parse_json_field(best["confidence_explanation"], {}),
    }


def upsert_claim_memory(
    claim_text: str,
    verdict: str,
    confidence: float,
    reasoning: str,
    evidence=None,
    confidence_explanation=None,
):
    normalized = _normalize_claim_text(claim_text)
    if not normalized:
        return

    key = _claim_key(normalized)
    evidence_json = json.dumps(evidence or [], ensure_ascii=True)
    explanation_json = json.dumps(confidence_explanation or {}, ensure_ascii=True)

    conn = get_connection()
    _cleanup_claim_memory(conn)
    conn.execute(
        """INSERT INTO claim_memory
           (claim_key, claim_text, normalized_claim, verdict, confidence, reasoning,
            evidence_json, confidence_explanation, hits, updated_at, last_used_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, datetime('now'), datetime('now'))
           ON CONFLICT(claim_key) DO UPDATE SET
               claim_text=excluded.claim_text,
               verdict=excluded.verdict,
               confidence=excluded.confidence,
               reasoning=excluded.reasoning,
               evidence_json=excluded.evidence_json,
               confidence_explanation=excluded.confidence_explanation,
               hits=claim_memory.hits+1,
               updated_at=datetime('now'),
               last_used_at=datetime('now')""",
        (
            key,
            claim_text,
            normalized,
            verdict,
            confidence,
            reasoning,
            evidence_json,
            explanation_json,
        ),
    )
    conn.commit()
    conn.close()


def get_all_inputs():
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, input_type, raw_content, status, created_at FROM inputs ORDER BY id DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
