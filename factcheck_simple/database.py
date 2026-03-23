"""
database.py
Creates and manages the SQLite database.
All SQL is written here — no ORM, pure sqlite3.
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "factcheck.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row   # lets us access columns by name
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_tables():
    conn = get_connection()
    conn.executescript("""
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
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            claim_id         INTEGER NOT NULL UNIQUE,
            verdict          TEXT,
            confidence       REAL,
            reasoning        TEXT,
            created_at       TEXT DEFAULT (datetime('now')),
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
    """)
    conn.commit()
    conn.close()


# ── INSERT helpers ────────────────────────────────────────────────────────────

def insert_input(input_type, raw_content):
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO inputs (input_type, raw_content, status) VALUES (?, ?, 'processing')",
        (input_type, raw_content)
    )
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id


def insert_claim(input_id, claim_text, claim_index):
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO claims (input_id, claim_text, claim_index) VALUES (?, ?, ?)",
        (input_id, claim_text, claim_index)
    )
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id


def insert_evidence(claim_id, url, title, snippet):
    conn = get_connection()
    conn.execute(
        "INSERT INTO evidence (claim_id, source_url, source_title, snippet) VALUES (?, ?, ?, ?)",
        (claim_id, url, title, snippet)
    )
    conn.commit()
    conn.close()


def insert_result(claim_id, verdict, confidence, reasoning):
    conn = get_connection()
    conn.execute(
        """INSERT INTO results (claim_id, verdict, confidence, reasoning)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(claim_id) DO UPDATE SET
               verdict=excluded.verdict,
               confidence=excluded.confidence,
               reasoning=excluded.reasoning""",
        (claim_id, verdict, confidence, reasoning)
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
        (input_id, overall_score, summary)
    )
    conn.execute(
        "UPDATE inputs SET status='done' WHERE id=?", (input_id,)
    )
    conn.commit()
    conn.close()


# ── SELECT helpers ────────────────────────────────────────────────────────────

def get_full_report(input_id):
    conn = get_connection()

    inp = conn.execute(
        "SELECT * FROM inputs WHERE id=?", (input_id,)
    ).fetchone()

    report = conn.execute(
        "SELECT * FROM reports WHERE input_id=?", (input_id,)
    ).fetchone()

    claims = conn.execute(
        "SELECT * FROM claims WHERE input_id=? ORDER BY claim_index", (input_id,)
    ).fetchall()

    full_claims = []
    for c in claims:
        evidence = conn.execute(
            "SELECT * FROM evidence WHERE claim_id=?", (c["id"],)
        ).fetchall()
        result = conn.execute(
            "SELECT * FROM results WHERE claim_id=?", (c["id"],)
        ).fetchone()
        full_claims.append({
            "claim_id":   c["id"],
            "claim_text": c["claim_text"],
            "verdict":    result["verdict"]    if result else "unverifiable",
            "confidence": result["confidence"] if result else 0.0,
            "reasoning":  result["reasoning"]  if result else "",
            "evidence": [
                {"url": e["source_url"], "title": e["source_title"], "snippet": e["snippet"]}
                for e in evidence
            ],
        })

    conn.close()
    return {
        "input_id":     input_id,
        "overall_score": report["overall_score"] if report else 0.0,
        "summary":       report["summary"]       if report else "",
        "claims":        full_claims,
    }


def get_all_inputs():
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, input_type, raw_content, status, created_at FROM inputs ORDER BY id DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
