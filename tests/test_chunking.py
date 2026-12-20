import numpy as np
import pytest

from app.ingestion.chunking import (
    chunk_document,
    fixed_size_chunks,
    semantic_chunks,
    sentence_chunks,
    split_sentences,
)
from app.ingestion.schemas import Block, FileType, ParsedDocument

# --- sentence splitting -----------------------------------------------------


def test_split_sentences_handles_abbreviations_initials_and_decimals():
    text = "Dr. Rivera met J. Doe at 3.5 p.m. today. It went well! Was it useful? Yes, e.g. This works."
    assert split_sentences(text) == [
        "Dr. Rivera met J. Doe at 3.5 p.m. today.",
        "It went well!",
        "Was it useful?",
        "Yes, e.g. This works.",
    ]


def test_line_breaks_end_sentences():
    assert split_sentences("Tool | Use\nQdrant | Vectors") == ["Tool | Use", "Qdrant | Vectors"]


# --- fixed ----------------------------------------------------------------------


def test_fixed_chunks_overlap_and_track_page_ranges():
    blocks = [Block("a b c d e", page=1), Block("f g h", page=2)]
    chunks = fixed_size_chunks(blocks, chunk_size=4, overlap=1)
    assert [c.text for c in chunks] == ["a b c d", "d e f g", "g h"]
    assert [(c.page_start, c.page_end) for c in chunks] == [(1, 1), (1, 2), (2, 2)]
    assert [c.chunk_index for c in chunks] == [0, 1, 2]


def test_fixed_chunks_without_overlap_partition_the_text():
    blocks = [Block(" ".join(f"w{i}" for i in range(10)))]
    chunks = fixed_size_chunks(blocks, chunk_size=5, overlap=0)
    assert " ".join(c.text for c in chunks) == blocks[0].text


@pytest.mark.parametrize("size,overlap", [(0, 0), (5, 5), (5, -1)])
def test_invalid_sizes_raise(size, overlap):
    with pytest.raises(ValueError):
        fixed_size_chunks([Block("x")], size, overlap)
    with pytest.raises(ValueError):
        sentence_chunks([Block("x")], size, overlap)


# --- sentence-aware ------------------------------------------------------------------


def test_sentence_chunks_never_split_sentences_and_respect_size():
    text = "One two three. Four five six. Seven eight nine. Ten eleven twelve."
    chunks = sentence_chunks([Block(text, page=1)], chunk_size=6, overlap=0)
    assert [c.text for c in chunks] == ["One two three. Four five six.", "Seven eight nine. Ten eleven twelve."]


def test_sentence_overlap_repeats_whole_trailing_sentences():
    text = "A1 a2 a3. B1 b2 b3. C1 c2 c3. D1 d2 d3."
    chunks = sentence_chunks([Block(text)], chunk_size=6, overlap=3)
    assert [c.text for c in chunks] == ["A1 a2 a3. B1 b2 b3.", "B1 b2 b3. C1 c2 c3.", "C1 c2 c3. D1 d2 d3."]


def test_sentence_chunks_break_at_section_changes_without_overlap():
    blocks = [Block("Leave is 18 days.", section="Leave"), Block("Encrypt laptops.", section="Security")]
    chunks = sentence_chunks(blocks, chunk_size=100, overlap=10)
    assert [(c.section, c.text) for c in chunks] == [("Leave", "Leave is 18 days."), ("Security", "Encrypt laptops.")]


def test_overlong_sentence_is_split_by_words():
    long = " ".join(f"w{i}" for i in range(12))
    chunks = sentence_chunks([Block(long)], chunk_size=5, overlap=0)
    assert all(c.n_words <= 5 for c in chunks)
    assert " ".join(c.text for c in chunks) == long


def test_sentence_chunks_span_pages_when_chunk_is_small():
    blocks = [Block("End of page one.", page=1), Block("Start of page two.", page=2)]
    (chunk,) = sentence_chunks(blocks, chunk_size=50, overlap=0)
    assert (chunk.page_start, chunk.page_end) == (1, 2)


def test_sentence_chunks_break_at_page_once_half_full():
    blocks = [Block("One two three four five six.", page=1), Block("Seven eight.", page=2)]
    chunks = sentence_chunks(blocks, chunk_size=10, overlap=4)
    assert [(c.page_start, c.page_end) for c in chunks] == [(1, 1), (2, 2)]
    assert chunks[1].text == "Seven eight."  # no overlap carried across the page break


# --- semantic --------------------------------------------------------------------------

TOPIC_A = ["Cats purr softly.", "Cats chase mice.", "Cats sleep a lot."]
TOPIC_B = ["Stocks fell sharply.", "Markets closed lower.", "Investors sold bonds."]


def fake_embed(texts: list[str]) -> np.ndarray:
    """Topic A points along x and topic B along y: a clear, known topic change."""
    return np.array([[1.0, 0.0] if "Cats" in t else [0.0, 1.0] for t in texts])


def test_semantic_chunks_split_at_topic_shift():
    blocks = [Block(" ".join(TOPIC_A + TOPIC_B))]
    chunks = semantic_chunks(blocks, fake_embed, max_size=100, min_size=0, buffer=0)
    assert [c.text for c in chunks] == [" ".join(TOPIC_A), " ".join(TOPIC_B)]
    assert all(c.strategy == "semantic" for c in chunks)


def test_semantic_chunks_respect_max_size():
    blocks = [Block(" ".join(TOPIC_A * 4))]  # one topic, 36 words
    chunks = semantic_chunks(blocks, fake_embed, max_size=10, min_size=0, buffer=0)
    assert all(c.n_words <= 10 for c in chunks)


def test_semantic_small_chunks_are_merged():
    blocks = [Block(" ".join(TOPIC_A + TOPIC_B))]
    chunks = semantic_chunks(blocks, fake_embed, max_size=100, min_size=20, buffer=0)
    assert len(chunks) == 1  # the second 9-word group is below min_size, so it is merged


def test_chunk_document_dispatch_and_semantic_requires_embedder():
    doc = ParsedDocument(FileType.TXT, [Block("Alpha beta. Gamma delta.")])
    assert chunk_document(doc, "fixed", 3, 0)[0].strategy == "fixed"
    assert chunk_document(doc, "sentence", 3, 0)[0].strategy == "sentence"
    with pytest.raises(ValueError, match="embed_fn"):
        chunk_document(doc, "semantic", 3, 0)
    with pytest.raises(ValueError):
        chunk_document(doc, "paragraph", 3, 0)
