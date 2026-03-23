"""
search.py - SearXNG primary, DDG instant fallback. Fast.
"""
import requests, time, os
from bs4 import BeautifulSoup

SEARXNG_URL = os.getenv("SEARXNG_URL", "http://localhost:8080")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; FactCheckBot/1.0)"}

def search(query: str, max_results: int = 4) -> list[dict]:
    r = _searxng(query, max_results)
    if not r:
        r = _ddg_instant(query, max_results)
    if not r:
        r = _ddg_html(query, max_results)
    return r

def multi_search(queries: list[str], max_per_query: int = 3) -> list[dict]:
    seen, all_r = set(), []
    for q in queries[:2]:           # only 2 queries — faster
        for r in search(q, max_per_query):
            if r["url"] not in seen:
                seen.add(r["url"])
                all_r.append(r)
        time.sleep(0.2)
    return all_r

def check_searxng() -> bool:
    try:
        r = requests.get(SEARXNG_URL, timeout=2)
        return r.status_code == 200
    except Exception:
        return False

def _searxng(query: str, n: int) -> list[dict]:
    try:
        r = requests.get(
            f"{SEARXNG_URL}/search",
            params={"q": query, "format": "json",
                    "engines": "google,bing,duckduckgo", "language": "en"},
            headers=HEADERS, timeout=6,
        )
        r.raise_for_status()
        return [{"title": x.get("title",""), "url": x.get("url",""),
                 "snippet": x.get("content","")[:250], "source": "searxng"}
                for x in r.json().get("results", [])[:n]]
    except Exception:
        return []

def _ddg_instant(query: str, n: int) -> list[dict]:
    try:
        r = requests.get("https://api.duckduckgo.com/",
            params={"q": query, "format": "json",
                    "no_html": "1", "skip_disambig": "1"},
            headers=HEADERS, timeout=6)
        d = r.json()
        out = []
        if d.get("AbstractText") and d.get("AbstractURL"):
            out.append({"title": d.get("Heading", query),
                        "url": d["AbstractURL"],
                        "snippet": d["AbstractText"][:250],
                        "source": "ddg"})
        for t in d.get("RelatedTopics", []):
            if len(out) >= n: break
            for sub in t.get("Topics", [t]):
                if len(out) >= n: break
                url = sub.get("FirstURL",""); text = sub.get("Text","")
                if url and text:
                    out.append({"title": text.split(".")[0][:70],
                                "url": url, "snippet": text[:220],
                                "source": "ddg"})
        return out
    except Exception:
        return []

def _ddg_html(query: str, n: int) -> list[dict]:
    try:
        r = requests.post("https://html.duckduckgo.com/html/",
            data={"q": query, "kl": "us-en"},
            headers=HEADERS, timeout=10)
        soup = BeautifulSoup(r.text, "html.parser")
        out = []
        for div in soup.select(".result")[:n]:
            t = div.select_one(".result__title")
            u = div.select_one(".result__url")
            s = div.select_one(".result__snippet")
            title   = t.get_text(strip=True) if t else ""
            url     = u.get_text(strip=True) if u else ""
            snippet = s.get_text(strip=True) if s else ""
            if not url.startswith("http"): url = "https://" + url
            if title or snippet:
                out.append({"title": title,"url": url,
                            "snippet": snippet,"source": "ddg_html"})
        return out
    except Exception:
        return []