import pytest
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from domains.chatbot.router import router as chatbot_router  # pas pad aan naar jouw routermodule


@pytest.fixture
def app():
    app = FastAPI()
    app.include_router(chatbot_router)
    return app


@pytest.fixture
def client(app):
    return TestClient(app)


# ---------- /chatbot/message ----------

@pytest.mark.integration
def test_send_message_happy_path(client):
    mock_response = {"conversation_id": "conv-1", "reply": "Hi there"}

    with patch(
        "domains.chatbot.router.client.send_message",  # router.<global client>.send_message
        new=AsyncMock(return_value=mock_response),
    ) as mock_send:
        res = client.post(
            "/chatbot/message",
            json={"user_id": "user-1", "message": "Hello"},
        )

    assert res.status_code == 200
    assert res.json() == mock_response
    mock_send.assert_awaited_once_with(
        user_id="user-1",
        message="Hello",
        conversation_id=None,
    )


@pytest.mark.integration
def test_send_message_with_conversation_id(client):
    mock_response = {"conversation_id": "conv-123", "reply": "Continue..."}

    with patch(
        "domains.chatbot.router.client.send_message",
        new=AsyncMock(return_value=mock_response),
    ) as mock_send:
        res = client.post(
            "/chatbot/message",
            json={
                "user_id": "user-1",
                "message": "continue",
                "conversation_id": "conv-123",
            },
        )

    assert res.status_code == 200
    assert res.json() == mock_response
    mock_send.assert_awaited_once()
    kwargs = mock_send.call_args.kwargs
    assert kwargs["conversation_id"] == "conv-123"


@pytest.mark.integration
def test_send_message_chatbot_failure_returns_502(client):
    with patch(
        "domains.chatbot.router.client.send_message",
        new=AsyncMock(side_effect=RuntimeError("backend down")),
    ):
        res = client.post(
            "/chatbot/message",
            json={"user_id": "user-1", "message": "Hello"},
        )

    assert res.status_code == 502
    assert "Chatbot unreachable" in res.json()["detail"]


@pytest.mark.integration
def test_send_message_validation_error_from_fastapi(client):
    # Geen user_id → Pydantic/FastAPI validation error (422)
    res = client.post(
        "/chatbot/message",
        json={"message": "Hello"},
    )

    assert res.status_code == 422


# ---------- /chatbot/conversation/{conversation_id} ----------

@pytest.mark.integration
def test_get_conversation_happy_path(client):
    mock_conv = {"id": "conv-1", "messages": []}

    with patch(
        "domains.chatbot.router.client.get_conversation",
        new=AsyncMock(return_value=mock_conv),
    ) as mock_get:
        res = client.get("/chatbot/conversation/conv-1")

    assert res.status_code == 200
    assert res.json() == mock_conv
    mock_get.assert_awaited_once_with("conv-1")


@pytest.mark.integration
def test_get_conversation_chatbot_failure_returns_502(client):
    with patch(
        "domains.chatbot.router.client.get_conversation",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        res = client.get("/chatbot/conversation/conv-404")

    assert res.status_code == 502
    assert res.json()["detail"] == "boom"


# ---------- /chatbot/user/{user_id}/conversations ----------

@pytest.mark.integration
def test_get_user_conversations_happy_path(client):
    mock_list = [{"id": "conv-1"}, {"id": "conv-2"}]

    with patch(
        "domains.chatbot.router.client.get_user_conversations",
        new=AsyncMock(return_value=mock_list),
    ) as mock_get:
        res = client.get("/chatbot/user/user-1/conversations")

    assert res.status_code == 200
    assert res.json() == mock_list
    mock_get.assert_awaited_once_with("user-1")


@pytest.mark.integration
def test_get_user_conversations_empty_list(client):
    with patch(
        "domains.chatbot.router.client.get_user_conversations",
        new=AsyncMock(return_value=[]),
    ):
        res = client.get("/chatbot/user/user-1/conversations")

    assert res.status_code == 200
    assert res.json() == []


@pytest.mark.integration
def test_get_user_conversations_chatbot_failure_returns_502(client):
    with patch(
        "domains.chatbot.router.client.get_user_conversations",
        new=AsyncMock(side_effect=RuntimeError("backend error")),
    ):
        res = client.get("/chatbot/user/user-1/conversations")

    assert res.status_code == 502
    assert res.json()["detail"] == "backend error"


# ---------- DELETE /chatbot/conversation/{conversation_id} ----------

@pytest.mark.integration
def test_end_conversation_happy_path(client):
    with patch(
        "domains.chatbot.router.client.end_conversation",
        new=AsyncMock(return_value=None),
    ) as mock_end:
        res = client.delete("/chatbot/conversation/conv-1")

    assert res.status_code == 200
    # endpoint geeft None terug → FastAPI serialiseert naar null
    assert res.json() is None
    mock_end.assert_awaited_once_with("conv-1")


@pytest.mark.integration
def test_end_conversation_chatbot_failure_returns_502(client):
    with patch(
        "domains.chatbot.router.client.end_conversation",
        new=AsyncMock(side_effect=RuntimeError("timeout")),
    ):
        res = client.delete("/chatbot/conversation/conv-1")

    assert res.status_code == 502
    assert res.json()["detail"] == "timeout"
