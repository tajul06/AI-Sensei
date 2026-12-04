# Math-Heavy PDF Page Routing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Route math-heavy STEM PDF pages to Gemini Vision (`gemini-3.5-flash-lite`) rendered at 150 DPI for Markdown + LaTeX (`$...$`) transcription, keeping `pymupdf4llm` for plain-text pages and as the fallback on API failure.

**Architecture:** Run `pymupdf4llm.to_markdown` first in `server/config/perser.py`, score each page with a pure `is_math_heavy_page(text, page)` heuristic, and only render (`page.get_pixmap(dpi=150)`) and send flagged pages to Gemini Vision via `ChatGoogleGenerativeAI` (`GOOGLE_API_KEY` from `config.settings`). Any Vision exception or empty response falls back to the `pymupdf4llm` text, and `pymupdf.TOOLS.store_shrink(100)` always runs in `finally`.

**Tech Stack:** Python, `pymupdf` (`fitz`), `pymupdf4llm`, `langchain_google_genai` (`ChatGoogleGenerativeAI`), `langchain_core` (`HumanMessage`, `Document`), `pytest`.

**Spec:** `docs/superpowers/specs/2026-12-04-math-heavy-pdf-vision-routing-design.md`

## Global Constraints
- Render flagged pages at `dpi=150` using PyMuPDF (`page.get_pixmap(dpi=150)`).
- Preserve `pymupdf.TOOLS.store_shrink(100)` in `finally`.
- Preserve `load_with_pymupdf4llm(file_path: str, pages: list[int] | None = None) -> list[Document]` signature.
- Do not break existing tests in `server/tests/test_memory_optimization.py`.

## Review Focus
- **Plain-text STEM page:** `is_math_heavy_page` returns `False`, so Gemini Vision is never called and `pymupdf4llm` text is returned.
- **Math-heavy page (symbols, garbled glyphs, or sparse text + drawings/images):** `is_math_heavy_page` returns `True`, page is rendered at `dpi=150`, and Vision Markdown+LaTeX replaces `pymupdf4llm` text.
- **Gemini Vision API failure or empty response:** Exception is caught/logged and `pymupdf4llm` text is returned as fallback without crashing.
- **Subset `pages` argument (e.g., `pages=[1]`):** Only requested page indices are inspected, rendered, and returned with matching `metadata["page"]`.
- **Missing `GOOGLE_API_KEY` or Vision client error:** Gracefully falls back to `pymupdf4llm` text.

---

### Task 1: Add `is_math_heavy_page` heuristic and Gemini Vision transcription to `server/config/perser.py`

**Files:**
- Modify: `server/config/perser.py:1-26`
- Test: `server/tests/test_memory_optimization.py`

- [ ] **Step 1: Write failing tests in `server/tests/test_memory_optimization.py`**
  Add unit tests covering:
  1. `is_math_heavy_page` returns `False` for plain-text pages and `True` for math-heavy pages (e.g., high math/Greek symbol density, replacement char `\ufffd`, or sparse text with drawings/images).
  2. `load_with_pymupdf4llm` routes a math-heavy page to Gemini Vision (mocked) at `dpi=150` and returns its Markdown+LaTeX output.
  3. `load_with_pymupdf4llm` falls back to `pymupdf4llm` text when Gemini Vision raises an exception or returns empty text.
  4. `load_with_pymupdf4llm` skips Gemini Vision for plain-text pages.

- [ ] **Step 2: Run pytest to verify the new tests fail**
  Run: `pytest server/tests/test_memory_optimization.py -v`
  Expected: FAIL (`ImportError` or `AssertionError` because `is_math_heavy_page` / Vision routing does not exist yet).

- [ ] **Step 3: Implement `is_math_heavy_page`, `_transcribe_page_with_vision`, and routing in `server/config/perser.py`**
  - Add `is_math_heavy_page(text: str, page: pymupdf.Page) -> bool` checking:
    - Garbled replacement characters (`\ufffd`)
    - Math/Greek Unicode symbol density or equation patterns (`=`, `\frac`, `∑`, `∫`, `√`, `±`, `≤`, `≥`, `α`-`ω`, etc.)
    - Sparse text (`len(text.strip()) < 150`) combined with `len(page.get_images()) > 0` or `len(page.get_drawings()) > 5`
  - Add `_transcribe_page_with_vision(page: pymupdf.Page) -> str`:
    - Render `pix = page.get_pixmap(dpi=150)` and `img_bytes = pix.tobytes("png")`
    - Base64-encode and send via `ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", api_key=GOOGLE_API_KEY)` with a `HumanMessage` prompting Markdown + LaTeX (`$...$`) transcription.
  - Update `load_with_pymupdf4llm(file_path, pages=None)`:
    - Run `pymupdf4llm.to_markdown(file_path, **kwargs)` as before.
    - Open `pymupdf.open(file_path)` in a `with` block; for each page, if `is_math_heavy_page(text, doc[page_idx])`, try `_transcribe_page_with_vision(doc[page_idx])` and use it if non-empty, otherwise fall back to `pymupdf4llm` text.
    - Keep `pymupdf.TOOLS.store_shrink(100)` in `finally`.

- [ ] **Step 4: Run pytest to verify all tests pass**
  Run: `pytest server/tests/test_memory_optimization.py -v`
  Expected: PASS (all existing and new tests pass).

- [ ] **Step 5: Commit**
  Run: `git add server/config/perser.py server/tests/test_memory_optimization.py docs/superpowers/specs/2026-12-04-math-heavy-pdf-vision-routing-design.md docs/superpowers/plans/2026-12-04-math-heavy-pdf-vision-routing.md`
  Run: `git commit -m "feat: route math-heavy STEM PDF pages to Gemini Vision"`
