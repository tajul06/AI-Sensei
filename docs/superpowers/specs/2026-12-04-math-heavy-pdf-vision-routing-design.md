# Math-Heavy PDF Page Routing to Gemini Vision

## Intent & Why
Improve Markdown + LaTeX (`$...$`) extraction accuracy for **physics, chemistry, and math** PDFs—where `pymupdf4llm` can mangle equations, symbols, and diagrams—while keeping plain-text pages fast and cheap.

## Goals & Non-Goals
- **Goals:**
  - Detect math-heavy pages in STEM PDFs and transcribe them via Gemini Vision (`gemini-3.5-flash-lite` / configured Vision model) into Markdown with LaTeX (`$...$`).
  - Keep `pymupdf4llm` as the default for plain-text pages and as the automatic fallback if Gemini Vision fails.
  - Preserve MuPDF memory hygiene (`pymupdf.TOOLS.store_shrink(100)`).
- **Non-Goals:**
  - Replacing `pypdf` for non-STEM subjects.
  - Changing the `load_pdf_documents` / `load_pdf_documents_async` public signatures.

## Constraints
- Render flagged pages at `dpi=150` using PyMuPDF (`page.get_pixmap(dpi=150)`).
- Must not break existing callers or tests in `server/tests/test_memory_optimization.py`.

## Approaches Considered
1. **`pymupdf4llm` first, then heuristic filter → Gemini Vision (Chosen):** Run `pymupdf4llm.to_markdown` first, score each page for math-heavy signals (math/Greek Unicode density, garbled glyphs, sparse text with images/drawings, equation patterns), and only render + send flagged pages to Gemini Vision.
   - *Tradeoff:* Runs `pymupdf4llm` on all pages, but makes fallback instant and keeps plain-text pages fast.
2. **PyMuPDF font/drawing pre-scan → split to Vision or `pymupdf4llm`:** Inspect raw PyMuPDF blocks/fonts before extraction.
   - *Tradeoff:* Avoids `pymupdf4llm` on Vision pages, but adds font-inspection complexity and requires a second pass on API failure.

## Design
- In `server/config/perser.py`:
  - Add a pure helper `is_math_heavy_page(text: str, page: pymupdf.Page) -> bool` using text/symbol heuristics and page drawing/image counts.
  - Add a helper to render a page (`page.get_pixmap(dpi=150)`) to PNG bytes and call Gemini Vision with a prompt to transcribe the page into Markdown with LaTeX (`$...$`).
  - In `load_with_pymupdf4llm(file_path, pages=None)`, run `pymupdf4llm.to_markdown` first; for each flagged page, attempt Gemini Vision transcription and fall back to the `pymupdf4llm` text on any exception.
- **Left to the builder:** Exact Gemini client/SDK call (matching the repo's existing Gemini setup and API key env var), concurrency/rate-limit handling if multiple pages are flagged, and unit tests with mocked Vision responses.
