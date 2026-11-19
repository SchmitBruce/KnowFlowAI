from app.models.schemas import ChatResponse


def test_chat_response_sources_are_isolated_between_instances() -> None:
    first = ChatResponse(response="first", conversation_id="1")
    second = ChatResponse(response="second", conversation_id="2")

    first.sources.append("document")

    assert second.sources == []
