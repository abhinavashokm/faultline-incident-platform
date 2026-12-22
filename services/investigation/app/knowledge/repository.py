from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import KNOWLEDGE_DOCUMENT_STATUS_READY
from app.investigations.models import KnowledgeChunk, KnowledgeDocument


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """A knowledge chunk returned from vector similarity search."""

    chunk_id: UUID
    document_id: UUID
    document_title: str
    source_type: str
    content: str
    score: float


class KnowledgeRepository:
    """Database queries for knowledge documents and chunks. Never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_document_by_source(
        self,
        workspace_id: UUID,
        source_type: str,
        source_uri: str,
        *,
        project_id: UUID | None = None,
    ) -> KnowledgeDocument | None:
        """Fetch a knowledge document by its tenant-scoped source identity."""
        stmt = select(KnowledgeDocument).where(
            KnowledgeDocument.workspace_id == workspace_id,
            KnowledgeDocument.source_type == source_type,
            KnowledgeDocument.source_uri == source_uri,
        )
        if project_id is not None:
            stmt = stmt.where(KnowledgeDocument.project_id == project_id)
        return await self._session.scalar(stmt)

    async def get_first_document_chunk(
        self,
        workspace_id: UUID,
        document_id: UUID,
    ) -> KnowledgeChunk | None:
        """Fetch the first chunk of a knowledge document within the workspace."""
        stmt = (
            select(KnowledgeChunk)
            .where(
                KnowledgeChunk.workspace_id == workspace_id,
                KnowledgeChunk.document_id == document_id,
            )
            .order_by(KnowledgeChunk.chunk_index.asc())
            .limit(1)
        )
        return await self._session.scalar(stmt)

    async def get_document_by_id(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        document_id: UUID,
        source_type: str,
    ) -> KnowledgeDocument | None:
        """Fetch a knowledge document by ID scoped to workspace, project, and source type."""
        stmt = select(KnowledgeDocument).where(
            KnowledgeDocument.workspace_id == workspace_id,
            KnowledgeDocument.project_id == project_id,
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.source_type == source_type,
        )
        return await self._session.scalar(stmt)

    async def list_documents_by_source_type(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        source_type: str,
    ) -> list[KnowledgeDocument]:
        """List knowledge documents for a project and source type ordered by most recent update."""
        stmt = (
            select(KnowledgeDocument)
            .where(
                KnowledgeDocument.workspace_id == workspace_id,
                KnowledgeDocument.project_id == project_id,
                KnowledgeDocument.source_type == source_type,
            )
            .order_by(KnowledgeDocument.updated_at.desc(), KnowledgeDocument.created_at.desc())
        )
        result = await self._session.scalars(stmt)
        return list(result)

    async def get_document_chunks(
        self,
        *,
        workspace_id: UUID,
        document_id: UUID,
    ) -> list[KnowledgeChunk]:
        """Fetch all chunks for a knowledge document ordered by chunk index."""
        stmt = (
            select(KnowledgeChunk)
            .where(
                KnowledgeChunk.workspace_id == workspace_id,
                KnowledgeChunk.document_id == document_id,
            )
            .order_by(KnowledgeChunk.chunk_index.asc())
        )
        result = await self._session.scalars(stmt)
        return list(result)

    async def delete_document(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        document_id: UUID,
        source_type: str,
    ) -> bool:
        """Delete a tenant-scoped knowledge document (cascades to its chunks)."""
        stmt = (
            delete(KnowledgeDocument)
            .where(
                KnowledgeDocument.workspace_id == workspace_id,
                KnowledgeDocument.project_id == project_id,
                KnowledgeDocument.id == document_id,
                KnowledgeDocument.source_type == source_type,
            )
            .returning(KnowledgeDocument.id)
        )
        deleted_id = await self._session.scalar(stmt)
        await self._session.flush()
        return deleted_id is not None

    async def upsert_pending_document(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID | None,
        title: str,
        source_type: str,
        source_uri: str | None,
        content_hash: str,
    ) -> KnowledgeDocument:
        """Insert or update a knowledge document and mark it pending."""
        if source_uri is None:
            document = KnowledgeDocument(
                id=uuid4(),
                workspace_id=workspace_id,
                project_id=project_id,
                title=title,
                source_type=source_type,
                source_uri=None,
                content_hash=content_hash,
                status="pending",
            )
            self._session.add(document)
            await self._session.flush()
            return document

        stmt = (
            pg_insert(KnowledgeDocument)
            .values(
                id=uuid4(),
                workspace_id=workspace_id,
                project_id=project_id,
                title=title,
                source_type=source_type,
                source_uri=source_uri,
                content_hash=content_hash,
                status="pending",
            )
            .on_conflict_do_update(
                index_elements=["workspace_id", "project_id", "source_type", "source_uri"],
                index_where=text("source_uri IS NOT NULL"),
                set_={
                    "title": title,
                    "content_hash": content_hash,
                    "status": "pending",
                    "updated_at": func.now(),
                },
            )
            .returning(KnowledgeDocument)
        )
        document = await self._session.scalar(stmt)
        if document is None:
            raise RuntimeError("Upsert knowledge_documents returned no row")
        return document

    async def replace_document_chunks(
        self,
        *,
        workspace_id: UUID,
        document_id: UUID,
        chunks: Sequence[KnowledgeChunk],
    ) -> None:
        """Delete existing chunks for a document and insert the replacement chunks."""
        await self._session.execute(
            delete(KnowledgeChunk).where(
                KnowledgeChunk.workspace_id == workspace_id,
                KnowledgeChunk.document_id == document_id,
            )
        )
        if chunks:
            self._session.add_all(chunks)
        await self._session.flush()

    async def set_document_status(
        self,
        *,
        workspace_id: UUID,
        document_id: UUID,
        status: str,
    ) -> None:
        """Update the indexing status of a knowledge document."""
        await self._session.execute(
            update(KnowledgeDocument)
            .where(
                KnowledgeDocument.workspace_id == workspace_id,
                KnowledgeDocument.id == document_id,
            )
            .values(status=status, updated_at=func.now())
        )
        await self._session.flush()

    async def search_similar_chunks(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        query_embedding: Sequence[float],
        embedding_model: str,
        source_type: str,
        limit: int,
        min_score: float,
    ) -> list[RetrievedChunk]:
        """Return top-k knowledge chunks ordered by cosine similarity above min_score."""
        if limit <= 0:
            return []

        distance_expr = KnowledgeChunk.embedding.cosine_distance(list(query_embedding))
        similarity_expr = (1.0 - distance_expr).label("similarity")

        stmt = (
            select(
                KnowledgeChunk.id,
                KnowledgeChunk.document_id,
                KnowledgeDocument.title,
                KnowledgeDocument.source_type,
                KnowledgeChunk.content,
                similarity_expr,
            )
            .join(
                KnowledgeDocument,
                (KnowledgeChunk.workspace_id == KnowledgeDocument.workspace_id)
                & (KnowledgeChunk.document_id == KnowledgeDocument.id),
            )
            .where(
                KnowledgeChunk.workspace_id == workspace_id,
                KnowledgeChunk.project_id == project_id,
                KnowledgeDocument.workspace_id == workspace_id,
                KnowledgeDocument.project_id == project_id,
                KnowledgeDocument.status == KNOWLEDGE_DOCUMENT_STATUS_READY,
                KnowledgeChunk.embedding_model == embedding_model,
                KnowledgeDocument.source_type == source_type,
                distance_expr <= (1.0 - min_score),
            )
            .order_by(distance_expr.asc())
            .limit(limit)
        )

        result = await self._session.execute(stmt)
        chunks: list[RetrievedChunk] = []
        for chunk_id, document_id, document_title, doc_source_type, content, similarity in result:
            score = float(similarity)
            if score < min_score:
                continue
            chunks.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    document_id=document_id,
                    document_title=document_title,
                    source_type=doc_source_type,
                    content=content,
                    score=score,
                )
            )
        return chunks
