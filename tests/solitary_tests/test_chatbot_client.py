# tests/solitary_tests/test_chatbot_client.py

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from services.chatbot_client import ChatbotClient  # pas pad aan


def _make_response(status_code: int = 200, json_data: dict | list | None = None):
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.json.return_value = json_data if json_data is not None else {}
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_send_message_happy_path_with_conversation_id():
    client = ChatbotClient()
    client.base_url = "https://chatbot.test"

    async_client_instance = MagicMock()
    async_client_instance.__aenter__.return_value = async_client_instance
    async_client_instance.__aexit__.return_value = False

    expected_json = {"reply": "hi"}
    response_mock = _make_response(json_data=expected_json)
    async_client_instance.post = AsyncMock(return_value=response_mock)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=async_client_instance):
        result = await client.send_message(
            user_id="user-1",
            message="Hello",
            conversation_id="conv-123",
        )

    async_client_instance.post.assert_awaited_once_with(
        "https://chatbot.test/api/chatbot/message",
        json={
            "user_id": "user-1",
            "message": "Hello",
            "conversation_id": "conv-123",
        },
    )
    response_mock.raise_for_status.assert_called_once()
    assert result == expected_json


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_send_message_omits_conversation_id_when_none():
    client = ChatbotClient()
    client.base_url = "https://chatbot.test"

    async_client_instance = MagicMock()
    async_client_instance.__aenter__.return_value = async_client_instance
    async_client_instance.__aexit__.return_value = False

    response_mock = _make_response(json_data={"reply": "hi"})
    async_client_instance.post = AsyncMock(return_value=response_mock)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=async_client_instance):
        await client.send_message(
            user_id="user-1",
            message="Hello",
            conversation_id=None,
        )

    args, kwargs = async_client_instance.post.await_args
    assert args[0] == "https://chatbot.test/api/chatbot/message"
    assert kwargs["json"] == {"user_id": "user-1", "message": "Hello"}


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_send_message_raises_on_http_error():
    client = ChatbotClient()
    client.base_url = "https://chatbot.test"

    async_client_instance = MagicMock()
    async_client_instance.__aenter__.return_value = async_client_instance
    async_client_instance.__aexit__.return_value = False

    response_mock = _make_response(status_code=500)
    response_mock.raise_for_status.side_effect = httpx.HTTPStatusError(
        "Error", request=MagicMock(), response=response_mock
    )
    async_client_instance.post = AsyncMock(return_value=response_mock)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=async_client_instance):
        with pytest.raises(httpx.HTTPStatusError):
            await client.send_message("user-1", "Hello")


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_get_conversation_happy_path():
    client = ChatbotClient()
    client.base_url = "https://chatbot.test"

    async_client_instance = MagicMock()
    async_client_instance.__aenter__.return_value = async_client_instance
    async_client_instance.__aexit__.return_value = False

    expected = {"id": "conv-1"}
    response_mock = _make_response(json_data=expected)
    async_client_instance.get = AsyncMock(return_value=response_mock)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=async_client_instance):
        result = await client.get_conversation("conv-1")

    async_client_instance.get.assert_awaited_once_with(
        "https://chatbot.test/api/chatbot/conversation/conv-1"
    )
    response_mock.raise_for_status.assert_called_once()
    assert result == expected


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_get_user_conversations_happy_path():
    client = ChatbotClient()
    client.base_url = "https://chatbot.test"

    async_client_instance = MagicMock()
    async_client_instance.__aenter__.return_value = async_client_instance
    async_client_instance.__aexit__.return_value = False

    expected = [{"id": "conv-1"}]
    response_mock = _make_response(json_data=expected)
    async_client_instance.get = AsyncMock(return_value=response_mock)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=async_client_instance):
        result = await client.get_user_conversations("user-1")

    async_client_instance.get.assert_awaited_once_with(
        "https://chatbot.test/api/chatbot/user/user-1/conversations"
    )
    response_mock.raise_for_status.assert_called_once()
    assert result == expected


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_end_conversation_happy_path():
    client = ChatbotClient()
    client.base_url = "https://chatbot.test"

    async_client_instance = MagicMock()
    async_client_instance.__aenter__.return_value = async_client_instance
    async_client_instance.__aexit__.return_value = False

    response_mock = _make_response()
    async_client_instance.delete = AsyncMock(return_value=response_mock)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=async_client_instance):
        await client.end_conversation("conv-1")

    async_client_instance.delete.assert_awaited_once_with(
        "https://chatbot.test/api/chatbot/conversation/conv-1"
    )
    response_mock.raise_for_status.assert_called_once()
