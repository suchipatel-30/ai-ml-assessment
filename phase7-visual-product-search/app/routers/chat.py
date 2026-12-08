import threading

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas import ChatIn, ChatOut
from app.services import gift_agent, llm

router = APIRouter(prefix="/api/chat", tags=["chat"])
_slots = threading.BoundedSemaphore(settings.chat_concurrency)  # protect CPU/RAM: only N chats run at once


@router.get("/status")
def chat_status(_: User = Depends(get_current_user)):
    return llm.status()


@router.post("", response_model=ChatOut)
def chat(body: ChatIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not _slots.acquire(timeout=5):
        raise HTTPException(429, "The gift advisor is busy. Please try again in a moment.")
    try:
        return gift_agent.run(db, [m.model_dump() for m in body.messages])
    except llm.OllamaError as e:
        raise HTTPException(503, str(e))
    finally:
        _slots.release()
