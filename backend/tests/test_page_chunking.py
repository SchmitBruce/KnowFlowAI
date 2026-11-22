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
