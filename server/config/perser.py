from langchain_core.documents import Document
import pymupdf4llm

def load_with_pymupdf4llm(file_path: str) -> list[Document]:
    pages = pymupdf4llm.to_markdown(file_path, page_chunks=True)
    return [
        Document(
            page_content=page.get("text", ""),
            metadata={"source": file_path, "page": idx},
        )
        for idx, page in enumerate(pages)
    ]