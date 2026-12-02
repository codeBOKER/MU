"""FAQ admin endpoints — mounted under /admin/modules/faq (JWT-protected).

The parent router in app/main.py enforces admin auth for every module route;
this file only declares the CRUD. Schemas live here too: the module stays
self-contained (nothing added to app/schemas/).
"""

import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.session import get_session
from app.models import Message
from app.modules.faq import extraction, service
from app.modules.faq.models import (
    FaqEntry,
    FaqExtractionJob,
    FaqExtractionSuggestion,
)


class FaqEntryCreate(BaseModel):
    question: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    tags: list[str] = []


class FaqEntryUpdate(BaseModel):
    question: str | None = Field(default=None, min_length=1)
    answer: str | None = Field(default=None, min_length=1)
    tags: list[str] | None = None


class FaqEntryResponse(BaseModel):
    id: uuid.UUID
    question: str
    answer: str
    tags: list[str]
    has_embedding: bool  # the vector itself is noise for the panel
    created_at: datetime
    updated_at: datetime


class ReembedResponse(BaseModel):
    reembedded: int


class SearchHit(BaseModel):
    entry: "FaqEntryResponse"
    similarity: float


class ExtractionConversation(BaseModel):
    id: uuid.UUID
    display_name: str | None
    wa_id: str | None
    message_count: int
    last_message_at: datetime


class ExtractionConversationPage(BaseModel):
    items: list[ExtractionConversation]
    total: int


class ExtractionJobCreate(BaseModel):
    channel_instance_id: uuid.UUID
    conversation_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    target_language: Literal["source", "en", "es", "ar"]


class ExtractionJobResponse(BaseModel):
    id: uuid.UUID
    channel_instance_id: uuid.UUID
    target_language: str
    status: str
    total_conversations: int
    processed_conversations: int
    total_messages: int
    processed_messages: int
    suggestion_count: int
    pending_suggestions: int
    error_detail: str | None
    created_at: datetime
    updated_at: datetime


class ExtractionSourceMessage(BaseModel):
    message_id: uuid.UUID
    direction: str
    text: str
    created_at: datetime


class ExtractionSuggestionResponse(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    conversation_id: uuid.UUID
    category: str
    generated_question: str
    generated_answer: str
    edited_question: str | None
    edited_answer: str | None
    source_message_ids: list[str]
    source_messages: list[ExtractionSourceMessage]
    status: str
    faq_entry_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class ExtractionSuggestionEdit(BaseModel):
    question: str | None = Field(default=None, min_length=1, max_length=1000)
    answer: str | None = Field(default=None, min_length=1, max_length=12000)


def _to_response(entry: FaqEntry) -> FaqEntryResponse:
    return FaqEntryResponse(
        id=entry.id,
        question=entry.question,
        answer=entry.answer,
        tags=entry.tags,
        has_embedding=entry.embedding is not None,
        created_at=entry.created_at,
        updated_at=entry.updated_at,
    )


def _to_suggestion_response(
    suggestion: FaqExtractionSuggestion,
    source_messages: list[Message],
) -> ExtractionSuggestionResponse:
    return ExtractionSuggestionResponse(
        id=suggestion.id,
        job_id=suggestion.job_id,
        conversation_id=suggestion.conversation_id,
        category=suggestion.category,
        generated_question=suggestion.generated_question,
        generated_answer=suggestion.generated_answer,
        edited_question=suggestion.edited_question,
        edited_answer=suggestion.edited_answer,
        source_message_ids=suggestion.source_message_ids,
        source_messages=[
            ExtractionSourceMessage(
                message_id=message.id,
                direction=message.direction,
                text=message.text or "",
                created_at=message.created_at,
            )
            for message in source_messages
        ],
        status=suggestion.status,
        faq_entry_id=suggestion.faq_entry_id,
        created_at=suggestion.created_at,
        updated_at=suggestion.updated_at,
    )


async def _source_messages_for_suggestion(
    session: AsyncSession, suggestion: FaqExtractionSuggestion
) -> list[Message]:
    message_ids = [uuid.UUID(value) for value in suggestion.source_message_ids]
    if not message_ids:
        return []
    result = await session.exec(
        select(Message).where(
            Message.id.in_(message_ids),
            Message.conversation_id == suggestion.conversation_id,
        )
    )
    by_id = {str(message.id): message for message in result.all()}
    return [by_id[value] for value in suggestion.source_message_ids if value in by_id]


async def _to_extraction_job_response(
    session: AsyncSession, job: FaqExtractionJob
) -> ExtractionJobResponse:
    total_result = await session.exec(
        select(func.count())
        .select_from(FaqExtractionSuggestion)
        .where(FaqExtractionSuggestion.job_id == job.id)
    )
    pending_result = await session.exec(
        select(func.count())
        .select_from(FaqExtractionSuggestion)
        .where(
            FaqExtractionSuggestion.job_id == job.id,
            FaqExtractionSuggestion.status == "pending",
        )
    )
    suggestion_count = int(total_result.one())
    pending_suggestions = int(pending_result.one())
    return ExtractionJobResponse(
        id=job.id,
        channel_instance_id=job.channel_instance_id,
        target_language=job.target_language,
        status=job.status,
        total_conversations=job.total_conversations,
        processed_conversations=job.processed_conversations,
        total_messages=job.total_messages,
        processed_messages=job.processed_messages,
        suggestion_count=suggestion_count,
        pending_suggestions=pending_suggestions,
        error_detail=job.error_detail,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


async def _get_or_404(session: AsyncSession, entry_id: uuid.UUID) -> FaqEntry:
    entry = await session.get(FaqEntry, entry_id)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="FAQ entry not found"
        )
    return entry


async def _get_suggestion_or_404(
    session: AsyncSession, suggestion_id: uuid.UUID
) -> FaqExtractionSuggestion:
    suggestion = await session.get(FaqExtractionSuggestion, suggestion_id)
    if suggestion is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Extraction suggestion not found",
        )
    return suggestion


def register(router: APIRouter) -> None:
    """Module hook target — declares the CRUD on the module's sub-router."""

    @router.get("/search", response_model=list[SearchHit])
    async def search_preview(
        q: str,
        top_k: int = 8,
        min_similarity: float = 0.0,
        agent_id: uuid.UUID | None = None,
        session: AsyncSession = Depends(get_session),
    ):
        """Retrieval preview for operators — what would the agent see?

        Defaults to NO similarity floor so the panel can show scores below
        the tool's threshold (that's exactly what makes it useful for
        tuning min_similarity). Embeddings outage degrades to [].
        """
        hits = await service.search(
            session,
            q,
            top_k=top_k,
            min_similarity=min_similarity,
            agent_id=agent_id,
        )
        return [
            SearchHit(entry=_to_response(entry), similarity=round(similarity, 4))
            for entry, similarity in hits
        ]

    @router.get("/entries", response_model=list[FaqEntryResponse])
    async def list_entries(session: AsyncSession = Depends(get_session)):
        result = await session.exec(
            select(FaqEntry).order_by(FaqEntry.created_at.desc())
        )
        return [_to_response(e) for e in result.all()]

    @router.post(
        "/entries",
        response_model=FaqEntryResponse,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_entry(
        payload: FaqEntryCreate, session: AsyncSession = Depends(get_session)
    ):
        entry = await service.create_entry(
            session,
            question=payload.question,
            answer=payload.answer,
            tags=payload.tags,
        )
        await session.commit()
        return _to_response(entry)

    @router.get("/entries/{entry_id}", response_model=FaqEntryResponse)
    async def get_entry(
        entry_id: uuid.UUID, session: AsyncSession = Depends(get_session)
    ):
        return _to_response(await _get_or_404(session, entry_id))

    @router.put("/entries/{entry_id}", response_model=FaqEntryResponse)
    async def update_entry(
        entry_id: uuid.UUID,
        payload: FaqEntryUpdate,
        session: AsyncSession = Depends(get_session),
    ):
        entry = await _get_or_404(session, entry_id)
        entry = await service.update_entry(
            session,
            entry,
            question=payload.question,
            answer=payload.answer,
            tags=payload.tags,
        )
        await session.commit()
        return _to_response(entry)

    @router.delete("/entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_entry(
        entry_id: uuid.UUID, session: AsyncSession = Depends(get_session)
    ):
        entry = await _get_or_404(session, entry_id)
        await session.delete(entry)
        await session.commit()

    @router.post("/reembed", response_model=ReembedResponse)
    async def reembed(session: AsyncSession = Depends(get_session)):
        """Re-embed every entry — for provider/model swaps at the same dim."""
        try:
            count = await service.reembed_all(session)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="The embeddings provider failed — try again",
            )
        await session.commit()
        return ReembedResponse(reembedded=count)

    @router.get(
        "/extraction/accounts/{channel_id}/conversations",
        response_model=ExtractionConversationPage,
    )
    async def extraction_conversations(
        channel_id: uuid.UUID,
        search: str = "",
        limit: int = Query(default=100, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        session: AsyncSession = Depends(get_session),
    ):
        try:
            items, total = await extraction.list_conversations(
                session, channel_id, search=search, limit=limit, offset=offset
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return ExtractionConversationPage(items=items, total=total)

    @router.post(
        "/extraction/jobs",
        response_model=ExtractionJobResponse,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def start_extraction(
        payload: ExtractionJobCreate,
        background_tasks: BackgroundTasks,
        session: AsyncSession = Depends(get_session),
    ):
        try:
            job = await extraction.create_job(
                session,
                channel_id=payload.channel_instance_id,
                conversation_ids=payload.conversation_ids,
                target_language=payload.target_language,
            )
        except ValueError as exc:
            code = 404 if str(exc) == "WhatsApp account not found" else 400
            raise HTTPException(status_code=code, detail=str(exc)) from exc
        await session.commit()
        background_tasks.add_task(extraction.process_job, job.id)
        return await _to_extraction_job_response(session, job)

    @router.get(
        "/extraction/jobs/latest", response_model=ExtractionJobResponse | None
    )
    async def latest_extraction(session: AsyncSession = Depends(get_session)):
        result = await session.exec(
            select(FaqExtractionJob).order_by(FaqExtractionJob.created_at.desc()).limit(1)
        )
        job = result.first()
        return await _to_extraction_job_response(session, job) if job else None

    @router.get(
        "/extraction/jobs/{job_id}", response_model=ExtractionJobResponse
    )
    async def get_extraction_job(
        job_id: uuid.UUID, session: AsyncSession = Depends(get_session)
    ):
        job = await session.get(FaqExtractionJob, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Extraction job not found")
        return await _to_extraction_job_response(session, job)

    @router.post(
        "/extraction/jobs/{job_id}/retry",
        response_model=ExtractionJobResponse,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def retry_extraction_job(
        job_id: uuid.UUID,
        background_tasks: BackgroundTasks,
        session: AsyncSession = Depends(get_session),
    ):
        job = await session.get(FaqExtractionJob, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Extraction job not found")
        if job.status != "failed":
            raise HTTPException(status_code=409, detail="Only failed jobs can be retried")
        job.status = "pending"
        job.error_detail = None
        job.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await session.commit()
        background_tasks.add_task(extraction.process_job, job.id)
        return await _to_extraction_job_response(session, job)

    @router.get(
        "/extraction/jobs/{job_id}/suggestions",
        response_model=list[ExtractionSuggestionResponse],
    )
    async def extraction_suggestions(
        job_id: uuid.UUID, session: AsyncSession = Depends(get_session)
    ):
        job = await session.get(FaqExtractionJob, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Extraction job not found")
        result = await session.exec(
            select(FaqExtractionSuggestion)
            .where(FaqExtractionSuggestion.job_id == job_id)
            .order_by(FaqExtractionSuggestion.created_at, FaqExtractionSuggestion.id)
        )
        items = list(result.all())
        all_ids = {
            uuid.UUID(message_id)
            for item in items
            for message_id in item.source_message_ids
        }
        if all_ids:
            messages_result = await session.exec(
                select(Message).where(Message.id.in_(all_ids))
            )
            by_id = {str(message.id): message for message in messages_result.all()}
        else:
            by_id = {}
        return [
            _to_suggestion_response(
                item,
                [
                    by_id[message_id]
                    for message_id in item.source_message_ids
                    if message_id in by_id
                    and by_id[message_id].conversation_id == item.conversation_id
                ],
            )
            for item in items
        ]

    @router.put(
        "/extraction/suggestions/{suggestion_id}",
        response_model=ExtractionSuggestionResponse,
    )
    async def edit_extraction_suggestion(
        suggestion_id: uuid.UUID,
        payload: ExtractionSuggestionEdit,
        session: AsyncSession = Depends(get_session),
    ):
        suggestion = await _get_suggestion_or_404(session, suggestion_id)
        if suggestion.status != "pending":
            raise HTTPException(status_code=409, detail="Suggestion is already reviewed")
        if payload.question is not None:
            suggestion.edited_question = (
                None
                if payload.question.strip() == suggestion.generated_question
                else payload.question.strip()
            )
        if payload.answer is not None:
            suggestion.edited_answer = (
                None
                if payload.answer.strip() == suggestion.generated_answer
                else payload.answer.strip()
            )
        suggestion.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await session.commit()
        return _to_suggestion_response(
            suggestion, await _source_messages_for_suggestion(session, suggestion)
        )

    @router.post(
        "/extraction/suggestions/{suggestion_id}/approve",
        response_model=ExtractionSuggestionResponse,
    )
    async def approve_extraction_suggestion(
        suggestion_id: uuid.UUID,
        payload: ExtractionSuggestionEdit,
        session: AsyncSession = Depends(get_session),
    ):
        suggestion = await _get_suggestion_or_404(session, suggestion_id)
        if suggestion.status != "pending":
            raise HTTPException(status_code=409, detail="Suggestion is already reviewed")
        question = (
            payload.question.strip()
            if payload.question is not None
            else suggestion.edited_question or suggestion.generated_question
        )
        answer = (
            payload.answer.strip()
            if payload.answer is not None
            else suggestion.edited_answer or suggestion.generated_answer
        )
        if not question or not answer:
            raise HTTPException(status_code=422, detail="Question and answer are required")
        suggestion.edited_question = (
            None if question == suggestion.generated_question else question
        )
        suggestion.edited_answer = (
            None if answer == suggestion.generated_answer else answer
        )
        tags = [] if suggestion.category.casefold() == "general" else [suggestion.category]
        entry = await service.create_entry(
            session, question=question, answer=answer, tags=tags
        )
        suggestion.status = "approved"
        suggestion.faq_entry_id = entry.id
        suggestion.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await session.commit()
        return _to_suggestion_response(
            suggestion, await _source_messages_for_suggestion(session, suggestion)
        )

    @router.post(
        "/extraction/suggestions/{suggestion_id}/dismiss",
        response_model=ExtractionSuggestionResponse,
    )
    async def dismiss_extraction_suggestion(
        suggestion_id: uuid.UUID, session: AsyncSession = Depends(get_session)
    ):
        suggestion = await _get_suggestion_or_404(session, suggestion_id)
        if suggestion.status != "pending":
            raise HTTPException(status_code=409, detail="Suggestion is already reviewed")
        suggestion.status = "dismissed"
        suggestion.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await session.commit()
        return _to_suggestion_response(
            suggestion, await _source_messages_for_suggestion(session, suggestion)
        )
