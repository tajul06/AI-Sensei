"""Tests for memory-bounded PDF upload, parsing, and vectorstore ingestion."""

import io
from pathlib import Path
from types import SimpleNamespace

import pytest

from services import pdf_loader


class _ChunkOnlyStream:
    """File-like stream that fails if read() is called without a bounded chunk size."""

    def __init__(self, data: bytes) -> None:
        self._buf = io.BytesIO(data)
        self.read_sizes: list[int | None] = []

    def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        if size is None or size < 0:
            raise AssertionError("Unbounded read() called; expected chunked streaming read")
        return self._buf.read(size)


@pytest.mark.asyncio
async def test_save_uploaded_files_streams_in_chunks(tmp_path, monkeypatch):
    """Streaming upload must read in bounded chunks instead of buffering the whole file."""
    monkeypatch.setattr(pdf_loader, "UPLOAD_DIR", str(tmp_path))
    payload = b"%PDF-1.4\n" + (b"x" * (2 * 1024 * 1024 + 123))
    stream = _ChunkOnlyStream(payload)
    upload = SimpleNamespace(filename="lecture.pdf", content_type="application/pdf", file=stream)

    entries = await pdf_loader.save_uploaded_files_async([upload])

    assert len(entries) == 1
    saved_path, orig_name = entries[0]
    assert orig_name == "lecture.pdf"
    assert Path(saved_path).read_bytes() == payload
    assert all(s is not None and s > 0 for s in stream.read_sizes)
    assert len(stream.read_sizes) >= 3


@pytest.mark.asyncio
async def test_save_uploaded_files_rejects_oversized_file_and_cleans_up(tmp_path, monkeypatch):
    """Uploads exceeding max_bytes must raise ValueError and leave no partial file on disk."""
    monkeypatch.setattr(pdf_loader, "UPLOAD_DIR", str(tmp_path))
    payload = b"a" * 2048
    stream = _ChunkOnlyStream(payload)
    upload = SimpleNamespace(filename="huge.pdf", content_type="application/pdf", file=stream)

    with pytest.raises(ValueError, match="exceeds maximum"):
        await pdf_loader.save_uploaded_files_async([upload], max_bytes=1024)

    assert list(tmp_path.iterdir()) == []


def _create_sample_pdf(path: Path, pages: list[str]) -> Path:
    import pymupdf

    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    doc.save(str(path))
    doc.close()
    return path


def test_load_with_pymupdf4llm_returns_per_page_documents(tmp_path):
    """pymupdf4llm loader should emit per-page Documents instead of one huge string."""
    from config.perser import load_with_pymupdf4llm

    pdf_path = _create_sample_pdf(tmp_path / "stem.pdf", ["Page one theorem", "Page two proof"])
    docs = load_with_pymupdf4llm(str(pdf_path))

    assert len(docs) == 2
    assert "Page one theorem" in docs[0].page_content
    assert "Page two proof" in docs[1].page_content
    assert docs[0].metadata["source"] == str(pdf_path)
    assert docs[0].metadata["page"] == 0
    assert docs[1].metadata["page"] == 1


@pytest.mark.asyncio
async def test_load_pdf_documents_async_uses_pypdf_without_langchain_community(tmp_path):
    """Non-STEM PDF loading should use pypdf directly without langchain_community."""
    pdf_path = _create_sample_pdf(tmp_path / "bangla.pdf", ["First page text", "Second page text"])

    docs = await pdf_loader.load_pdf_documents_async(str(pdf_path), "Bangla")

    assert len(docs) == 2
    assert "First page text" in docs[0].page_content
    assert "Second page text" in docs[1].page_content
    assert not hasattr(pdf_loader, "PyPDFLoader")


@pytest.mark.asyncio
async def test_load_and_embed_documents_batches_embed_and_upsert(tmp_path, monkeypatch):
    """Ingestion must embed and upsert in bounded batches instead of all chunks at once."""
    import asyncio
    from langchain_core.documents import Document
    from services import load_vectorstore

    monkeypatch.setattr(pdf_loader, "UPLOAD_DIR", str(tmp_path))
    pdf_path = _create_sample_pdf(tmp_path / "source.pdf", ["Hello world"])

    embed_batch_sizes: list[int] = []
    upsert_batch_sizes: list[int] = []

    class _FakeIndex:
        def upsert(self, vectors):
            upsert_batch_sizes.append(len(vectors))

    async def _fake_embed(texts):
        embed_batch_sizes.append(len(texts))
        return [[0.1, 0.2] for _ in texts]

    async def _fake_save(files):
        return [(str(pdf_path), "source.pdf")]

    async def _fake_load(path, subject, pages=None):
        return [Document(page_content="doc", metadata={"source": path})]

    async def _fake_chunk(docs, subject):
        return [Document(page_content=f"chunk {i}", metadata={"page": 0}) for i in range(5)]

    async def _fake_record(user_id, subject, filename):
        return None

    async def _fake_cleanup(path):
        return None

    async def _fake_page_count(path):
        return 1

    monkeypatch.setattr(load_vectorstore, "get_pinecone_index", lambda: _FakeIndex())
    monkeypatch.setattr(load_vectorstore, "create_embeddings_async", _fake_embed)
    monkeypatch.setattr(load_vectorstore, "save_uploaded_files_async", _fake_save)
    monkeypatch.setattr(load_vectorstore, "get_pdf_page_count_async", _fake_page_count)
    monkeypatch.setattr(load_vectorstore, "load_pdf_documents_async", _fake_load)
    monkeypatch.setattr(load_vectorstore, "chunk_documents_async", _fake_chunk)
    monkeypatch.setattr(load_vectorstore, "record_uploaded_file", _fake_record)
    monkeypatch.setattr(load_vectorstore, "cleanup_file_async", _fake_cleanup)

    upload = SimpleNamespace(filename="source.pdf", content_type="application/pdf", file=io.BytesIO(b"pdf"))
    monkeypatch.setattr(load_vectorstore, "check_pdf_health", lambda docs: {"total_pages": len(docs), "flagged_pages": []})
    await load_vectorstore.load_and_embed_documents([upload], "Bangla", "user-1", batch_size=2)

    assert embed_batch_sizes == [2, 2, 1]
    assert upsert_batch_sizes == [2, 2, 1]


@pytest.mark.asyncio
async def test_load_and_embed_documents_serializes_concurrent_ingestions(tmp_path, monkeypatch):
    """Concurrent uploads must be serialized to prevent overlapping memory spikes."""
    import asyncio
    from langchain_core.documents import Document
    from services import load_vectorstore

    active = 0
    max_active = 0

    class _FakeIndex:
        def upsert(self, vectors):
            return None

    async def _fake_embed(texts):
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.05)
        active -= 1
        return [[0.1] for _ in texts]

    async def _fake_save(files):
        return [(str(tmp_path / f.filename), f.filename) for f in files]

    async def _fake_load(path, subject, pages=None):
        return [Document(page_content="doc", metadata={"source": path})]

    async def _fake_chunk(docs, subject):
        return [Document(page_content="chunk 0", metadata={"page": 0})]

    async def _fake_record(user_id, subject, filename):
        return None

    async def _fake_cleanup(path):
        return None

    async def _fake_page_count(path):
        return 1

    monkeypatch.setattr(load_vectorstore, "get_pinecone_index", lambda: _FakeIndex())
    monkeypatch.setattr(load_vectorstore, "create_embeddings_async", _fake_embed)
    monkeypatch.setattr(load_vectorstore, "save_uploaded_files_async", _fake_save)
    monkeypatch.setattr(load_vectorstore, "get_pdf_page_count_async", _fake_page_count)
    monkeypatch.setattr(load_vectorstore, "load_pdf_documents_async", _fake_load)
    monkeypatch.setattr(load_vectorstore, "chunk_documents_async", _fake_chunk)
    monkeypatch.setattr(load_vectorstore, "record_uploaded_file", _fake_record)
    monkeypatch.setattr(load_vectorstore, "cleanup_file_async", _fake_cleanup)

    u1 = SimpleNamespace(filename="a.pdf", content_type="application/pdf", file=io.BytesIO(b"a"))
    u2 = SimpleNamespace(filename="b.pdf", content_type="application/pdf", file=io.BytesIO(b"b"))

    monkeypatch.setattr(load_vectorstore, "check_pdf_health", lambda docs: {"total_pages": len(docs), "flagged_pages": []})
    await asyncio.gather(
        load_vectorstore.load_and_embed_documents([u1], "Bangla", "user-1"),
        load_vectorstore.load_and_embed_documents([u2], "Bangla", "user-2"),
    )

    assert max_active == 1


@pytest.mark.asyncio
async def test_load_and_embed_documents_processes_pages_in_bounded_batches(tmp_path, monkeypatch):
    """Multi-page PDFs must be loaded, chunked, and embedded in bounded page windows."""
    from services import load_vectorstore

    monkeypatch.setattr(pdf_loader, "UPLOAD_DIR", str(tmp_path))
    pdf_path = _create_sample_pdf(
        tmp_path / "multipage.pdf",
        [f"Page {i} content for testing bounded memory" for i in range(5)],
    )

    upserted_ids: list[str] = []
    loaded_page_batches: list[list[int] | None] = []

    class _FakeIndex:
        def upsert(self, vectors):
            upserted_ids.extend(v[0] for v in vectors)

    async def _fake_embed(texts):
        return [[0.1, 0.2] for _ in texts]

    async def _fake_save(files):
        return [(str(pdf_path), "multipage.pdf")]

    async def _fake_record(user_id, subject, filename):
        return None

    async def _fake_cleanup(path):
        return None

    orig_load = pdf_loader.load_pdf_documents_async

    async def _spy_load(path, subject, pages=None):
        loaded_page_batches.append(pages)
        return await orig_load(path, subject, pages=pages)

    monkeypatch.setattr(load_vectorstore, "get_pinecone_index", lambda: _FakeIndex())
    monkeypatch.setattr(load_vectorstore, "create_embeddings_async", _fake_embed)
    monkeypatch.setattr(load_vectorstore, "save_uploaded_files_async", _fake_save)
    monkeypatch.setattr(load_vectorstore, "load_pdf_documents_async", _spy_load)
    monkeypatch.setattr(load_vectorstore, "record_uploaded_file", _fake_record)
    monkeypatch.setattr(load_vectorstore, "cleanup_file_async", _fake_cleanup)

    upload = SimpleNamespace(filename="multipage.pdf", content_type="application/pdf", file=io.BytesIO(b"pdf"))
    monkeypatch.setattr(load_vectorstore, "check_pdf_health", lambda docs: {"total_pages": len(docs), "flagged_pages": []})
    await load_vectorstore.load_and_embed_documents(
        [upload], "Bangla", "user-1", batch_size=10, page_batch_size=2
    )

    assert loaded_page_batches == [[0, 1], [2, 3], [4]]
    assert len(upserted_ids) == 5
    assert len(set(upserted_ids)) == 5  # IDs must be unique across page batches


class _FakePage:
    """Minimal pymupdf.Page stub for testing is_math_heavy_page."""

    def __init__(self, images=None, drawings=None):
        self._images = images or []
        self._drawings = drawings or []

    def get_images(self):
        return self._images

    def get_drawings(self):
        return self._drawings


def test_is_math_heavy_page_heuristics():
    from config.perser import is_math_heavy_page

    plain_page = _FakePage()
    assert is_math_heavy_page("This is a standard biology paragraph about cell division and mitosis.", plain_page) is False

    # Garbled replacement character
    assert is_math_heavy_page("Solve for x: \ufffd + 2 = 5", plain_page) is True

    # High math/Greek symbol density
    assert is_math_heavy_page("Let ∫_0^∞ e^{-αx^2} dx = √π / (2√α) where ∑_{i=1}^n x_i ≤ β", plain_page) is True

    # Sparse text with drawings
    drawing_page = _FakePage(drawings=[{} for _ in range(6)])
    assert is_math_heavy_page("Fig 1.", drawing_page) is True

    # Sparse text with images
    image_page = _FakePage(images=[(1,)])
    assert is_math_heavy_page("Eq (1)", image_page) is True

    # pymupdf4llm picture-text placeholder (stripped equations) even on long text
    long_prose = "Find an equation of the line tangent to the graph of at " * 5
    assert is_math_heavy_page(f"{long_prose}\n<!-- Start of picture text -->\n(3.8)<br><!-- End of picture text -->", plain_page) is True

    # Heavy vector drawings (e.g. vector-rendered math/diagrams) even on long text
    heavy_drawing_page = _FakePage(drawings=[{} for _ in range(25)])
    assert is_math_heavy_page(long_prose, heavy_drawing_page) is True


def test_load_with_pymupdf4llm_routes_math_heavy_page_to_vision_at_150_dpi(tmp_path, monkeypatch):
    from config import perser

    pdf_path = _create_sample_pdf(tmp_path / "math.pdf", ["Plain intro page", "x = y + 1"])
    vision_calls = []

    def _fake_transcribe(page):
        pix = page.get_pixmap(dpi=150)
        vision_calls.append((page.number, pix.width > 0))
        return "Transcribed: $x = y + 1$"

    monkeypatch.setattr(perser, "is_math_heavy_page", lambda text, page: page.number == 1)
    monkeypatch.setattr(perser, "_transcribe_page_with_vision", _fake_transcribe)

    docs = perser.load_with_pymupdf4llm(str(pdf_path))

    assert len(docs) == 2
    assert "Plain intro page" in docs[0].page_content
    assert docs[1].page_content == "Transcribed: $x = y + 1$"
    assert vision_calls == [(1, True)]


def test_load_with_pymupdf4llm_falls_back_on_vision_failure_or_empty(tmp_path, monkeypatch):
    from config import perser

    pdf_path = _create_sample_pdf(tmp_path / "fallback.pdf", ["Fallback page one", "Fallback page two"])

    def _failing_or_empty_transcribe(page):
        if page.number == 0:
            raise RuntimeError("Gemini API timeout")
        return "   "

    monkeypatch.setattr(perser, "is_math_heavy_page", lambda text, page: True)
    monkeypatch.setattr(perser, "_transcribe_page_with_vision", _failing_or_empty_transcribe)

    docs = perser.load_with_pymupdf4llm(str(pdf_path))

    assert len(docs) == 2
    assert "Fallback page one" in docs[0].page_content
    assert "Fallback page two" in docs[1].page_content


def test_load_with_pymupdf4llm_skips_vision_for_plain_text_pages(tmp_path, monkeypatch):
    from config import perser

    pdf_path = _create_sample_pdf(tmp_path / "plain.pdf", ["Just plain text without math."])
    called = False

    def _unexpected_transcribe(page):
        nonlocal called
        called = True
        return "Should not be called"

    monkeypatch.setattr(perser, "_transcribe_page_with_vision", _unexpected_transcribe)

    docs = perser.load_with_pymupdf4llm(str(pdf_path))

    assert len(docs) == 1
    assert "Just plain text without math." in docs[0].page_content
    assert called is False


def test_extract_response_text_handles_list_content():
    from config.perser import _extract_response_text

    assert _extract_response_text("  hello  ") == "hello"
    assert _extract_response_text([{"type": "text", "text": "$$f(x)=\\frac{1}{x}$$"}]) == "$$f(x)=\\frac{1}{x}$$"
    assert _extract_response_text(None) == ""
