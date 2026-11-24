"""Vector store isolation tests (KF-001).

These run against a real ChromaDB client on a temporary directory instead of a
mock, because the bug being pinned down lives in the metadata filter that is
sent to Chroma. A stub collection would happily accept any filter and prove
nothing.
"""

from __future__ import annotations

from pathlib import Path

import chromadb
import pytest
from chromadb.config import Settings as ChromaSettings

from app.core.config import Settings
from app.parsers.base import PageText, ParsedDocument
from app.services.document_processor import DocumentProcessor

OWNER_A = "11111111-1111-1111-1111-111111111111"
OWNER_B = "22222222-2222-2222-2222-222222222222"
DOC_A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
DOC_B = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"

DOCUMENTS = {
    "alpha.pdf": "alpha retention policy",
    "beta.pdf": "beta release checklist",
}


class StubParser:
    def __init__(self, text: str) -> None:
        self.text = text

    def parse(self, file_path: Path) -> ParsedDocument:
        return ParsedDocument(pages=(PageText(page_number=1, text=self.text),))


class StubRegistry:
    def resolve(self, filename: str) -> StubParser:
        return StubParser(DOCUMENTS[filename])


def fake_embedding(text: str) -> list[float]:
    """Deterministic embedding so distances are meaningful without a model."""
    lowered = text.lower()
    return [
        1.0 if "alpha" in lowered else 0.0,
        1.0 if "beta" in lowered else 0.0,
        0.1,
    ]


@pytest.fixture
def processor(tmp_path: Path) -> DocumentProcessor:
    settings = Settings(
        _env_file=None,
        google_api_key=None,
        openai_api_key=None,
        chroma_dir=tmp_path / "chroma",
    )
    client = chromadb.PersistentClient(
        path=str(tmp_path / "chroma"),
        settings=ChromaSettings(anonymized_telemetry=False),
    )
    instance = DocumentProcessor(settings=settings, client=client, registry=StubRegistry())
    instance.get_embedding = fake_embedding  # type: ignore[method-assign]
    return instance


def _index(processor: DocumentProcessor, filename: str, document_id: str, owner: str) -> None:
    processor.index_document(
        Path(filename),
        filename,
        document_id,
        owner_id=owner,
    )


@pytest.fixture
def two_tenants(processor: DocumentProcessor) -> DocumentProcessor:
    _index(processor, "alpha.pdf", DOC_A, OWNER_A)
    _index(processor, "beta.pdf", DOC_B, OWNER_B)
    return processor


def test_chunks_record_the_owning_user(two_tenants: DocumentProcessor) -> None:
    stored = two_tenants.collection.get()
    owners = {metadata["owner_id"] for metadata in stored["metadatas"] or []}

    assert owners == {OWNER_A, OWNER_B}


def test_search_returns_the_metadata_needed_for_citations(
    two_tenants: DocumentProcessor,
) -> None:
    hit = two_tenants.search_documents("alpha", owner_id=OWNER_A)[0]

    assert hit.metadata["document_id"] == DOC_A
    assert hit.metadata["owner_id"] == OWNER_A
    assert hit.metadata["filename"] == "alpha.pdf"
    assert hit.metadata["page_number"] == 1
    assert hit.metadata["chunk_index"] == 0
    assert hit.distance is not None


def test_search_never_returns_another_users_chunks(two_tenants: DocumentProcessor) -> None:
    results = two_tenants.search_documents("alpha", owner_id=OWNER_A)

    assert results
    assert all("beta" not in hit.text for hit in results)


def test_foreign_document_id_cannot_be_used_as_a_scope_shortcut(
    two_tenants: DocumentProcessor,
) -> None:
    """Passing another tenant's document id must return nothing, not their text."""
    results = two_tenants.search_documents(
        "beta",
        document_id=DOC_B,
        owner_id=OWNER_A,
    )

    assert results == []


def test_fallback_chunks_are_owner_scoped(two_tenants: DocumentProcessor) -> None:
    own_chunks = two_tenants.list_chunks(owner_id=OWNER_A, limit=10)
    foreign_scope = two_tenants.list_chunks(
        owner_id=OWNER_A,
        document_id=DOC_B,
        limit=10,
    )

    assert [hit.text for hit in own_chunks] == ["alpha retention policy"]
    assert foreign_scope == []


def test_search_returns_nothing_for_an_empty_collection(processor: DocumentProcessor) -> None:
    assert processor.search_documents("alpha", owner_id=OWNER_A) == []


def test_search_clamps_the_requested_result_count(two_tenants: DocumentProcessor) -> None:
    """Asking for more results than exist must not raise a Chroma error."""
    results = two_tenants.search_documents("alpha", n_results=50, owner_id=OWNER_A)

    assert len(results) == 1
