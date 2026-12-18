from app.knowledge.chunker import chunk_text


def test_chunk_text_empty_returns_empty_list() -> None:
    assert chunk_text("") == []
    assert chunk_text("   \n\n\t  ") == []


def test_chunk_text_short_text_returns_single_chunk() -> None:
    text = "Restart the worker pool if Kafka consumer lag exceeds 10,000 messages."
    chunks = chunk_text(text, chunk_size_tokens=300, overlap_tokens=50)

    assert len(chunks) == 1
    assert chunks[0] == text


def test_chunk_text_long_text_splits_with_overlap_and_preserves_words() -> None:
    paragraphs = [
        f"Paragraph {i}: " + " ".join(f"word_{i}_{j}" for j in range(45)) + "." for i in range(12)
    ]
    text = "\n\n".join(paragraphs)

    chunks = chunk_text(text, chunk_size_tokens=150, overlap_tokens=30)

    assert len(chunks) > 2
    original_words = set(text.split())
    for chunk in chunks:
        chunk_words = chunk.split()
        assert len(chunk_words) * 1.33 <= 150
        assert set(chunk_words).issubset(original_words)

    for prev_chunk, next_chunk in zip(chunks, chunks[1:], strict=False):
        prev_words = prev_chunk.split()
        next_words = next_chunk.split()
        overlap_len = next(
            (
                k
                for k in range(min(len(prev_words), len(next_words)), 0, -1)
                if prev_words[-k:] == next_words[:k]
            ),
            0,
        )
        assert overlap_len > 0
