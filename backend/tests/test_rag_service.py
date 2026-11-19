from typing import Any

from app.core.config import Settings
from app.services.rag_service import RAGService


class FakeCollection:
    def get(self, *args: Any, **kwargs: Any) -> dict[str, list[str]]:
        return {"documents": []}


class FakeProcessor:
    def __init__(self) -> None:
        self.openai_client = None
        self.collection = FakeCollection()
        self.requested_results: list[int] = []

    def search_documents(
        self,
        query: str,
        n_results: int,
        document_id: str | None = None,
    ) -> list[tuple[str, float]]:
        self.requested_results.append(n_results)
        return []


def test_query_uses_configured_default_result_count() -> None:
    settings = Settings(
        _env_file=None,
        google_api_key=None,
        openai_api_key=None,
        default_search_results=3,
    )
    processor = FakeProcessor()
    service = RAGService(settings=settings, processor=processor)

    response, sources = service.query("unmatched query", history=None)

    assert processor.requested_results == [3]
    assert response.startswith("Offline Mode")
    assert sources == ["General Knowledge"]
