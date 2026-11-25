from app.chunking.page_chunker import Chunk, chunk_pages, split_text
from app.parsers.base import PageText


def test_short_pages_are_not_merged_into_one_chunk() -> None:
    """Regression: the baseline merged two short pages and cited page 1 for both."""
    pages = [
        PageText(page_number=1, text="Retention is 400 days."),
        PageText(page_number=2, text="Access control requires authentication."),
    ]

    chunks = chunk_pages(pages, chunk_size=1000, chunk_overlap=200)

    assert chunks == [
        Chunk(text="Retention is 400 days.", page_number=1, chunk_index=0),
        Chunk(
            text="Access control requires authentication.",
            page_number=2,
            chunk_index=1,
        ),
    ]


def test_chunk_index_increments_across_the_whole_document() -> None:
    pages = [PageText(page_number=number, text=f"Text on page {number}.") for number in range(1, 4)]

    chunks = chunk_pages(pages, chunk_size=1000, chunk_overlap=0)

    assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2]


def test_long_page_is_split_but_stays_on_its_page() -> None:
    text = "\n\n".join(
        f"Sentence number {number} explains one requirement." for number in range(60)
    )
    pages = [PageText(page_number=7, text=text)]

    chunks = chunk_pages(pages, chunk_size=200, chunk_overlap=20)

    assert len(chunks) > 1
    assert {chunk.page_number for chunk in chunks} == {7}


def test_blank_pages_produce_no_chunks() -> None:
    pages = [
        PageText(page_number=1, text="Real content."),
        PageText(page_number=2, text="   "),
        PageText(page_number=3, text="More content."),
    ]

    chunks = chunk_pages(pages, chunk_size=1000, chunk_overlap=0)

    assert [chunk.page_number for chunk in chunks] == [1, 3]
    assert [chunk.chunk_index for chunk in chunks] == [0, 1]


def test_pages_without_pagination_keep_unknown_page_number() -> None:
    chunks = chunk_pages(
        [PageText(page_number=None, text="Word document text.")],
        chunk_size=1000,
        chunk_overlap=0,
    )

    assert chunks == [Chunk(text="Word document text.", page_number=None, chunk_index=0)]


def test_split_text_returns_short_text_unchanged() -> None:
    assert split_text("short", chunk_size=100, chunk_overlap=10) == ["short"]


def test_text_without_sentence_boundaries_respects_the_chunk_size() -> None:
    """Regression: a run-on page produced chunks twice the configured size.

    Neither paragraph nor sentence splitting can shorten a single boundary-less
    run of text, so the windowing pass has to cap it.
    """
    chunks = split_text("a" * 3000, chunk_size=1000, chunk_overlap=200)

    assert len(chunks) > 1
    assert max(len(chunk) for chunk in chunks) <= 1000


def test_cjk_pages_split_on_full_width_stops() -> None:
    """Chinese text has no space after its stop marks, so the CJK boundary is needed."""
    sentence = "这是一段用来验证中文断句的说明文字。"
    text = sentence * 80

    chunks = split_text(text, chunk_size=200, chunk_overlap=0)

    assert len(chunks) > 1
    assert all(len(chunk) <= 200 for chunk in chunks)
    assert all(chunk.endswith("。") for chunk in chunks)


def test_hard_split_keeps_text_that_fits_in_one_chunk() -> None:
    """The windowing pass must not fragment content the boundary pass already fits."""
    text = "First paragraph.\n\nSecond paragraph."

    assert split_text(text, chunk_size=1000, chunk_overlap=200) == [text]

