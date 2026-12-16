from collections.abc import Sequence
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.investigations.models import KnowledgeChunk, KnowledgeDocument


class KnowledgeRepository:
    """Database queries for knowledge documents and chunks. Never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_document_by_source(
        self,
        workspace_id: UUID,
        source_type: str,
        source_uri: str,
    ) -> KnowledgeDocument | None:
        """Fetch a knowledge document by its tenant-scoped source identity."""
        stmt = select(KnowledgeDocument).where(
            KnowledgeDocument.workspace_id == workspace_id,
            KnowledgeDocument.source_type == source_type,
            KnowledgeDocument.source_uri == source_uri,
        )
        return await self._session.scalar(stmt)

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
                index_elements=["workspace_id", "source_type", "source_uri"],
                index_where=text("source_uri IS NOT NULL"),
                set_={
                    "project_id": project_id,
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
