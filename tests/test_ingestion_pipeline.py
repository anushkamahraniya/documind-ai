import numpy as np
import pytest

from app.config import Settings
from app.ingestion.pipeline import IngestionPipeline, IngestOutcome
from app.ingestion.registry import DocumentRegistry
from app.ingestion.schemas import IngestionStatus
from app.ingestion.validation import FileValidationError


@pytest.fixture
def pipeline(tmp_path):
    settings = Settings(raw_dir=tmp_path / "raw", processed_dir=tmp_path / "processed",
                        chunk_size=50, chunk_overlap=10, max_upload_mb=1)
    fake_embed = lambda texts: np.ones((len(texts), 4))  # noqa: E731
    return IngestionPipeline(settings, embed_fn=fake_embed)


def test_ingest_pdf_end_to_end(pipeline, make_pdf):
    data = make_pdf(["Leave is 18 days per year.", "Laptops are encrypted."], header="Internal", footer=True)
    result = pipeline.ingest("policy.pdf", data)

    rec = result.record
    assert result.outcome is IngestOutcome.CREATED
    assert rec.status is IngestionStatus.CHUNKED and rec.error is None
    assert rec.num_pages == 2 and rec.num_chunks >= 1

    chunks = pipeline.get_chunks(rec.doc_id, "local")
    assert len(chunks) == rec.num_chunks
    first = chunks[0]
    assert first["doc_id"] == rec.doc_id and first["owner_id"] == "local"
    assert first["filename"] == "policy.pdf" and first["chunk_id"] == f"{rec.doc_id}_00000"
    assert first["page_start"] == 1
    assert pipeline._raw_path(rec).read_bytes() == data


def test_each_format_ingests(pipeline, make_docx):
    docx = make_docx(lambda d: (d.add_heading("Intro", 1), d.add_paragraph("Hello world.")))
    for name, data in [("a.docx", docx), ("b.txt", b"Plain text."), ("c.md", b"# Title\nBody.")]:
        rec = pipeline.ingest(name, data).record
        assert rec.status is IngestionStatus.CHUNKED, (name, rec.error)


def test_duplicate_upload_is_not_reprocessed(pipeline):
    first = pipeline.ingest("notes.txt", b"Same content.")
    second = pipeline.ingest("copy-of-notes.txt", b"Same content.")
    assert second.outcome is IngestOutcome.DUPLICATE
    assert second.record.doc_id == first.record.doc_id
    assert len(pipeline.list_documents("local")) == 1


def test_same_name_new_content_is_an_update(pipeline):
    first = pipeline.ingest("notes.txt", b"Version one.").record
    result = pipeline.ingest("notes.txt", b"Version two, changed.")
    assert result.outcome is IngestOutcome.UPDATED
    assert result.record.doc_id == first.doc_id and result.record.version == 2
    chunks = pipeline.get_chunks(first.doc_id, "local")
    assert [c["text"] for c in chunks] == ["Version two, changed."]
    assert chunks[0]["version"] == 2


def test_users_never_share_documents(pipeline):
    a = pipeline.ingest("x.txt", b"Shared text.", owner_id="alice").record
    b = pipeline.ingest("x.txt", b"Shared text.", owner_id="bob")
    assert b.outcome is IngestOutcome.CREATED and b.record.doc_id != a.doc_id
    assert [d.doc_id for d in pipeline.list_documents("alice")] == [a.doc_id]
    for action in (lambda: pipeline.get_chunks(a.doc_id, "bob"), lambda: pipeline.delete(a.doc_id, "bob")):
        with pytest.raises(KeyError):
            action()
    assert pipeline.get_chunks(a.doc_id, "alice")  # alice's data untouched


def test_delete_removes_files_and_registry_entry(pipeline):
    rec = pipeline.ingest("x.txt", b"Delete me.").record
    raw, chunks = pipeline._raw_path(rec), pipeline._chunks_path(rec)
    assert raw.exists() and chunks.exists()
    pipeline.delete(rec.doc_id, "local")
    assert not raw.exists() and not chunks.exists()
    assert pipeline.list_documents("local") == []


def test_reindex_with_another_strategy(pipeline):
    rec = pipeline.ingest("x.txt", b"One two. Three four. Five six.", strategy="sentence").record
    assert rec.chunk_strategy == "sentence"
    for strategy in ("fixed", "semantic"):
        rec = pipeline.reindex(rec.doc_id, "local", strategy=strategy)
        assert rec.status is IngestionStatus.CHUNKED and rec.chunk_strategy == strategy
        assert {c["strategy"] for c in pipeline.get_chunks(rec.doc_id, "local")} == {strategy}


def test_unparseable_file_is_recorded_as_failed(pipeline, make_pdf):
    rec = pipeline.ingest("scan.pdf", make_pdf([""])).record
    assert rec.status is IngestionStatus.FAILED
    assert "scanned" in rec.error and rec.num_chunks == 0


def test_rejected_upload_creates_no_record(pipeline):
    with pytest.raises(FileValidationError):
        pipeline.ingest("fake.pdf", b"not a pdf")
    with pytest.raises(FileValidationError):
        pipeline.ingest("big.txt", b"x" * (2 * 1024 * 1024))
    assert pipeline.list_documents("local") == []


def test_registry_persists_across_instances(pipeline, tmp_path):
    rec = pipeline.ingest("x.txt", b"Persist me.").record
    reloaded = DocumentRegistry(tmp_path / "processed" / "registry.json")
    assert reloaded.get(rec.doc_id) == rec
