from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.chatbot import generate_chatbot_reply
from backend.database import get_db
from backend.models import ChatMessage, ChatSession, User
from backend.schemas import ChatMessageIn

router = APIRouter(prefix="/api/chat", tags=["AI City Assistant"])


@router.get("/sessions")
def list_chat_sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sessions = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(30)
        .all()
    )
    return [
        {
            "id": s.id,
            "title": s.title,
            "language": s.language,
            "created_at": s.created_at.isoformat(),
            "updated_at": s.updated_at.isoformat(),
            "message_count": len(s.messages),
        }
        for s in sessions
    ]


@router.get("/sessions/{session_id}/messages")
def get_session_messages(session_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    session = db.query(ChatSession).filter(ChatSession.id == session_id, ChatSession.user_id == user.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    return {
        "session": {
            "id": session.id,
            "title": session.title,
            "language": session.language,
        },
        "messages": [
            {
                "id": m.id,
                "sender": m.sender,
                "content": m.content,
                "model_used": m.model_used,
                "created_at": m.created_at.isoformat(),
            }
            for m in session.messages
        ],
    }


@router.post("/send")
async def send_chat_message(payload: ChatMessageIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    session = None
    if payload.session_id is not None:
        session = db.query(ChatSession).filter(ChatSession.id == payload.session_id, ChatSession.user_id == user.id).first()
        if not session:
            raise HTTPException(status_code=404, detail="Chat session not found")
    else:
        title = payload.message.strip()[:60]
        session = ChatSession(
            user_id=user.id,
            title=title or "CityConnect AI Chat",
            language=payload.language or user.preferred_language,
        )
        db.add(session)
        db.flush()

    user_msg = ChatMessage(session_id=session.id, sender="user", content=payload.message.strip())
    db.add(user_msg)
    db.commit()

    ai_result = await generate_chatbot_reply(
        db,
        session_id=session.id,
        user_message=payload.message.strip(),
        language=payload.language or session.language,
        lat=payload.latitude,
        lng=payload.longitude,
    )

    assistant_msg = ChatMessage(
        session_id=session.id,
        sender="assistant",
        content=ai_result["reply"],
        model_used=ai_result["model_used"],
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    return {
        "session_id": session.id,
        "user_message_id": user_msg.id,
        "assistant_message": {
            "id": assistant_msg.id,
            "sender": "assistant",
            "content": assistant_msg.content,
            "model_used": assistant_msg.model_used,
            "created_at": assistant_msg.created_at.isoformat(),
        },
        "ai_configured": ai_result["ai_configured"],
        "grounding_summary": ai_result["grounding_summary"],
    }


@router.delete("/sessions/{session_id}", status_code=status.HTTP_200_OK)
def delete_chat_session(session_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    session = db.query(ChatSession).filter(ChatSession.id == session_id, ChatSession.user_id == user.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    db.delete(session)
    db.commit()
    return {"deleted": True}
