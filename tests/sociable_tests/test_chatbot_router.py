# tests/sociable_tests/test_chatbot_router.py

import pytest
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from domains.chatbot.router import router as chatbot_router


def create_app() -> FastAPI:
    app = FastAPI()
    app.include_router(chatbot_router)
    return app


@pytest.mark.sociable
def test_send_message_happy_path():
    app = create_app()
    client = TestClient(app)

    fake_response = {"reply": "Hello!"}

    with patch("domains.chatbot.router.client") as chatbot_client_mock:
        chatbot_client_mock.send_message = AsyncMock(return_value=fake_response)

        resp = client.post(
            "/chatbot/message",
            json={"user_id": "u1", "message": "hi", "conversation_id": "c1"},
        )

        assert resp.status_code == 200
        assert resp.json() == fake_response
        chatbot_client_mock.send_message.assert_awaited_once_with(
            user_id="u1",
            message="hi",
            conversation_id="c1",
        )


@pytest.mark.sociable
def test_send_message_returns_502_when_chatbot_fails():
    app = create_app()
    client = TestClient(app)

    with patch("domains.chatbot.router.client") as chatbot_client_mock:
        chatbot_client_mock.send_message = AsyncMock(side_effect=RuntimeError("boom"))

        resp = client.post(
            "/chatbot/message",
            json={"user_id": "u1", "message": "hi"},
        )

        assert resp.status_code == 502
        body = resp.json()
        assert "Chatbot unreachable" in body["detail"]
        assert "boom" in body["detail"]


@pytest.mark.sociable
def test_get_conversation_happy_path():
    app = create_app()
    client = TestClient(app)

    fake_conv = {"id": "c1", "messages": []}

    with patch("domains.chatbot.router.client") as chatbot_client_mock:
        chatbot_client_mock.get_conversation = AsyncMock(return_value=fake_conv)

        resp = client.get("/chatbot/conversation/c1")

        assert resp.status_code == 200
        assert resp.json() == fake_conv
        chatbot_client_mock.get_conversation.assert_awaited_once_with("c1")


@pytest.mark.sociable
def test_get_conversation_502_on_error():
    app = create_app()
    client = TestClient(app)

    with patch("domains.chatbot.router.client") as chatbot_client_mock:
        chatbot_client_mock.get_conversation = AsyncMock(side_effect=RuntimeError("boom"))

        resp = client.get("/chatbot/conversation/c1")

        assert resp.status_code == 502
        assert "boom" in resp.json()["detail"]


@pytest.mark.sociable
def test_get_user_conversations_happy_path():
    app = create_app()
    client = TestClient(app)

    fake_list = [{"id": "c1"}, {"id": "c2"}]

    with patch("domains.chatbot.router.client") as chatbot_client_mock:
        chatbot_client_mock.get_user_conversations = AsyncMock(return_value=fake_list)

        resp = client.get("/chatbot/user/u1/conversations")

        assert resp.status_code == 200
        assert resp.json() == fake_list
        chatbot_client_mock.get_user_conversations.assert_awaited_once_with("u1")


@pytest.mark.sociable
def test_get_user_conversations_502_on_error():
    app = create_app()
    client = TestClient(app)

    with patch("domains.chatbot.router.client") as chatbot_client_mock:
        chatbot_client_mock.get_user_conversations = AsyncMock(
            side_effect=RuntimeError("boom")
        )

        resp = client.get("/chatbot/user/u1/conversations")

        assert resp.status_code == 502
        assert "boom" in resp.json()["detail"]


@pytest.mark.sociable
def test_end_conversation_happy_path():
    app = create_app()
    client = TestClient(app)

    with patch("domains.chatbot.router.client") as chatbot_client_mock:
        chatbot_client_mock.end_conversation = AsyncMock(return_value=None)

        resp = client.delete("/chatbot/conversation/c1")

        assert resp.status_code == 200
        chatbot_client_mock.end_conversation.assert_awaited_once_with("c1")


@pytest.mark.sociable
def test_end_conversation_502_on_error():
    app = create_app()
    client = TestClient(app)

    with patch("domains.chatbot.router.client") as chatbot_client_mock:  # pad aanpassen
        chatbot_client_mock.end_conversation = AsyncMock(side_effect=RuntimeError("boom"))

        resp = client.delete("/chatbot/conversation/c1")

        assert resp.status_code == 502
        assert "boom" in resp.json()["detail"]
