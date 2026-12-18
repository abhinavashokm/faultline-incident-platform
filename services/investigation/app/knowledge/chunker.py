import re

from app.core.constants import (
    DEFAULT_CHUNK_OVERLAP_TOKENS,
    DEFAULT_CHUNK_SIZE_TOKENS,
    TOKENS_PER_WORD_ESTIMATE,
)

_PARAGRAPH_OR_HEADING_RE = re.compile(r"\n\s*\n|(?=\n#{1,6}\s+)")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def _estimate_tokens(text: str) -> float:
    """Approximate token count from whitespace-delimited word count."""
    return len(text.split()) * TOKENS_PER_WORD_ESTIMATE


def _max_words_for_tokens(tokens: int) -> int:
    return max(1, int(tokens / TOKENS_PER_WORD_ESTIMATE))


def _split_long_section(section: str, max_words: int) -> list[str]:
    """Split an oversized section by sentences, falling back to word groups."""
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(section) if s.strip()]
    pieces: list[str] = []

    for sentence in sentences:
        words = sentence.split()
        if len(words) <= max_words:
            pieces.append(sentence)
            continue

        for start in range(0, len(words), max_words):
            pieces.append(" ".join(words[start : start + max_words]))

    return pieces


def _split_into_pieces(text: str, chunk_size_tokens: int) -> list[str]:
    normalized = text.replace("\r\n", "\n").strip()
    if not normalized:
        return []

    max_words = _max_words_for_tokens(chunk_size_tokens)
    raw_sections = [s.strip() for s in _PARAGRAPH_OR_HEADING_RE.split(normalized) if s.strip()]

    pieces: list[str] = []
    for section in raw_sections:
        if len(section.split()) <= max_words:
            pieces.append(section)
        else:
            pieces.extend(_split_long_section(section, max_words))
    return pieces


def chunk_text(
    text: str,
    chunk_size_tokens: int = DEFAULT_CHUNK_SIZE_TOKENS,
    overlap_tokens: int = DEFAULT_CHUNK_OVERLAP_TOKENS,
) -> list[str]:
    """Split text into overlapping chunks without cutting inside a word."""
    if chunk_size_tokens <= 0:
        raise ValueError("chunk_size_tokens must be positive")
    if overlap_tokens < 0:
        raise ValueError("overlap_tokens must be non-negative")
    if overlap_tokens >= chunk_size_tokens:
        raise ValueError("overlap_tokens must be smaller than chunk_size_tokens")

    pieces = _split_into_pieces(text, chunk_size_tokens)
    if not pieces:
        return []

    max_words = _max_words_for_tokens(chunk_size_tokens)
    target_overlap_words = int(overlap_tokens / TOKENS_PER_WORD_ESTIMATE)

    chunks: list[str] = []
    current_words: list[str] = []

    for piece in pieces:
        piece_words = piece.split()
        if not current_words:
            current_words = piece_words
            continue

        if len(current_words) + len(piece_words) <= max_words:
            current_words.extend(piece_words)
            continue

        chunks.append(" ".join(current_words))

        if target_overlap_words > 0:
            allowed_overlap = min(target_overlap_words, max(0, max_words - len(piece_words)))
            overlap = current_words[-allowed_overlap:] if allowed_overlap > 0 else []
        else:
            overlap = []

        current_words = [*overlap, *piece_words]

    if current_words:
        chunks.append(" ".join(current_words))

    return chunks
