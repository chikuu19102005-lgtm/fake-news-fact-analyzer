"""
search.py
Search priority:
  1. SearXNG (local, fastest, best results)
  2. DuckDuckGo HTML scrape (reliable web results)
  3. DDG Instant API (limited, last resort)

DDG HTML is now #2 because it returns real web results unlike the instant API.
"""
import requests, os
from bs4 import BeautifulSoup

SEARXNG_URL = os.getenv("SEARXNG_URL", "http://localhost:8080")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}


def search(query: str, max_results: int = 5) -> list[dict]:
    """Try SearXNG → DDG HTML → DDG Instant in order."""
    results = _searxng(query, max_results)
    if results:
        return results
    results = _ddg_html(query, max_results)
    if results:
        return results
    return _ddg_instant(query, max_results)


def multi_search(queries: list[str], max_per_query: int = 4) -> list[dict]:
    seen, all_r = set(), []
    for q in queries[:3]:
        for r in search(q, max_per_query):
            url = r.get("url", "")
            if url and url not in seen:
                seen.add(url)
                all_r.append(r)
    return all_r


def check_searxng() -> bool:
    try:
        r = requests.get(SEARXNG_URL, timeout=2)
        return r.status_code == 200
    except Exception:
        return False


# ── 1. SearXNG ────────────────────────────────────────────────────────────────

def _searxng(query: str, n: int) -> list[dict]:
    try:
        r = requests.get(
            f"{SEARXNG_URL}/search",
            params={
                "q":        query,
                "format":   "json",
                "engines":  "google,bing,duckduckgo,wikipedia",
                "language": "en",
                "time_range": "",
                "safesearch": "0",
            },
            headers=HEADERS,
            timeout=8,
        )
        r.raise_for_status()
        data = r.json().get("results", [])
        out  = []
        for x in data[:n]:
            url     = x.get("url", "")
            title   = x.get("title", "")
            snippet = x.get("content", "") or x.get("snippet", "")
            if url and (title or snippet):
                out.append({
                    "title":   title,
                    "url":     url,
                    "snippet": snippet[:300],
                    "source":  "searxng",
                })
        return out
    except Exception as e:
        print(f"  [search] SearXNG failed: {e}")
        return []


# ── 2. DuckDuckGo HTML scrape (reliable) ─────────────────────────────────────

def _ddg_html(query: str, n: int) -> list[dict]:
    try:
        r = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query, "kl": "us-en"},
            headers=HEADERS,
            timeout=12,
        )
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        out  = []

        for div in soup.select(".result__body, .result"):
            if len(out) >= n:
                break
            t = div.select_one(".result__title a, .result__a")
            u = div.select_one(".result__url")
            s = div.select_one(".result__snippet")

            title   = t.get_text(strip=True) if t else ""
            url     = ""
            snippet = s.get_text(strip=True) if s else ""

            # Get real URL from href
            if t and t.get("href"):
                href = t["href"]
                # DDG wraps URLs — extract uddg param
                if "uddg=" in href:
                    import urllib.parse
                    parsed = urllib.parse.parse_qs(
                        urllib.parse.urlparse(href).query)
                    url = urllib.parse.unquote(
                        parsed.get("uddg", [""])[0])
                elif href.startswith("http"):
                    url = href

            if not url and u:
                url = u.get_text(strip=True)
                if not url.startswith("http"):
                    url = "https://" + url

            if url and (title or snippet):
                out.append({
                    "title":   title,
                    "url":     url,
                    "snippet": snippet[:300],
                    "source":  "ddg_html",
                })

        return out
    except Exception as e:
        print(f"  [search] DDG HTML failed: {e}")
        return []


# ── 3. DDG Instant API (last resort) ─────────────────────────────────────────

def _ddg_instant(query: str, n: int) -> list[dict]:
    try:
        r = requests.get(
            "https://api.duckduckgo.com/",
            params={
                "q":             query,
                "format":        "json",
                "no_html":       "1",
                "skip_disambig": "1",
            },
            headers=HEADERS,
            timeout=8,
        )
        r.raise_for_status()
        d   = r.json()
        out = []

        if d.get("AbstractText") and d.get("AbstractURL"):
            out.append({
                "title":   d.get("Heading", query),
                "url":     d["AbstractURL"],
                "snippet": d["AbstractText"][:300],
                "source":  "ddg_instant",
            })

        for t in d.get("RelatedTopics", []):
            if len(out) >= n:
                break
            items = t.get("Topics", [t])
            for sub in items:
                if len(out) >= n:
                    break
                url  = sub.get("FirstURL", "")
                text = sub.get("Text", "")
                if url and text:
                    out.append({
                        "title":   text.split(".")[0][:80],
                        "url":     url,
                        "snippet": text[:250],
                        "source":  "ddg_instant",
                    })
        return out
    except Exception as e:
        print(f"  [search] DDG instant failed: {e}")
        return []
