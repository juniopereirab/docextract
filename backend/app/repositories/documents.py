"""All database access for documents, extraction results and review edits.

Repository functions take a Session and never commit. The caller (a route or a service)
decides when the unit of work is complete and commits once, so several repository calls
can succeed or fail together.
"""

import uuid
from collections.abc import Iterable, Sequence
from typing import Any, NamedTuple

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Document, DocumentStatus, ExtractionResult, ReviewEdit


class FieldChange(NamedTuple):
    field_name: str
    old_value: str | None
    new_value: str | None


def create_document(
    db: Session,
    *,
    filename: str,
    storage_path: str,
    content_type: str,
    size_bytes: int,
    document_id: uuid.UUID | None = None,
) -> Document:
    """Add a new document in `pending` status.

    Pass `document_id` when the id must be known before the row exists (for example, to
    name the stored file after it).
    """
    document = Document(
        id=document_id or uuid.uuid4(),
        filename=filename,
        storage_path=storage_path,
        content_type=content_type,
        size_bytes=size_bytes,
        status=DocumentStatus.PENDING,
    )
    db.add(document)
    # flush sends the INSERT now (inside the open transaction) so database defaults like
    # created_at are filled in. Nothing is permanent until the caller commits.
    db.flush()
    db.refresh(document)
    return document


def get_document(db: Session, document_id: uuid.UUID) -> Document | None:
    return db.get(Document, document_id)


def list_documents(
    db: Session,
    *,
    limit: int = 50,
    offset: int = 0,
    status: DocumentStatus | None = None,
) -> Sequence[Document]:
    """Newest first. `id` breaks ties so pagination is stable when timestamps are equal."""
    query = select(Document).order_by(Document.created_at.desc(), Document.id)
    if status is not None:
        query = query.where(Document.status == status)
    return db.scalars(query.limit(limit).offset(offset)).all()


def save_extraction_result(
    db: Session,
    *,
    document_id: uuid.UUID,
    raw_text_source: str,
    raw_llm_output: Any,
    fields: dict[str, Any] | None,
    validation_errors: list[dict[str, Any]] | None,
) -> ExtractionResult:
    """Insert the document's extraction result, or replace it if one already exists.

    This is a single atomic statement (INSERT ... ON CONFLICT DO UPDATE), relying on the
    unique constraint on document_id. Running it twice for the same document leaves
    exactly one row with the latest values, which makes re-processing idempotent.
    """
    values = {
        "raw_text_source": raw_text_source,
        "raw_llm_output": raw_llm_output,
        "fields": fields,
        "validation_errors": validation_errors,
    }
    statement = (
        insert(ExtractionResult)
        .values(id=uuid.uuid4(), document_id=document_id, **values)
        .on_conflict_do_update(
            index_elements=[ExtractionResult.document_id],
            set_={**values, "created_at": func.now()},
        )
        .returning(ExtractionResult)
    )
    # populate_existing: if this ExtractionResult is already loaded in the session,
    # overwrite its attributes with the values the database just returned.
    return db.scalars(statement, execution_options={"populate_existing": True}).one()


def add_edits(
    db: Session, document_id: uuid.UUID, changes: Iterable[FieldChange]
) -> list[ReviewEdit]:
    edits = [
        ReviewEdit(
            document_id=document_id,
            field_name=change.field_name,
            old_value=change.old_value,
            new_value=change.new_value,
        )
        for change in changes
    ]
    db.add_all(edits)
    db.flush()
    return edits


def update_status(
    db: Session,
    document: Document,
    status: DocumentStatus,
    error_message: str | None = None,
) -> Document:
    """Change the status. `error_message` is cleared unless the new status sets one."""
    document.status = status
    document.error_message = error_message
    db.flush()
    return document
