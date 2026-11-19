from fastapi.testclient import TestClient

from app.main import app
from app.routers import chat


def test_chat_internal_error_is_not_exposed(monkeypatch) -> None:
    def fail_query(*args, **kwargs):
        raise RuntimeError("internal database credentials leaked")

    monkeypatch.setattr(chat.rag_service, "query", fail_query)
    client = TestClient(app)

    response = client.post("/api/chat/", json={"message": "hello"})

    assert response.status_code == 500
    assert response.json()["detail"] == "Unable to process the chat request."
    assert "credentials" not in response.text
