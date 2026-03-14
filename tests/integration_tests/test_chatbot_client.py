# tests/integration_tests/test_chatbot_client.py

import json

import pytest
from unittest.mock import AsyncMock, patch

import httpx

from services.chatbot_client import ChatbotClient
from core.config import settings


def _json_response(method: str, url: str, data) -> httpx.Response:
    """Maak een httpx.Response met geldige request + JSON body."""
    request = httpx.Request(method, url)
    return httpx.Response(
        200,
        content=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        request=request,
    )


@pytest.mark.integration
@pytest.mark.anyio
async def test_send_message_happy_path():
    client = ChatbotClient()
    assert client.base_url == settings.CHATBOT_API_URL

    fake_response_json = {"conversation_id": "conv-123", "reply": "Hi there!"}

    async def _mock_post(url, json):
        assert url == f"{settings.CHATBOT_API_URL}/api/chatbot/message"
        assert json["user_id"] == "user-1"
        assert json["message"] == "Hello"
        assert json["conversation_id"] == "conv-xyz"
        return _json_response("POST", url, fake_response_json)

    async_mock_client = AsyncMock()
    async_mock_client.post.side_effect = _mock_post

    with patch("services.chatbot_client.httpx.AsyncClient") as MockAsyncClient:
        MockAsyncClient.return_value.__aenter__.return_value = async_mock_client

        result = await client.send_message(
            user_id="user-1",
            message="Hello",
            conversation_id="conv-xyz",
        )

    assert result == fake_response_json
    async_mock_client.post.assert_awaited_once()


@pytest.mark.integration
@pytest.mark.anyio
async def test_send_message_without_conversation_id():
    client = ChatbotClient()

    async def _mock_post(url, json):
        assert "conversation_id" not in json
        return _json_response("POST", url, {"ok": True})

    async_mock_client = AsyncMock()
    async_mock_client.post.side_effect = _mock_post

    with patch("services.chatbot_client.httpx.AsyncClient") as MockAsyncClient:
        MockAsyncClient.return_value.__aenter__.return_value = async_mock_client
        result = await client.send_message(
            user_id="user-1",
            message="Hi",
            conversation_id=None,
        )

    assert result == {"ok": True}


@pytest.mark.integration
@pytest.mark.anyio
async def test_send_message_http_error_raises():
    client = ChatbotClient()

    async def _mock_post(url, json):
        request = httpx.Request("POST", url)
        response = httpx.Response(500, request=request)
        response.raise_for_status()
        return response

    async_mock_client = AsyncMock()
    async_mock_client.post.side_effect = _mock_post

    with patch("services.chatbot_client.httpx.AsyncClient") as MockAsyncClient:
        MockAsyncClient.return_value.__aenter__.return_value = async_mock_client
        with pytest.raises(httpx.HTTPStatusError):
            await client.send_message("user-1", "Hi")


# ---------- get_conversation ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_get_conversation_happy_path():
    client = ChatbotClient()
    fake_json = {"id": "conv-123", "messages": []}

    async def _mock_get(url):
        assert url == f"{settings.CHATBOT_API_URL}/api/chatbot/conversation/conv-123"
        return _json_response("GET", url, fake_json)

    async_mock_client = AsyncMock()
    async_mock_client.get.side_effect = _mock_get

    with patch("services.chatbot_client.httpx.AsyncClient") as MockAsyncClient:
        MockAsyncClient.return_value.__aenter__.return_value = async_mock_client
        result = await client.get_conversation("conv-123")

    assert result == fake_json
    async_mock_client.get.assert_awaited_once()


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_conversation_not_found_raises():
    client = ChatbotClient()

    async def _mock_get(url):
        request = httpx.Request("GET", url)
        response = httpx.Response(404, request=request)
        response.raise_for_status()
        return response

    async_mock_client = AsyncMock()
    async_mock_client.get.side_effect = _mock_get

    with patch("services.chatbot_client.httpx.AsyncClient") as MockAsyncClient:
        MockAsyncClient.return_value.__aenter__.return_value = async_mock_client
        with pytest.raises(httpx.HTTPStatusError):
            await client.get_conversation("missing-id")


# ---------- get_user_conversations ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_get_user_conversations_happy_path():
    client = ChatbotClient()
    fake_json = [
        {"id": "c1", "last_message": "Hi"},
        {"id": "c2", "last_message": "Yo"},
    ]

    async def _mock_get(url):
        assert url == f"{settings.CHATBOT_API_URL}/api/chatbot/user/u-1/conversations"
        return _json_response("GET", url, fake_json)

    async_mock_client = AsyncMock()
    async_mock_client.get.side_effect = _mock_get

    with patch("services.chatbot_client.httpx.AsyncClient") as MockAsyncClient:
        MockAsyncClient.return_value.__aenter__.return_value = async_mock_client
        result = await client.get_user_conversations("u-1")

    assert result == fake_json
    async_mock_client.get.assert_awaited_once()


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_user_conversations_empty_list():
    client = ChatbotClient()

    async def _mock_get(url):
        return _json_response("GET", url, [])

    async_mock_client = AsyncMock()
    async_mock_client.get.side_effect = _mock_get

    with patch("services.chatbot_client.httpx.AsyncClient") as MockAsyncClient:
        MockAsyncClient.return_value.__aenter__.return_value = async_mock_client
        result = await client.get_user_conversations("u-1")

    assert result == []


# ---------- end_conversation ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_end_conversation_happy_path():
    client = ChatbotClient()

    async def _mock_delete(url):
        assert url == f"{settings.CHATBOT_API_URL}/api/chatbot/conversation/conv-1"
        request = httpx.Request("DELETE", url)
        return httpx.Response(204, request=request)

    async_mock_client = AsyncMock()
    async_mock_client.delete.side_effect = _mock_delete

    with patch("services.chatbot_client.httpx.AsyncClient") as MockAsyncClient:
        MockAsyncClient.return_value.__aenter__.return_value = async_mock_client
        await client.end_conversation("conv-1")

    async_mock_client.delete.assert_awaited_once()


@pytest.mark.integration
@pytest.mark.anyio
async def test_end_conversation_not_found_raises():
    client = ChatbotClient()

    async def _mock_delete(url):
        request = httpx.Request("DELETE", url)
        response = httpx.Response(404, request=request)
        response.raise_for_status()
        return response

    async_mock_client = AsyncMock()
    async_mock_client.delete.side_effect = _mock_delete

    with patch("services.chatbot_client.httpx.AsyncClient") as MockAsyncClient:
        MockAsyncClient.return_value.__aenter__.return_value = async_mock_client
        with pytest.raises(httpx.HTTPStatusError):
            await client.end_conversation("missing-id")
