"""Knowledge admin endpoints — mounted under /admin/modules/knowledge (JWT-protected).

The parent router in app/main.py enforces admin auth for every module route;
this file only declares upload/list/delete/reprocess/search. Schemas live
here too: the module stays self-contained (nothing added to app/schemas/).
"""

import uuid
from datetime import datetime

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, insert
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.session import get_session
from app.modules.knowledge import service
from app.modules.knowledge.extract import UnsupportedType, validate_type
from app.models import Agent
from app.modules.faq.models import FaqEntry
from app.modules.knowledge.models import (
    Document,
    KnowledgeGroup,
    knowledge_group_agents,
    knowledge_group_documents,
    knowledge_group_faq_entries,
)

SNIPPET_CHARS = 400


class DocumentResponse(BaseModel):
    id: uuid.UUID
    filename: str
    mime_type: str
    size_bytes: int
    status: str
    error_detail: str | None
    chunk_count: int
    # False when extraction itself failed (e.g. a scanned PDF): no stored text
    can_reprocess: bool
    created_at: datetime
    updated_at: datetime


class SearchHit(BaseModel):
    document_id: uuid.UUID
    filename: str
    seq: int
    content: str  # snippet — the full chunk is noise for the panel
    similarity: float


class KnowledgeGroupPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    document_ids: list[uuid.UUID] = Field(default_factory=list)
    faq_entry_ids: list[uuid.UUID] = Field(default_factory=list)
    agent_ids: list[uuid.UUID] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return value.strip()


class KnowledgeGroupResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    document_ids: list[uuid.UUID]
    faq_entry_ids: list[uuid.UUID]
    agent_ids: list[uuid.UUID]
    created_at: datetime
    updated_at: datetime


class AgentKnowledgeGroupsPayload(BaseModel):
    group_ids: list[uuid.UUID] = Field(default_factory=list)


class AgentKnowledgeGroupsResponse(BaseModel):
    group_ids: list[uuid.UUID]


def _to_response(document: Document) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        filename=document.filename,
        mime_type=document.mime_type,
        size_bytes=document.size_bytes,
        status=document.status,
        error_detail=document.error_detail,
        chunk_count=document.chunk_count,
        can_reprocess=bool(document.content_text),
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


async def _ids_for_group(session: AsyncSession, table, value_column: str) -> dict[uuid.UUID, list[uuid.UUID]]:
    result = await session.exec(select(table.c.group_id, table.c[value_column]))
    grouped: dict[uuid.UUID, list[uuid.UUID]] = {}
    for group_id, value in result.all():
        grouped.setdefault(group_id, []).append(value)
    return grouped


async def _group_responses(
    session: AsyncSession, groups: list[KnowledgeGroup]
) -> list[KnowledgeGroupResponse]:
    document_ids = await _ids_for_group(
        session, knowledge_group_documents, "document_id"
    )
    faq_entry_ids = await _ids_for_group(
        session, knowledge_group_faq_entries, "faq_entry_id"
    )
    agent_ids = await _ids_for_group(session, knowledge_group_agents, "agent_id")
    return [
        KnowledgeGroupResponse(
            id=group.id,
            name=group.name,
            description=group.description,
            document_ids=document_ids.get(group.id, []),
            faq_entry_ids=faq_entry_ids.get(group.id, []),
            agent_ids=agent_ids.get(group.id, []),
            created_at=group.created_at,
            updated_at=group.updated_at,
        )
        for group in groups
    ]


async def _validate_group_members(
    session: AsyncSession, payload: KnowledgeGroupPayload
) -> None:
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail="Group name is required")
    if not payload.document_ids and not payload.faq_entry_ids:
        raise HTTPException(
            status_code=422,
            detail="A group must contain at least one document or FAQ entry",
        )

    checks = (
        (Document, payload.document_ids, "Document"),
        (FaqEntry, payload.faq_entry_ids, "FAQ entry"),
        (Agent, payload.agent_ids, "Agent"),
    )
    for model, ids, label in checks:
        unique_ids = set(ids)
        if not unique_ids:
            continue
        found = await session.exec(select(model.id).where(model.id.in_(unique_ids)))
        if set(found.all()) != unique_ids:
            raise HTTPException(status_code=422, detail=f"One or more {label}s do not exist")


async def _replace_group_links(
    session: AsyncSession,
    group_id: uuid.UUID,
    table,
    value_column: str,
    values: list[uuid.UUID],
) -> None:
    await session.execute(delete(table).where(table.c.group_id == group_id))
    unique_values = list(dict.fromkeys(values))
    if unique_values:
        await session.execute(
            insert(table),
            [
                {"group_id": group_id, value_column: value}
                for value in unique_values
            ],
        )


async def _get_or_404(session: AsyncSession, document_id: uuid.UUID) -> Document:
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )
    return document


def register(router: APIRouter) -> None:
    """Module hook target — declares the routes on the module's sub-router."""

    @router.get("/search", response_model=list[SearchHit])
    async def search_preview(
        q: str,
        top_k: int = 8,
        min_similarity: float = 0.0,
        agent_id: uuid.UUID | None = None,
        session: AsyncSession = Depends(get_session),
    ):
        """Retrieval preview for operators — what would the agent see?

        No similarity floor by default, so the panel can show the scores
        that tune the tool's threshold. Embeddings outage degrades to [].
        """
        hits = await service.search(
            session,
            q,
            top_k=top_k,
            min_similarity=min_similarity,
            agent_id=agent_id,
        )
        return [
            SearchHit(
                document_id=document.id,
                filename=document.filename,
                seq=chunk.seq,
                content=chunk.content[:SNIPPET_CHARS],
                similarity=round(similarity, 4),
            )
            for chunk, document, similarity in hits
        ]

    @router.get("/documents", response_model=list[DocumentResponse])
    async def list_documents(session: AsyncSession = Depends(get_session)):
        result = await session.exec(
            select(Document).order_by(Document.created_at.desc())
        )
        return [_to_response(d) for d in result.all()]

    @router.get("/groups", response_model=list[KnowledgeGroupResponse])
    async def list_groups(session: AsyncSession = Depends(get_session)):
        result = await session.exec(
            select(KnowledgeGroup).order_by(KnowledgeGroup.updated_at.desc())
        )
        return await _group_responses(session, list(result.all()))

    @router.post(
        "/groups",
        response_model=KnowledgeGroupResponse,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_group(
        payload: KnowledgeGroupPayload,
        session: AsyncSession = Depends(get_session),
    ):
        await _validate_group_members(session, payload)
        group = KnowledgeGroup(
            name=payload.name.strip(), description=(payload.description or "").strip() or None
        )
        session.add(group)
        await session.flush()
        await _replace_group_links(
            session, group.id, knowledge_group_documents, "document_id", payload.document_ids
        )
        await _replace_group_links(
            session,
            group.id,
            knowledge_group_faq_entries,
            "faq_entry_id",
            payload.faq_entry_ids,
        )
        await _replace_group_links(
            session, group.id, knowledge_group_agents, "agent_id", payload.agent_ids
        )
        await session.commit()
        return (await _group_responses(session, [group]))[0]

    @router.put("/groups/{group_id}", response_model=KnowledgeGroupResponse)
    async def update_group(
        group_id: uuid.UUID,
        payload: KnowledgeGroupPayload,
        session: AsyncSession = Depends(get_session),
    ):
        group = await session.get(KnowledgeGroup, group_id)
        if group is None:
            raise HTTPException(status_code=404, detail="Knowledge group not found")
        await _validate_group_members(session, payload)
        group.name = payload.name.strip()
        group.description = (payload.description or "").strip() or None
        group.updated_at = service._utcnow_naive()
        session.add(group)
        await _replace_group_links(
            session, group.id, knowledge_group_documents, "document_id", payload.document_ids
        )
        await _replace_group_links(
            session,
            group.id,
            knowledge_group_faq_entries,
            "faq_entry_id",
            payload.faq_entry_ids,
        )
        await _replace_group_links(
            session, group.id, knowledge_group_agents, "agent_id", payload.agent_ids
        )
        await session.commit()
        return (await _group_responses(session, [group]))[0]

    @router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_group(
        group_id: uuid.UUID, session: AsyncSession = Depends(get_session)
    ):
        group = await session.get(KnowledgeGroup, group_id)
        if group is None:
            raise HTTPException(status_code=404, detail="Knowledge group not found")
        await session.delete(group)
        await session.commit()

    @router.get(
        "/agents/{agent_id}/groups", response_model=AgentKnowledgeGroupsResponse
    )
    async def list_agent_groups(
        agent_id: uuid.UUID, session: AsyncSession = Depends(get_session)
    ):
        agent = await session.get(Agent, agent_id)
        if agent is None:
            raise HTTPException(status_code=404, detail="Agent not found")
        result = await session.exec(
            select(knowledge_group_agents.c.group_id).where(
                knowledge_group_agents.c.agent_id == agent_id
            )
        )
        return AgentKnowledgeGroupsResponse(group_ids=list(result.all()))

    @router.put(
        "/agents/{agent_id}/groups", response_model=AgentKnowledgeGroupsResponse
    )
    async def update_agent_groups(
        agent_id: uuid.UUID,
        payload: AgentKnowledgeGroupsPayload,
        session: AsyncSession = Depends(get_session),
    ):
        agent = await session.get(Agent, agent_id)
        if agent is None:
            raise HTTPException(status_code=404, detail="Agent not found")
        group_ids = set(payload.group_ids)
        if group_ids:
            result = await session.exec(
                select(KnowledgeGroup.id).where(KnowledgeGroup.id.in_(group_ids))
            )
            if set(result.all()) != group_ids:
                raise HTTPException(status_code=422, detail="One or more groups do not exist")
        await session.execute(
            delete(knowledge_group_agents).where(
                knowledge_group_agents.c.agent_id == agent_id
            )
        )
        unique_group_ids = list(dict.fromkeys(payload.group_ids))
        if unique_group_ids:
            await session.execute(
                insert(knowledge_group_agents),
                [
                    {"agent_id": agent_id, "group_id": group_id}
                    for group_id in unique_group_ids
                ],
            )
        await session.commit()
        return AgentKnowledgeGroupsResponse(group_ids=unique_group_ids)

    @router.post(
        "/documents",
        response_model=DocumentResponse,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def upload_document(
        file: UploadFile,
        background_tasks: BackgroundTasks,
        session: AsyncSession = Depends(get_session),
    ):
        """Accept the file and process it in the background (poll the list)."""
        filename = file.filename or ""
        try:
            validate_type(filename, file.content_type)
        except UnsupportedType as exc:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)
            )

        # Content-Length can lie — cap what we actually read instead
        data = await file.read(service.MAX_UPLOAD_BYTES + 1)
        if len(data) > service.MAX_UPLOAD_BYTES:
            limit_mb = service.MAX_UPLOAD_BYTES // (1024 * 1024)
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds the {limit_mb} MB limit",
            )
        if not data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="The file is empty"
            )

        try:
            document = await service.create_document(
                session, filename=filename, mime_type=file.content_type, data=data
            )
        except service.DuplicateDocument:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This document was already uploaded",
            )
        # Commit BEFORE scheduling: the job opens its own session and must
        # find the row.
        await session.commit()
        background_tasks.add_task(service.process_document, document.id, data)
        return _to_response(document)

    @router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_document(
        document_id: uuid.UUID, session: AsyncSession = Depends(get_session)
    ):
        document = await _get_or_404(session, document_id)
        await session.delete(document)  # chunks go with it (FK cascade)
        await session.commit()

    @router.post(
        "/documents/{document_id}/reprocess",
        response_model=DocumentResponse,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def reprocess_document(
        document_id: uuid.UUID,
        background_tasks: BackgroundTasks,
        session: AsyncSession = Depends(get_session),
    ):
        """Re-chunk + re-embed from the stored text — also recovers `error` docs."""
        document = await _get_or_404(session, document_id)
        if service.is_busy(document):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The document is still being processed",
            )
        if not document.content_text:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="No stored text to reprocess — delete the document and upload it again",
            )
        await service.mark_for_reprocess(session, document)
        await session.commit()
        background_tasks.add_task(service.process_document, document.id)
        return _to_response(document)
