"""
content_summary.py
Generates a short 2-line summary of what the input text/article is about.
Uses Llama 3.2 locally — no cloud needed.
"""
from llm import ask


def summarize_content(text: str, input_type: str = "text") -> str:
    """
    Returns a 1-2 sentence summary of what the content is about.
    Fast — uses max_tokens=80.
    """
    label = "article" if input_type == "url" else "text"
    prompt = (
        f'Summarize what this {label} is about in 1-2 sentences. '
        f'Be specific — mention the topic, key subject, and context. '
        f'No opinions. Plain English.\n\n'
        f'Text: {text[:1200]}'
    )
    try:
        result = ask(prompt, max_tokens=100).strip()
        # Clean up any JSON artifacts from the model
        result = result.strip('"').strip("'").strip()
        if result and len(result) > 10:
            return result
    except Exception:
        pass

    # Fallback: use first 2 sentences of the text
    sentences = [s.strip() for s in text.split(".") if len(s.strip()) > 20]
    if sentences:
        return ". ".join(sentences[:2]) + "."
    return "No summary available."