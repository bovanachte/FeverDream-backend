# main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

# during dev, allow everything; later, restrict origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],    # or ["http://localhost:PORT_OF_FLUTTER_APP"]
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/chat")
async def chat(payload: dict):
    user_message = payload.get("message", "")
    # TODO: plug in your real logic / LLM call here
    reply = f"Echo: {user_message}"
    return {"reply": reply}

