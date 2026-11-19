from typing import Any

import pytest

from app.core.config import Settings
from app.services.document_processor import DocumentProcessor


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


def test_unsupported_suffix_raises_instead_of_indexing_empty_text(tmp_path) -> None:
    processor = DocumentProcessor(settings=Settings(_env_file=None))
    stray = tmp_path / "notes.txt"
    stray.write_text("hello", encoding="utf-8")

    with pytest.raises(ValueError, match="no extractable text"):
        processor.process_document(stray, "notes.txt")
