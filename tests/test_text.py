from __future__ import annotations

from slop_score.text import Document, mask_text


def test_mask_preserves_length_and_newlines() -> None:
    text = "Intro.\n\n```python\nx = 'delve'\n```\n\nSee `delve()` at https://example.com/delve.\n"
    masked = mask_text(text)
    assert len(masked) == len(text)
    assert [i for i, c in enumerate(text) if c == "\n"] == [
        i for i, c in enumerate(masked) if c == "\n"
    ]
    assert "delve" not in masked
    assert "Intro." in masked


def test_mask_unterminated_fence_runs_to_end() -> None:
    masked = mask_text("Text.\n```\ncode delve\nmore\n")
    assert "delve" not in masked
    assert masked.startswith("Text.")


def test_mask_front_matter_comments_and_link_targets() -> None:
    text = "---\ntitle: Delve\n---\nRead [the guide](docs/delve.md). <!-- delve -->\n"
    masked = mask_text(text)
    assert "Delve" not in masked
    assert "delve" not in masked
    assert "the guide" in masked


def test_suppression_region_is_masked() -> None:
    text = (
        "Before.\n<!-- slop-score: off -->\nLet's delve.\n<!-- slop-score: on -->\nAfter delve.\n"
    )
    masked = mask_text(text)
    assert "Let's delve" not in masked
    assert "After delve." in masked


def test_sentence_split_respects_abbreviations() -> None:
    doc = Document("Use a tool, e.g. ruff. It is fast. Dr. Smith agrees!")
    assert [s.text for s in doc.sentences] == [
        "Use a tool, e.g. ruff.",
        "It is fast.",
        "Dr. Smith agrees!",
    ]


def test_blocks_classify_markdown_structure() -> None:
    text = (
        "# Title\n\nA paragraph\nthat wraps.\n\n- item one\n  continued\n- item two\n\n| a | b |\n"
    )
    doc = Document(text)
    kinds = [b.kind for b in doc.blocks]
    assert kinds == ["heading", "prose", "list_item", "list_item", "table"]
    para = doc.blocks[1]
    assert para.span.slice(text) == "A paragraph\nthat wraps."
    assert doc.blocks[2].span.slice(text) == "- item one\n  continued"


def test_sentences_skip_list_markers_and_mark_first_in_block() -> None:
    doc = Document("- First point. Second point.\n")
    first, second = doc.sentences
    assert first.text == "First point."
    assert first.first_in_block
    assert not second.first_in_block
    assert first.kind == "list_item"


def test_crlf_is_normalised() -> None:
    doc = Document("One line.\r\nTwo line.\r\n")
    assert "\r" not in doc.text


def test_per_100_words_uses_floor_for_short_text() -> None:
    doc = Document("just four words here")
    assert doc.word_count == 4
    assert doc.per_100_words(1) == 2.0  # 1 hit over the 50-word floor
