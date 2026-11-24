import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.models import Document, DocumentStatus, ExtractionResult, ReviewEdit
from app.repositories import documents as repo
from app.repositories.documents import FieldChange


def make_document(db: Session, **overrides: object) -> Document:
    values: dict[str, object] = {
        "filename": "invoice.pdf",
        "storage_path": "storage/invoice.pdf",
        "content_type": "application/pdf",
        "size_bytes": 1234,
    }
    values.update(overrides)
    return repo.create_document(db, **values)  # type: ignore[arg-type]


def save_result(db: Session, document_id: uuid.UUID, **overrides: object) -> ExtractionResult:
    values: dict[str, object] = {
        "raw_text_source": "text_layer",
        "raw_llm_output": {"vendor_name": "ACME", "total": "10.00"},
        "fields": {"vendor_name": "ACME", "total": "10.00"},
        "validation_errors": None,
    }
    values.update(overrides)
    return repo.save_extraction_result(db, document_id=document_id, **values)  # type: ignore[arg-type]


# --- create / get -------------------------------------------------------------------


def test_create_document_sets_defaults(db: Session) -> None:
    document = make_document(db)

    assert isinstance(document.id, uuid.UUID)
    assert document.status == DocumentStatus.PENDING
    assert document.error_message is None
    assert document.created_at is not None
    assert document.updated_at is not None


def test_create_document_uses_given_id(db: Session) -> None:
    document_id = uuid.uuid4()
    document = make_document(db, document_id=document_id)
    assert document.id == document_id


def test_get_document_returns_document_or_none(db: Session) -> None:
    document = make_document(db)

    assert repo.get_document(db, document.id) is document
    assert repo.get_document(db, uuid.uuid4()) is None


def test_invalid_status_is_rejected(db: Session) -> None:
    document = make_document(db)
    document.status = "not-a-status"  # type: ignore[assignment]
    with pytest.raises(StatementError):
        db.flush()


# --- list ---------------------------------------------------------------------------


def test_list_documents_newest_first_with_pagination(db: Session) -> None:
    now = datetime.now(UTC)
    # Inside one transaction now() is constant, so set distinct timestamps explicitly.
    created = []
    for i in range(5):
        document = make_document(db, filename=f"doc-{i}.pdf")
        document.created_at = now - timedelta(minutes=i)
        created.append(document)
    db.flush()

    first_page = repo.list_documents(db, limit=2, offset=0)
    second_page = repo.list_documents(db, limit=2, offset=2)

    assert [d.filename for d in first_page] == ["doc-0.pdf", "doc-1.pdf"]
    assert [d.filename for d in second_page] == ["doc-2.pdf", "doc-3.pdf"]


def test_list_documents_filters_by_status(db: Session) -> None:
    pending = make_document(db)
    failed = make_document(db)
    repo.update_status(db, failed, DocumentStatus.FAILED, error_message="boom")

    assert repo.list_documents(db, status=DocumentStatus.FAILED) == [failed]
    assert repo.list_documents(db, status=DocumentStatus.PENDING) == [pending]
    assert len(repo.list_documents(db)) == 2


# --- extraction result upsert --------------------------------------------------------


def test_save_extraction_result_creates_result(db: Session) -> None:
    document = make_document(db)

    result = save_result(db, document.id)

    assert result.document_id == document.id
    assert result.fields == {"vendor_name": "ACME", "total": "10.00"}
    db.refresh(document)
    assert document.extraction == result


def test_save_extraction_result_twice_keeps_one_row_with_latest_values(db: Session) -> None:
    document = make_document(db)

    first = save_result(db, document.id)
    second = save_result(
        db,
        document.id,
        raw_text_source="ocr",
        raw_llm_output="not json",
        fields=None,
        validation_errors=[{"loc": ["total"], "msg": "Field required"}],
    )

    count = db.scalar(
        select(func.count())
        .select_from(ExtractionResult)
        .where(ExtractionResult.document_id == document.id)
    )
    assert count == 1
    assert second.id == first.id  # same row, updated in place
    assert second.raw_text_source == "ocr"
    assert second.fields is None
    assert second.validation_errors == [{"loc": ["total"], "msg": "Field required"}]


def test_database_rejects_a_second_extraction_row(db: Session) -> None:
    """The unique constraint is the safety net behind the upsert."""
    document = make_document(db)
    save_result(db, document.id)

    db.add(ExtractionResult(document_id=document.id, raw_text_source="ocr", raw_llm_output={}))
    with pytest.raises(IntegrityError):
        db.flush()


# --- edits and status ----------------------------------------------------------------


def test_add_edits(db: Session) -> None:
    document = make_document(db)

    edits = repo.add_edits(
        db,
        document.id,
        [FieldChange("total", "10.00", "12.00"), FieldChange("vendor_name", None, "ACME")],
    )

    assert [(e.field_name, e.old_value, e.new_value) for e in edits] == [
        ("total", "10.00", "12.00"),
        ("vendor_name", None, "ACME"),
    ]
    db.refresh(document)
    assert len(document.edits) == 2


def test_update_status_sets_and_clears_error_message(db: Session) -> None:
    document = make_document(db)

    repo.update_status(db, document, DocumentStatus.FAILED, error_message="LLM timeout")
    assert document.status == DocumentStatus.FAILED
    assert document.error_message == "LLM timeout"

    repo.update_status(db, document, DocumentStatus.PROCESSING)
    assert document.status == DocumentStatus.PROCESSING
    assert document.error_message is None


def test_deleting_document_deletes_extraction_and_edits(db: Session) -> None:
    document = make_document(db)
    save_result(db, document.id)
    repo.add_edits(db, document.id, [FieldChange("total", "1", "2")])

    db.delete(document)
    db.flush()

    assert db.scalar(select(func.count()).select_from(ExtractionResult)) == 0
    assert db.scalar(select(func.count()).select_from(ReviewEdit)) == 0
