"""Shared text statistics and lexicon-based sentiment used by all five POCs."""
import re

POSITIVE = {
    "good", "great", "excellent", "amazing", "love", "happy", "fantastic",
    "wonderful", "best", "awesome", "nice", "enjoy", "perfect", "brilliant",
}
NEGATIVE = {
    "bad", "terrible", "awful", "hate", "sad", "worst", "horrible",
    "poor", "boring", "angry", "disappointing", "broken", "ugly", "slow",
}
WORD_PATTERN = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*", re.UNICODE)


def analyze(text: str) -> dict:
    """Return code-point character count, Unicode word count, and sentiment."""
    words = WORD_PATTERN.findall(text.casefold())
    positive_hits = sum(word in POSITIVE for word in words)
    negative_hits = sum(word in NEGATIVE for word in words)
    sentiment_score = positive_hits - negative_hits
    sentiment = (
        "positive" if sentiment_score > 0
        else "negative" if sentiment_score < 0
        else "neutral"
    )

    return {
        "characters": len(text),
        "words": len(words),
        "positive_hits": positive_hits,
        "negative_hits": negative_hits,
        "sentiment_score": sentiment_score,
        "sentiment": sentiment,
    }
