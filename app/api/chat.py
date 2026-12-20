"""Conversations with grounded answers."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import ChatIn, ChatOut, ConversationDetail, ConversationOut, ConversationUpdate
from app.auth.dependencies import get_ctx, get_current_user, get_db
from app.database.models import Conversation, Message, User, utcnow
from app.services.activity import log_activity
from app.services.context import AppContext
from app.services.model_manager import ModelUnavailableError
from app.services.rag import answer_question

logger = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])

HISTORY_TURNS = 3  # recent Q&A pairs, so follow-up questions make sense


def owned_conversation(db: Session, user: User, conversation_id: str) -> Conversation:
    c = db.get(Conversation, conversation_id)
    if c is None or c.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found.")
    return c


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(Conversation).where(Conversation.owner_id == user.id).order_by(Conversation.updated_at.desc())
    ).all()


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return owned_conversation(db, user, conversation_id)


@router.patch("/conversations/{conversation_id}", response_model=ConversationOut)
def rename_conversation(conversation_id: str, body: ConversationUpdate, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    c = owned_conversation(db, user, conversation_id)
    c.title = body.title.strip()
    db.commit()
    return c


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(owned_conversation(db, user, conversation_id))
    db.commit()


@router.post("/chat", response_model=ChatOut)
def chat(body: ChatIn, user: User = Depends(get_current_user), ctx: AppContext = Depends(get_ctx),
         db: Session = Depends(get_db)):
    question = body.content.strip()
    if not question:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The question is empty.")

    if body.conversation_id:
        conversation = owned_conversation(db, user, body.conversation_id)
    else:
        conversation = Conversation(owner_id=user.id, title=question[:80])
        db.add(conversation)
        db.flush()

    # Only this conversation's history is used, and only to understand follow-ups,
    # never as evidence.
    previous = conversation.messages[-2 * HISTORY_TURNS :]
    history = [(m.role, m.content) for m in previous if m.mode != "error"]

    scope = {"document_ids": body.document_ids or [], "collection_ids": body.collection_ids or []}
    user_msg = Message(conversation_id=conversation.id, role="user", content=question, meta={"scope": scope})
    db.add(user_msg)
    db.commit()

    try:
        answer = answer_question(ctx, db, user.id, question, history, body.document_ids, body.collection_ids)
        assistant = Message(conversation_id=conversation.id, role="assistant", content=answer.content,
                            mode=answer.mode, citations=answer.citations,
                            meta={**answer.meta, "warnings": answer.warnings})
    except ModelUnavailableError as exc:
        assistant = Message(conversation_id=conversation.id, role="assistant", mode="error", citations=[],
                            content=f"The AI models are not available right now: {exc}", meta={"warnings": []})
    except Exception:
        logger.exception("Answer generation failed")
        db.rollback()
        assistant = Message(conversation_id=conversation.id, role="assistant", mode="error", citations=[],
                            content="Something went wrong while answering. Please try again.", meta={"warnings": []})

    db.add(assistant)
    conversation.updated_at = utcnow()
    log_activity(db, user.id, "question", f"Asked: {question[:120]}")
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant)
    return ChatOut(conversation=conversation, user_message=user_msg, assistant_message=assistant)
