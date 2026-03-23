import atexit
import hashlib
import json
import os
import random
import re
import tempfile
import threading
import time
from difflib import SequenceMatcher

import requests

from metrics import incr, timed

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL = "llama3.2"

CACHE_FILE = os.path.join(os.path.dirname(__file__), "llm_cache.json")
SEMANTIC_CACHE_MIN_SIM = float(os.getenv("LLM_SEMANTIC_CACHE_MIN_SIM", "0.92"))
MAX_CACHE_ITEMS = int(os.getenv("LLM_CACHE_MAX_ITEMS", "2500"))
MAX_SEMANTIC_SCAN = int(os.getenv("LLM_SEMANTIC_CACHE_SCAN", "700"))
CACHE_SAVE_MIN_INTERVAL_SEC = float(os.getenv("LLM_CACHE_SAVE_INTERVAL_SEC", "1.5"))
CACHE_TTL_SEC = int(os.getenv("LLM_CACHE_TTL_SEC", "43200"))
PROMPT_MAX_CHARS = int(os.getenv("LLM_PROMPT_MAX_CHARS", "8000"))
BACKOFF_BASE_SEC = float(os.getenv("LLM_BACKOFF_BASE_SEC", "0.45"))
BACKOFF_MAX_SEC = float(os.getenv("LLM_BACKOFF_MAX_SEC", "3.5"))

_CACHE_LOCK = threading.RLock()
_THREAD_LOCAL = threading.local()
_CACHE_DIRTY = False
_LAST_CACHE_SAVE_TS = 0.0
LLM_CACHE = {}


def _parse_timeouts(raw: str, default: tuple[int, ...] = (18, 30, 45)) -> tuple[int, ...]:
    try:
        vals = [int(x.strip()) for x in raw.split(",") if x.strip()]
        vals = [x for x in vals if x > 0]
        return tuple(vals) if vals else default
    except Exception:
        return default


LLM_TIMEOUTS = _parse_timeouts(os.getenv("OLLAMA_TIMEOUTS", "18,30,45"))


def _now_ts() -> float:
    return time.time()


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def compress_text_block(text: str, max_chars: int = 260) -> str:
    text = re.sub(r"https?://\S+", "", (text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "..."


def compress_prompt(prompt: str, max_chars: int = PROMPT_MAX_CHARS) -> str:
    prompt = re.sub(r"\s+", " ", prompt).strip()
    if len(prompt) <= max_chars:
        return prompt
    head = int(max_chars * 0.7)
    tail = max_chars - head - 20
    return prompt[:head] + " ...[truncated]... " + prompt[-tail:]


def _hash_prompt(prompt: str) -> str:
    return hashlib.md5(prompt.encode("utf-8")).hexdigest()


def _similar(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def _get_session() -> requests.Session:
    session = getattr(_THREAD_LOCAL, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update({"Connection": "keep-alive"})
        _THREAD_LOCAL.session = session
    return session


def _is_expired(record: dict, now: float | None = None) -> bool:
    now = _now_ts() if now is None else now
    expires_at = float(record.get("expires_at", 0.0) or 0.0)
    if expires_at <= 0:
        created = float(record.get("created_at", now))
        expires_at = created + CACHE_TTL_SEC
    return expires_at <= now


def _coerce_cache_record(key: str, value) -> dict | None:
    now = _now_ts()
    if isinstance(value, str):
        rec = {
            "key": key,
            "prompt": "",
            "normalized_prompt": "",
            "response": value,
            "created_at": now,
            "last_used_at": now,
            "hits": 1,
            "expires_at": now + CACHE_TTL_SEC,
        }
        return rec

    if isinstance(value, dict):
        response = str(value.get("response", "")).strip()
        if not response:
            return None
        prompt = str(value.get("prompt", ""))
        created_at = float(value.get("created_at", now))
        expires_at = float(value.get("expires_at", created_at + CACHE_TTL_SEC))
        rec = {
            "key": key,
            "prompt": prompt,
            "normalized_prompt": str(value.get("normalized_prompt", "")) or _normalize_text(prompt),
            "response": response,
            "created_at": created_at,
            "last_used_at": float(value.get("last_used_at", now)),
            "hits": int(value.get("hits", 1)),
            "expires_at": expires_at,
        }
        if _is_expired(rec, now):
            return None
        return rec

    return None


def _cleanup_expired_locked(now: float | None = None) -> int:
    now = _now_ts() if now is None else now
    expired = [k for k, v in LLM_CACHE.items() if _is_expired(v, now)]
    for k in expired:
        LLM_CACHE.pop(k, None)
    return len(expired)


def _prune_cache_locked() -> None:
    _cleanup_expired_locked()
    if len(LLM_CACHE) <= MAX_CACHE_ITEMS:
        return

    overflow = len(LLM_CACHE) - MAX_CACHE_ITEMS
    sorted_keys = sorted(
        LLM_CACHE.keys(),
        key=lambda k: (
            float(LLM_CACHE[k].get("last_used_at", 0.0)),
            int(LLM_CACHE[k].get("hits", 0)),
        ),
    )
    for key in sorted_keys[:overflow]:
        LLM_CACHE.pop(key, None)
        incr("llm_cache_evicted")


def load_cache() -> None:
    global LLM_CACHE
    if not os.path.exists(CACHE_FILE):
        return
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return
        loaded = {}
        for key, value in raw.items():
            rec = _coerce_cache_record(str(key), value)
            if rec:
                loaded[key] = rec
        with _CACHE_LOCK:
            LLM_CACHE = loaded
            _prune_cache_locked()
    except Exception:
        with _CACHE_LOCK:
            LLM_CACHE = {}


def save_cache(force: bool = False) -> None:
    global _CACHE_DIRTY, _LAST_CACHE_SAVE_TS
    with _CACHE_LOCK:
        if not _CACHE_DIRTY and not force:
            return
        now = _now_ts()
        if not force and (now - _LAST_CACHE_SAVE_TS) < CACHE_SAVE_MIN_INTERVAL_SEC:
            return
        _prune_cache_locked()
        snapshot = dict(LLM_CACHE)

    tmp_fd = None
    tmp_path = ""
    try:
        tmp_fd, tmp_path = tempfile.mkstemp(prefix="llm_cache_", suffix=".json", dir=os.path.dirname(CACHE_FILE))
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
            json.dump(snapshot, f, ensure_ascii=True, separators=(",", ":"))
        os.replace(tmp_path, CACHE_FILE)
        with _CACHE_LOCK:
            _CACHE_DIRTY = False
            _LAST_CACHE_SAVE_TS = _now_ts()
    except Exception:
        if tmp_fd is not None:
            try:
                os.close(tmp_fd)
            except Exception:
                pass
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass


def _cache_exact_lookup(key: str) -> str | None:
    global _CACHE_DIRTY
    with _CACHE_LOCK:
        rec = LLM_CACHE.get(key)
        if not rec:
            return None
        if _is_expired(rec):
            LLM_CACHE.pop(key, None)
            _CACHE_DIRTY = True
            incr("llm_cache_expired")
            return None
        rec["hits"] = int(rec.get("hits", 0)) + 1
        rec["last_used_at"] = _now_ts()
        return str(rec.get("response", ""))


def _cache_semantic_lookup(prompt: str, key: str) -> tuple[str | None, float]:
    normalized = _normalize_text(prompt)
    if not normalized:
        return None, 0.0

    with _CACHE_LOCK:
        _cleanup_expired_locked()
        items = list(LLM_CACHE.items())

    if len(items) > MAX_SEMANTIC_SCAN:
        items = sorted(
            items,
            key=lambda kv: (
                float(kv[1].get("last_used_at", 0.0)),
                int(kv[1].get("hits", 0)),
            ),
            reverse=True,
        )[:MAX_SEMANTIC_SCAN]

    best_key = None
    best_score = 0.0
    best_response = None

    for cand_key, rec in items:
        if cand_key == key:
            continue
        cand_norm = rec.get("normalized_prompt") or _normalize_text(str(rec.get("prompt", "")))
        if not cand_norm:
            continue

        len_diff = abs(len(cand_norm) - len(normalized))
        len_limit = int(max(len(cand_norm), len(normalized)) * 0.45)
        if len_diff > len_limit:
            continue

        score = _similar(normalized, cand_norm)
        if score > best_score:
            best_score = score
            best_key = cand_key
            best_response = str(rec.get("response", ""))

    if best_key and best_score >= SEMANTIC_CACHE_MIN_SIM and best_response:
        now = _now_ts()
        with _CACHE_LOCK:
            rec = LLM_CACHE.get(best_key, {})
            rec["hits"] = int(rec.get("hits", 0)) + 1
            rec["last_used_at"] = now
            LLM_CACHE[best_key] = rec

            LLM_CACHE[key] = {
                "key": key,
                "prompt": prompt,
                "normalized_prompt": normalized,
                "response": best_response,
                "created_at": now,
                "last_used_at": now,
                "hits": 1,
                "expires_at": now + CACHE_TTL_SEC,
            }
            global _CACHE_DIRTY
            _CACHE_DIRTY = True

        incr("llm_cache_semantic_hits")
        return best_response, best_score

    return None, best_score


def _cache_store(key: str, prompt: str, response: str) -> None:
    global _CACHE_DIRTY
    now = _now_ts()
    normalized = _normalize_text(prompt)
    with _CACHE_LOCK:
        LLM_CACHE[key] = {
            "key": key,
            "prompt": prompt,
            "normalized_prompt": normalized,
            "response": response,
            "created_at": now,
            "last_used_at": now,
            "hits": 1,
            "expires_at": now + CACHE_TTL_SEC,
        }
        _prune_cache_locked()
        _CACHE_DIRTY = True


def cache_stats() -> dict:
    with _CACHE_LOCK:
        _cleanup_expired_locked()
        total = len(LLM_CACHE)
        hits = sum(int(v.get("hits", 0)) for v in LLM_CACHE.values())
    return {"entries": total, "hits": hits, "ttl_sec": CACHE_TTL_SEC}


def _backoff_sleep(attempt: int) -> None:
    # Exponential backoff with jitter
    wait = min(BACKOFF_MAX_SEC, BACKOFF_BASE_SEC * (2 ** max(0, attempt - 1)) + random.uniform(0.0, 0.25))
    time.sleep(wait)


def ask(prompt: str, max_tokens: int = 100) -> str:
    incr("llm_requests")
    prompt = compress_prompt(prompt)
    key = _hash_prompt(prompt)

    exact = _cache_exact_lookup(key)
    if exact:
        incr("llm_cache_exact_hits")
        return exact

    semantic, sem_score = _cache_semantic_lookup(prompt, key)
    if semantic:
        print(f"  [cache] semantic hit ({sem_score:.2f})")
        save_cache()
        return semantic

    payload = {
        "model": MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "num_predict": max_tokens,
            "temperature": 0.0,
            "top_k": 10,
            "top_p": 0.5,
            "num_ctx": 1024,
        },
    }

    for attempt, timeout in enumerate(LLM_TIMEOUTS, 1):
        try:
            with timed("llm_request"):
                resp = _get_session().post(
                    f"{OLLAMA_URL}/api/generate",
                    json=payload,
                    timeout=(5, timeout),
                )
            if resp.status_code in (429, 500, 502, 503, 504):
                incr("llm_retryable_http")
                if attempt < len(LLM_TIMEOUTS):
                    _backoff_sleep(attempt)
                    continue

            resp.raise_for_status()
            result = resp.json().get("response", "").strip()
            if result:
                _cache_store(key, prompt, result)
                save_cache()
            return result

        except requests.exceptions.ConnectionError:
            incr("llm_connection_errors")
            print("  [!] Ollama not running. Run: ollama serve")
            raise

        except requests.exceptions.Timeout:
            incr("llm_timeouts")
            print(f"  [!] Timeout after {timeout}s (attempt {attempt}/{len(LLM_TIMEOUTS)})")
            if attempt == len(LLM_TIMEOUTS):
                return '{"verdict":"unverifiable","confidence":0.0,"reasoning":"Timeout"}'
            _backoff_sleep(attempt)

        except Exception as e:
            incr("llm_errors")
            print(f"  [!] Error: {e}")
            if attempt == len(LLM_TIMEOUTS):
                return ""
            _backoff_sleep(attempt)

    return ""


def parse_json(text: str):
    cleaned = re.sub(r"```(?:json)?", "", text).strip().rstrip("`").strip()
    for ch in ["[", "{"]:
        idx = cleaned.find(ch)
        if idx != -1:
            try:
                return json.loads(cleaned[idx:])
            except Exception:
                pass
    return None


def check_ollama() -> bool:
    try:
        resp = _get_session().get(f"{OLLAMA_URL}/api/tags", timeout=(2, 3))
        models = [m["name"] for m in resp.json().get("models", [])]
        return any("llama" in m for m in models)
    except Exception:
        return False


load_cache()
atexit.register(lambda: save_cache(force=True))
