"""
llm.py - Fast local Llama via Ollama
Uses llama3.2 (2GB, much faster than llama3 4.7GB)
"""
import requests, time, re, json, os

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL      = os.getenv("OLLAMA_MODEL", "llama3.2")   # 2GB, 3x faster than llama3

def ask(prompt: str, max_tokens: int = 150) -> str:
    payload = {
        "model":  MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "num_predict": max_tokens,
            "temperature": 0.0,        # deterministic = faster
            "top_k": 10,               # fewer candidates = faster
            "top_p": 0.5,
            "num_ctx": 1024,           # small context window = faster
        },
    }
    for attempt in range(1, 3):
        try:
            resp = requests.post(
                f"{OLLAMA_URL}/api/generate",
                json=payload, timeout=60
            )
            resp.raise_for_status()
            return resp.json().get("response", "").strip()
        except requests.exceptions.ConnectionError:
            print("  [!] Ollama not running. Run: ollama serve")
            raise
        except requests.exceptions.Timeout:
            print(f"  [!] Timeout attempt {attempt}/2")
            if attempt == 2: raise
            time.sleep(1)
        except Exception as e:
            print(f"  [!] Error: {e}")
            if attempt == 2: raise
            time.sleep(1)
    return ""

def parse_json(text: str):
    cleaned = re.sub(r"```(?:json)?", "", text).strip().rstrip("`").strip()
    # find first [ or {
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
        resp = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        models = [m["name"] for m in resp.json().get("models", [])]
        return any("llama" in m for m in models)
    except Exception:
        return False