import pytest
from unittest.mock import AsyncMock, Mock, patch

import httpx

from services.chatbot_client import ChatbotClient  # pad eventueel aanpassen


@pytest.fixture
def client() -> ChatbotClient:
    return ChatbotClient()


def build_mock_ac() -> AsyncMock:
    """
    Bouw een AsyncClient-mock die als async contextmanager werkt.
    """
    mock_ac = AsyncMock()
    mock_ac.__aenter__.return_value = mock_ac
    mock_ac.__aexit__.return_value = False
    return mock_ac


# --------------- send_message ---------------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_send_message_happy_path(client: ChatbotClient):
    mock_ac = build_mock_ac()

    expected_json = {"conversation_id": "conv-123", "reply": "Hello!"}
    mock_response = Mock()
    mock_response.json = Mock(return_value=expected_json)
    mock_response.raise_for_status = Mock()
    mock_ac.post = AsyncMock(return_value=mock_response)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=mock_ac):
        result = await client.send_message(
            user_id="user-1",
            message="Hi",
            conversation_id=None,
        )

    mock_ac.post.assert_awaited_once()
    args, kwargs = mock_ac.post.call_args
    assert args[0].endswith("/api/chatbot/message")
    assert kwargs["json"] == {"user_id": "user-1", "message": "Hi"}
    assert result == expected_json


@pytest.mark.sociable
@pytest.mark.anyio
async def test_send_message_with_conversation_id_includes_field(client: ChatbotClient):
    mock_ac = build_mock_ac()

    mock_response = Mock()
    mock_response.json = Mock(return_value={"conversation_id": "conv-999", "reply": "..."})
    mock_response.raise_for_status = Mock()
    mock_ac.post = AsyncMock(return_value=mock_response)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=mock_ac):
        await client.send_message(
            user_id="user-1",
            message="continue",
            conversation_id="conv-999",
        )

    _, kwargs = mock_ac.post.call_args
    assert kwargs["json"]["conversation_id"] == "conv-999"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_send_message_http_error_raises(client: ChatbotClient):
    mock_ac = build_mock_ac()

    request = httpx.Request("POST", "http://test/api/chatbot/message")
    http_error = httpx.HTTPStatusError(
        "Server error",
        request=request,
        response=httpx.Response(500, request=request),
    )
    mock_response = Mock()
    mock_response.raise_for_status = Mock(side_effect=http_error)
    mock_response.json = Mock()
    mock_ac.post = AsyncMock(return_value=mock_response)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=mock_ac):
        with pytest.raises(httpx.HTTPStatusError):
            await client.send_message(
                user_id="user-1",
                message="Hi",
            )


@pytest.mark.sociable
@pytest.mark.anyio
async def test_send_message_network_error_raises(client: ChatbotClient):
    mock_ac = build_mock_ac()
    mock_ac.post = AsyncMock(side_effect=httpx.ConnectError("connection refused"))

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=mock_ac):
        with pytest.raises(httpx.ConnectError):
            await client.send_message(
                user_id="user-1",
                message="Hi",
            )


# --------------- get_conversation ---------------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_conversation_happy_path(client: ChatbotClient):
    mock_ac = build_mock_ac()

    expected = {"id": "conv-123", "messages": []}
    mock_response = Mock()
    mock_response.json = Mock(return_value=expected)
    mock_response.raise_for_status = Mock()
    mock_ac.get = AsyncMock(return_value=mock_response)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=mock_ac):
        result = await client.get_conversation("conv-123")

    mock_ac.get.assert_awaited_once()
    args, _ = mock_ac.get.call_args
    assert args[0].endswith("/api/chatbot/conversation/conv-123")
    assert result == expected


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_conversation_not_found_raises(client: ChatbotClient):
    mock_ac = build_mock_ac()

    request = httpx.Request("GET", "http://test/api/chatbot/conversation/conv-404")
    http_error = httpx.HTTPStatusError(
        "Not found",
        request=request,
        response=httpx.Response(404, request=request),
    )
    mock_response = Mock()
    mock_response.raise_for_status = Mock(side_effect=http_error)
    mock_response.json = Mock()
    mock_ac.get = AsyncMock(return_value=mock_response)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=mock_ac):
        with pytest.raises(httpx.HTTPStatusError):
            await client.get_conversation("conv-404")


# --------------- get_user_conversations ---------------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_user_conversations_happy_path(client: ChatbotClient):
    mock_ac = build_mock_ac()

    expected = [
        {"id": "conv-1"},
        {"id": "conv-2"},
    ]
    mock_response = Mock()
    mock_response.json = Mock(return_value=expected)
    mock_response.raise_for_status = Mock()
    mock_ac.get = AsyncMock(return_value=mock_response)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=mock_ac):
        result = await client.get_user_conversations("user-123")

    mock_ac.get.assert_awaited_once()
    args, _ = mock_ac.get.call_args
    assert args[0].endswith("/api/chatbot/user/user-123/conversations")
    assert result == expected


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_user_conversations_empty_list(client: ChatbotClient):
    mock_ac = build_mock_ac()

    mock_response = Mock()
    mock_response.json = Mock(return_value=[])
    mock_response.raise_for_status = Mock()
    mock_ac.get = AsyncMock(return_value=mock_response)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=mock_ac):
        result = await client.get_user_conversations("user-123")

    assert result == []


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_user_conversations_http_error(client: ChatbotClient):
    mock_ac = build_mock_ac()

    request = httpx.Request("GET", "http://test/api/chatbot/user/user-123/conversations")
    http_error = httpx.HTTPStatusError(
        "Unauthorized",
        request=request,
        response=httpx.Response(401, request=request),
    )
    mock_response = Mock()
    mock_response.raise_for_status = Mock(side_effect=http_error)
    mock_response.json = Mock()
    mock_ac.get = AsyncMock(return_value=mock_response)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=mock_ac):
        with pytest.raises(httpx.HTTPStatusError):
            await client.get_user_conversations("user-123")


# --------------- end_conversation ---------------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_end_conversation_happy_path(client: ChatbotClient):
    mock_ac = build_mock_ac()

    mock_response = Mock()
    mock_response.raise_for_status = Mock()
    mock_ac.delete = AsyncMock(return_value=mock_response)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=mock_ac):
        result = await client.end_conversation("conv-123")

    mock_ac.delete.assert_awaited_once()
    args, _ = mock_ac.delete.call_args
    assert args[0].endswith("/api/chatbot/conversation/conv-123")
    assert result is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_end_conversation_not_found_raises(client: ChatbotClient):
    mock_ac = build_mock_ac()

    request = httpx.Request("DELETE", "http://test/api/chatbot/conversation/conv-404")
    http_error = httpx.HTTPStatusError(
        "Not found",
        request=request,
        response=httpx.Response(404, request=request),
    )
    mock_response = Mock()
    mock_response.raise_for_status = Mock(side_effect=http_error)
    mock_response.json = Mock()
    mock_ac.delete = AsyncMock(return_value=mock_response)

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=mock_ac):
        with pytest.raises(httpx.HTTPStatusError):
            await client.end_conversation("conv-404")


@pytest.mark.sociable
@pytest.mark.anyio
async def test_end_conversation_network_error_raises(client: ChatbotClient):
    mock_ac = build_mock_ac()
    mock_ac.delete = AsyncMock(side_effect=httpx.ConnectError("connection refused"))

    with patch("services.chatbot_client.httpx.AsyncClient", return_value=mock_ac):
        with pytest.raises(httpx.ConnectError):
            await client.end_conversation("conv-123")
