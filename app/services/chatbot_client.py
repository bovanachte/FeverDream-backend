import httpx
from app.core.config import settings


class ChatbotClient:
    def __init__(self):
        self.base_url = settings.CHATBOT_API_URL
        self.timeout = 30.0

    async def send_message(
        self,
        user_id: str,
        message: str,
        conversation_id: str | None = None,
    ) -> dict:
        payload = {
            "user_id": user_id,
            "message": message,
        }
        if conversation_id:
            payload["conversation_id"] = conversation_id

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/api/chatbot/message",
                json=payload,
            )
            response.raise_for_status()
            return response.json()

    async def get_conversation(self, conversation_id: str) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/api/chatbot/conversation/{conversation_id}"
            )
            response.raise_for_status()
            return response.json()

    async def get_user_conversations(self, user_id: str) -> list[dict]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/api/chatbot/user/{user_id}/conversations"
            )
            response.raise_for_status()
            return response.json()

    async def end_conversation(self, conversation_id: str) -> None:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.delete(
                f"{self.base_url}/api/chatbot/conversation/{conversation_id}"
            )
            response.raise_for_status()