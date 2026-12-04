import base64
import logging
import re

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
import pymupdf
import pymupdf4llm

from config.settings import GOOGLE_API_KEY

logger = logging.getLogger(__name__)

_MATH_SYMBOLS_RE = re.compile(r"[=∑∫√±≤≥≠≈∞∂∇∆∏∈∉⊂⊃∪∩→←↔∀∃α-ωΑ-Ω]|\\frac|\\sum|\\int")
_VISION_PROMPT = (
    "Transcribe this STEM textbook/lecture page into clean GitHub-Flavored Markdown. "
    "Convert all mathematical equations, formulas, and symbols into LaTeX using `$...$` "
    "for inline math and `$$...$$` for display math. Preserve headings, lists, and tables. "
    "Return only the transcribed Markdown without extra commentary."
)


def is_math_heavy_page(text: str, page: pymupdf.Page) -> bool:
    """Return True if a PDF page likely contains math/diagrams needing Vision transcription."""
    if "\ufffd" in text or "<!-- Start of picture text -->" in text:
        return True

    stripped = text.strip()
    drawings_count = len(page.get_drawings())
    if drawings_count >= 25:
        return True

    if len(stripped) < 150 and (len(page.get_images()) > 0 or drawings_count > 5):
        return True

    math_hits = len(_MATH_SYMBOLS_RE.findall(text))
    if math_hits >= 5 or (len(stripped) > 0 and (math_hits / max(len(stripped), 1)) > 0.03):
        return True

    return False


def _extract_response_text(content: object) -> str:
    """Normalize LangChain AIMessage content (str or list of text blocks) to str."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "".join(parts).strip()
    return ""


def _transcribe_page_with_vision(page: pymupdf.Page) -> str:
    """Render a PDF page at 150 DPI and transcribe it to Markdown + LaTeX via Gemini Vision."""
    pix = page.get_pixmap(dpi=150)
    img_b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")

    llm = ChatGoogleGenerativeAI(
        model="gemini-3.5-flash-lite",
        api_key=GOOGLE_API_KEY,
    )
    message = HumanMessage(
        content=[
            {"type": "text", "text": _VISION_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}"}},
        ]
    )
    response = llm.invoke([message])
    return _extract_response_text(getattr(response, "content", ""))


def load_with_pymupdf4llm(
    file_path: str, pages: list[int] | None = None
) -> list[Document]:
    """Load PDF pages as markdown Documents, routing math-heavy pages to Gemini Vision."""
    try:
        kwargs = {"page_chunks": True}
        if pages is not None:
            kwargs["pages"] = pages
        chunks = pymupdf4llm.to_markdown(file_path, **kwargs)

        documents: list[Document] = []
        with pymupdf.open(file_path) as doc:
            for idx, page_chunk in enumerate(chunks):
                page_idx = pages[idx] if pages is not None and idx < len(pages) else idx
                text = page_chunk.get("text", "")

                if 0 <= page_idx < len(doc):
                    pdf_page = doc[page_idx]
                    if is_math_heavy_page(text, pdf_page):
                        try:
                            vision_text = _transcribe_page_with_vision(pdf_page)
                            if vision_text and vision_text.strip():
                                text = vision_text
                        except Exception as exc:
                            logger.warning(
                                "Gemini Vision transcription failed for %s page %s: %s",
                                file_path,
                                page_idx,
                                exc,
                            )

                documents.append(
                    Document(
                        page_content=text,
                        metadata={
                            "source": file_path,
                            "page": page_idx,
                        },
                    )
                )
        return documents
    finally:
        pymupdf.TOOLS.store_shrink(100)