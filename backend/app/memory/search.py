import re
from collections import Counter

_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    return [token for token in _WORD.findall(text.lower()) if len(token) > 1]


def relevance_score(query: str, text: str) -> float:
    """Return a small, deterministic keyword relevance score."""
    query_tokens = set(tokenize(query))
    if not query_tokens:
        return 0.0

    counts = Counter(tokenize(text))
    matched = sum(1 for token in query_tokens if counts[token])
    if matched == 0:
        return 0.0

    coverage = matched / len(query_tokens)
    exact = 1.0 if query.strip().lower() in text.lower() else 0.0
    return round(coverage * 10 + exact, 4)


def snippet(text: str, query: str, *, width: int = 240) -> str:
    """Return a bounded excerpt centred on the first matching token."""
    collapsed = " ".join(text.split())
    if len(collapsed) <= width:
        return collapsed

    lowered = collapsed.lower()
    positions = [lowered.find(token) for token in tokenize(query)]
    positions = [position for position in positions if position >= 0]
    start = max(0, min(positions) - width // 4) if positions else 0
    excerpt = collapsed[start : start + width]
    prefix = "…" if start else ""
    suffix = "…" if start + width < len(collapsed) else ""
    return f"{prefix}{excerpt}{suffix}"
