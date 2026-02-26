from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from app.services.chatbot_client import ChatbotClient

router = APIRouter(prefix="/chatbot", tags=["chatbot"])
client = ChatbotClient()


class ChatRequest(BaseModel):
    user_id: str
    message: str
    conversation_id: Optional[str] = None


@router.post("/message")
async def send_message(body: ChatRequest):
    try:
        return await client.send_message(
            user_id=body.user_id,
            message=body.message,
            conversation_id=body.conversation_id,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Chatbot unreachable: {e}")


@router.get("/conversation/{conversation_id}")
async def get_conversation(conversation_id: str):
    try:
        return await client.get_conversation(conversation_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.get("/user/{user_id}/conversations")
async def get_user_conversations(user_id: str):
    try:
        return await client.get_user_conversations(user_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.delete("/conversation/{conversation_id}")
async def end_conversation(conversation_id: str):
    try:
        await client.end_conversation(conversation_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))