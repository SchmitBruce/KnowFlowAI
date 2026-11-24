from app.models.schemas import ChatResponse, SourceChunk

ENTRY = SourceChunk(
    document_id="doc-1",
    document_name="policy.pdf",
    page=2,
    chunk_index=3,
    text_snippet="retention is 30 days",
)


def test_chat_response_sources_are_isolated_between_instances() -> None:
    first = ChatResponse(response="first", conversation_id="1")
    second = ChatResponse(response="second", conversation_id="2")

    first.sources.append(ENTRY)

    assert second.sources == []


def test_source_chunk_keeps_unknown_pages_as_none() -> None:
    """A DOCX has no page numbers; ``None`` must not be coerced to page 1."""
    source = SourceChunk(
        document_id="doc-2",
        document_name="checklist.docx",
        chunk_index=0,
        text_snippet="release gate",
    )

    assert source.page is None
