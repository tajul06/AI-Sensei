"""Index demo sample PDFs into the shared Pinecone demo namespace.

Run from ``server/``:
    python -m scripts.index_demo_pdfs
"""

import asyncio
from pathlib import Path

from config.demo_samples import DEMO_NAMESPACE
from logger import logger
from services.load_vectorstore import load_and_embed_documents

PDF_DIR = Path(__file__).resolve().parents[2] / "test pdf"

DEMO_PDFS: list[tuple[str, str]] = [
    ("World_History_Volume_1-WEB-001.pdf", "History"),
    ("calculus-volume-1_-_WEB chap 3.1& 3.2-001.pdf", "Math"),
    ("chemistry-2e_-_WEB-001.pdf", "Chemistry"),
]


class _LocalUploadFile:
    """Lightweight UploadFile-compatible wrapper around a local PDF path."""

    def __init__(self, path: Path, content_type: str = "application/pdf") -> None:
        self.filename = path.name
        self.content_type = content_type
        self.file = open(path, "rb")

    async def read(self, size: int = -1) -> bytes:
        return self.file.read(size)

    async def seek(self, offset: int) -> int:
        return self.file.seek(offset)

    def close(self) -> None:
        self.file.close()


async def index_demo_pdfs() -> None:
    """Load and embed the three demo PDFs into the shared demo Pinecone namespace."""
    for filename, subject in DEMO_PDFS:
        pdf_path = PDF_DIR / filename
        if not pdf_path.is_file():
            raise FileNotFoundError(f"Demo PDF not found: {pdf_path}")

        logger.info(f"[DEMO_INDEX] Indexing '{filename}' under subject '{subject}'...")
        upload = _LocalUploadFile(pdf_path)
        try:
            await load_and_embed_documents(
                [upload],
                subject=subject,
                user_id=DEMO_NAMESPACE,
                namespace=DEMO_NAMESPACE,
                record_file=False,
            )
        finally:
            upload.close()
        logger.info(f"[DEMO_INDEX] Finished indexing '{filename}'.")


if __name__ == "__main__":
    asyncio.run(index_demo_pdfs())
