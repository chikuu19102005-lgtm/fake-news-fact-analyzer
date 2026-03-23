"""
input_handler.py
URL pipeline:
  1. Fetch the URL → extract clean article text
  2. Extract all claims from article using LLM
  3. For each claim → search for that EXACT claim online
  4. Classify sources and verify
"""
import re, requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; FactCheckBot/1.0)"}


def fetch_url(url: str) -> str:
    """
    Fetch a URL and return clean article text.
    Targets article body, strips noise, returns up to 4000 chars.
    """
    resp = requests.get(url, headers=HEADERS, timeout=12)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    for tag in soup(["script","style","nav","footer","header",
                     "aside","form","noscript","iframe","button","menu"]):
        tag.decompose()

    # Get title/headline
    title = ""
    for sel in ["h1", "title", "[class*='headline']"]:
        el = soup.select_one(sel)
        if el:
            title = el.get_text(strip=True)
            break

    # Get article body
    paragraphs = []
    for sel in ["article", "main", "[class*='article-body']",
                "[class*='story-body']", "[class*='post-content']", "body"]:
        container = soup.select_one(sel)
        if container:
            for p in container.find_all(["p","li"]):
                txt = p.get_text(strip=True)
                if len(txt) > 40:
                    paragraphs.append(txt)
            if paragraphs:
                break

    parts = ([title] if title else []) + paragraphs
    text  = re.sub(r"\s+", " ", " ".join(parts)).strip()
    return text[:4000]


def chunk_long_text(text: str, max_chars: int = 2000) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    chunks, overlap, start = [], 200, 0
    while start < len(text):
        end = start + max_chars
        if end < len(text):
            for punct in [". ", ".\n", "! ", "? "]:
                idx = text.rfind(punct, start + max_chars//2, end)
                if idx != -1:
                    end = idx + 2
                    break
        chunks.append(text[start:end].strip())
        start = end - overlap
    return chunks