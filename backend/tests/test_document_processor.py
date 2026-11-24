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

    with pytest.raises(ValueError, match="Unsupported file type"):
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
