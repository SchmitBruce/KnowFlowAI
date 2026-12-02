from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.core.config import Settings
from app.services.document_processor import DocumentProcessor

FileFactory = Callable[..., Path]
OWNER_ID = "33333333-3333-3333-3333-333333333333"


class StubCollection:
    """Capture the vectors and metadata DocumentProcessor writes."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def add(self, **kwargs: Any) -> None:
        self.calls.append(kwargs)


@pytest.fixture
def captured_client_kwargs(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Intercept chromadb.PersistentClient and record the arguments we pass."""
    chromadb = pytest.importorskip("chromadb")
    captured: dict[str, Any] = {}

    def fake_persistent_client(**kwargs: Any) -> Any:
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(chromadb, "PersistentClient", fake_persistent_client)
    return captured


def test_vector_store_client_disables_telemetry_by_default(
    captured_client_kwargs: dict[str, Any],
) -> None:
    processor = DocumentProcessor(settings=Settings(_env_file=None))

    assert processor.client is not None
    assert captured_client_kwargs["settings"].anonymized_telemetry is False


def test_vector_store_client_honours_telemetry_setting(
    captured_client_kwargs: dict[str, Any],
) -> None:
    processor = DocumentProcessor(
        settings=Settings(_env_file=None, chroma_anonymized_telemetry=True)
    )

    assert processor.client is not None
    assert captured_client_kwargs["settings"].anonymized_telemetry is True


def test_vector_store_client_uses_configured_path(captured_client_kwargs: dict[str, Any]) -> None:
    settings = Settings(_env_file=None)
    processor = DocumentProcessor(settings=settings)

    assert processor.client is not None
    assert captured_client_kwargs["path"] == str(settings.chroma_dir)


def test_unsupported_suffix_raises_instead_of_indexing_empty_text(tmp_path: Path) -> None:
    processor = DocumentProcessor(settings=Settings(_env_file=None))
    stray = tmp_path / "notes.txt"
    stray.write_text("hello", encoding="utf-8")

    with pytest.raises(ValueError, match="不支持的文件类型"):
        processor.process_document(stray, "notes.txt", owner_id=OWNER_ID)


def test_process_document_records_real_page_numbers(
    make_pdf: FileFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collection = StubCollection()
    processor = DocumentProcessor(
        settings=Settings(_env_file=None),
        client=object(),
        collection=collection,
    )
    monkeypatch.setattr(processor, "get_embedding", lambda text: [0.1, 0.2])
    pdf_path = make_pdf(["First page retention fact.", "Second page access fact."])

    document_id = processor.process_document(pdf_path, "policy.pdf", owner_id=OWNER_ID)

    assert collection.calls
    call = collection.calls[0]
    assert call["documents"] == ["First page retention fact.", "Second page access fact."]
    assert call["ids"] == [f"{document_id}_0", f"{document_id}_1"]
    metadatas = call["metadatas"]
    assert [metadata["page_number"] for metadata in metadatas] == [1, 2]
    assert [metadata["chunk_index"] for metadata in metadatas] == [0, 1]
    assert {metadata["document_id"] for metadata in metadatas} == {document_id}
    assert {metadata["owner_id"] for metadata in metadatas} == {OWNER_ID}


def test_process_document_omits_page_number_for_unpaginated_docx(
    make_docx: FileFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collection = StubCollection()
    processor = DocumentProcessor(
        settings=Settings(_env_file=None),
        client=object(),
        collection=collection,
    )
    monkeypatch.setattr(processor, "get_embedding", lambda text: [0.1, 0.2])
    docx_path = make_docx(["Release checklist", "Every release must pass the gate."])

    processor.process_document(docx_path, "checklist.docx", owner_id=OWNER_ID)

    metadata = collection.calls[0]["metadatas"][0]
    assert "page_number" not in metadata
    assert metadata["filename"] == "checklist.docx"


class FakeVectorCollection:
    """Stand-in for the Chroma collection covering both read paths."""

    def __init__(
        self,
        documents: list[str],
        metadatas: list[dict[str, Any]],
        embeddings: list[list[float]] | None = None,
    ) -> None:
        self._documents = documents
        self._metadatas = metadatas
        self._embeddings = embeddings or []
        self.get_kwargs: dict[str, Any] | None = None
        self.query_kwargs: dict[str, Any] | None = None

    def _matching(self, where: dict[str, Any] | None) -> list[int]:
        """Indices whose metadata satisfies a minimal Chroma where filter."""
        if not where:
            return list(range(len(self._documents)))

        if "$and" in where:
            return [
                index
                for index in range(len(self._documents))
                if all(
                    self._matching_clause(self._metadatas[index], clause)
                    for clause in where["$and"]
                )
            ]
        return [
            index
            for index in range(len(self._documents))
            if self._matching_clause(self._metadatas[index], where)
        ]

    @staticmethod
    def _matching_clause(metadata: dict[str, Any], clause: dict[str, Any]) -> bool:
        return all(metadata.get(key) == value for key, value in clause.items())

    def count(self) -> int:
        return len(self._documents)

    def get(self, **kwargs: Any) -> dict[str, Any]:
        self.get_kwargs = kwargs
        indices = self._matching(kwargs.get("where"))
        return {
            "ids": [f"chunk-{index}" for index in indices],
            "documents": [self._documents[index] for index in indices],
            "metadatas": [self._metadatas[index] for index in indices],
            "embeddings": [
                self._embeddings[index]
                for index in indices
                if index < len(self._embeddings)
            ],
        }

    def query(self, **kwargs: Any) -> dict[str, Any]:
        self.query_kwargs = kwargs
        return {
            "documents": [list(self._documents)],
            "metadatas": [list(self._metadatas)],
            "distances": [[0.0] * len(self._documents)],
        }


def _keyword_processor(collection: FakeVectorCollection) -> DocumentProcessor:
    # No API keys and no local model, so get_embedding() returns zeros — the
    # exact configuration that previously ranked by reverse insertion order.
    processor = DocumentProcessor(
        settings=Settings(_env_file=None),
        client=object(),
        collection=collection,
    )
    # CI installs sentence-transformers, so mark the lazy loader as finished
    # with no model to stop it from loading real embeddings and breaking the
    # zero-vector premise of these tests.
    processor._local_embedding_initialized = True
    processor._local_embedding_model = None
    return processor


def _deck_metadata(index: int, page: int) -> dict[str, Any]:
    return {
        "document_id": "deck-1",
        "owner_id": OWNER_ID,
        "filename": "deck.pptx",
        "chunk_index": index,
        "page_number": page,
    }


def test_zero_vector_search_ranks_matching_chunks_first() -> None:
    slides = [
        ("封面：星河迷你商城", 1),
        ("技术特点 JWT 认证与角色授权", 11),
        ("界面展示：商城首页", 17),
        ("总结与展望", 28),
    ]
    collection = FakeVectorCollection(
        [text for text, _ in slides],
        [_deck_metadata(index, page) for index, (_, page) in enumerate(slides)],
    )
    processor = _keyword_processor(collection)

    hits = processor.search_documents(
        "JWT 认证是怎么做的",
        document_id="deck-1",
        owner_id=OWNER_ID,
    )

    assert collection.query_kwargs is None  # zero vectors never reach ranking
    assert collection.get_kwargs["where"] == {
        "$and": [{"owner_id": OWNER_ID}, {"document_id": "deck-1"}]
    }
    # Only slide 11 matches; the zero-score ties keep document order
    # (cover first), never reverse insertion order.
    assert [hit.metadata["page_number"] for hit in hits] == [11, 1, 17, 28]
    assert all(hit.distance is None for hit in hits)


def test_zero_vector_search_without_matches_keeps_document_order() -> None:
    slides = [("第八页内容", 8), ("第二页内容", 2), ("第五页内容", 5)]
    collection = FakeVectorCollection(
        [text for text, _ in slides],
        [_deck_metadata(index, page) for index, (_, page) in enumerate(slides)],
    )
    processor = _keyword_processor(collection)

    hits = processor.search_documents(
        "完全无关的查询词",
        document_id="deck-1",
        owner_id=OWNER_ID,
    )

    # Ties (score 0) must keep ascending document order, not reverse
    # insertion order — the opening pages have to stay reachable.
    assert [hit.metadata["chunk_index"] for hit in hits] == [0, 1, 2]


def test_zero_vector_search_limits_results_and_prefers_document_order() -> None:
    texts = [
        "库存只有一次提到",
        "第二页讲订单",
        "第三页讲订单",
        "库存库存库存，这一页讲库存最多次",
        "第五页讲订单",
        "第六页讲订单",
    ]
    metadatas = [_deck_metadata(index, index + 1) for index in range(6)]
    collection = FakeVectorCollection(texts, metadatas)
    processor = _keyword_processor(collection)

    hits = processor.search_documents(
        "库存",
        n_results=2,
        document_id="deck-1",
        owner_id=OWNER_ID,
    )

    assert [hit.metadata["chunk_index"] for hit in hits] == [3, 0]
    assert len(hits) == 2


def test_nonzero_embedding_with_real_stored_vectors_uses_vector_query() -> None:
    collection = FakeVectorCollection(["chunk"], [_deck_metadata(0, 1)])
    processor = _keyword_processor(collection)

    from unittest.mock import patch

    with patch.object(processor, "get_embedding", return_value=[0.1, 0.2]):
        hits = processor.search_documents("anything", owner_id=OWNER_ID)

    assert collection.query_kwargs is not None
    assert len(hits) == 1
    assert hits[0].distance == 0.0


def test_nonzero_query_embedding_falls_back_when_stored_vectors_are_zero() -> None:
    # Embeddings were configured after indexing: the query vector is real but
    # every stored chunk is zero-filled, so distances are meaningless again.
    collection = FakeVectorCollection(
        ["chunk"],
        [_deck_metadata(0, 1)],
        embeddings=[[0.0, 0.0]],
    )
    processor = _keyword_processor(collection)

    from unittest.mock import patch

    with patch.object(processor, "get_embedding", return_value=[0.1, 0.2]):
        hits = processor.search_documents("chunk", owner_id=OWNER_ID)

    assert collection.query_kwargs is None
    assert collection.get_kwargs is not None
    assert len(hits) == 1


def test_get_all_chunks_returns_every_chunk_in_document_order() -> None:
    # Stored order is scrambled on purpose (chunk_index 2,0,1): full-document
    # analysis must present the pages in reading order, whatever order Chroma
    # kept internally.
    texts = ["第八页", "第一页", "第二页"]
    metadatas = [
        _deck_metadata(2, 8),
        _deck_metadata(0, 1),
        _deck_metadata(1, 2),
    ]
    collection = FakeVectorCollection(
        texts,
        metadatas,
        embeddings=[[0.0, 0.0]] * 3,
    )
    processor = _keyword_processor(collection)

    chunks = processor.get_all_chunks(owner_id=OWNER_ID, document_id="deck-1")

    assert collection.get_kwargs["where"] == {
        "$and": [{"owner_id": OWNER_ID}, {"document_id": "deck-1"}]
    }
    assert [chunk.metadata["page_number"] for chunk in chunks] == [1, 2, 8]
    assert [chunk.metadata["chunk_index"] for chunk in chunks] == [0, 1, 2]


def test_get_chunk_count_counts_scoped_chunks() -> None:
    collection = FakeVectorCollection(
        ["a", "b"],
        [
            _deck_metadata(0, 1),
            {**_deck_metadata(1, 2), "owner_id": "someone-else"},
        ],
    )
    processor = _keyword_processor(collection)

    assert processor.get_chunk_count(owner_id=OWNER_ID, document_id="deck-1") == 1
    assert processor.get_chunk_count(owner_id="someone-else") == 1
