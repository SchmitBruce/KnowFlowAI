from pathlib import Path

import pytest

from app.db.database import Database
from app.db.models import Document, User
from app.parsers.base import EmptyDocumentError
from app.services.document_service import GENERIC_INDEX_ERROR, DocumentService


class RaisingProcessor:
    def __init__(self, error: Exception) -> None:
        self.error = error
        self.deleted: list[str] = []

    def index_document(
        self,
        file_path: Path,
        filename: str,
        document_id: str,
        *,
        owner_id: str,
    ) -> None:
        raise self.error

    def delete_document_chunks(self, document_id: str) -> None:
        self.deleted.append(document_id)


def _service_with_document(
    tmp_path: Path,
    processor: RaisingProcessor,
) -> tuple[DocumentService, Document, Database]:
    database = Database(f"sqlite:///{(tmp_path / 'service.db').as_posix()}")
    database.create_all()
    session = database.session()
    user = User(email="service@example.com", password_hash="not-used", role="member")
    session.add(user)
    session.commit()
    session.refresh(user)
    stored = tmp_path / "stored.pdf"
    stored.write_bytes(b"%PDF-1.7 fake")
    service = DocumentService(session, processor=processor)
    document = service.create_processing(
        owner_id=user.id,
        original_filename="policy.pdf",
        stored_filename="stored.pdf",
        file_path=stored,
    )
    return service, document, database


def test_unexpected_index_failure_stores_generic_message(tmp_path: Path) -> None:
    processor = RaisingProcessor(RuntimeError("boom at C:\\secret\\path"))
    service, document, database = _service_with_document(tmp_path, processor)
    try:
        with pytest.raises(RuntimeError):
            service.index_document(document)

        record = service.get_document(document.id, owner_id=document.owner_id)
        assert record.status == "failed"
        assert record.error_message == GENERIC_INDEX_ERROR
    finally:
        database.dispose()


def test_parse_failure_stores_the_readable_reason(tmp_path: Path) -> None:
    message = "The uploaded document contains no extractable text."
    processor = RaisingProcessor(EmptyDocumentError(message))
    service, document, database = _service_with_document(tmp_path, processor)
    try:
        with pytest.raises(EmptyDocumentError):
            service.index_document(document)

        record = service.get_document(document.id, owner_id=document.owner_id)
        assert record.status == "failed"
        assert record.error_message == message
    finally:
        database.dispose()
