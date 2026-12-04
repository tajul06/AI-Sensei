from langchain_core.documents import Document
from .subjects import GROUPS


class RecursiveCharacterTextSplitter:
    """Lightweight recursive text splitter avoiding heavy langchain_text_splitters imports."""

    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
        separators: list[str] | None = None,
    ) -> None:
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = separators if separators is not None else ["\n\n", "\n", " ", ""]

    def _split_text(self, text: str, separators: list[str]) -> list[str]:
        if len(text) <= self.chunk_size:
            return [text] if text else []

        separator = separators[-1]
        new_separators: list[str] = []
        for idx, sep in enumerate(separators):
            if sep == "" or sep in text:
                separator = sep
                new_separators = separators[idx + 1 :]
                break

        splits = list(text) if separator == "" else text.split(separator)
        joiner = "" if separator == "" else separator

        final_chunks: list[str] = []
        good_splits: list[str] = []
        for s in splits:
            if not s:
                continue
            if len(s) < self.chunk_size:
                good_splits.append(s)
            else:
                if good_splits:
                    final_chunks.extend(self._merge_splits(good_splits, joiner))
                    good_splits = []
                if not new_separators:
                    # Hard-slice oversized segment when no finer separator remains
                    step = max(1, self.chunk_size - self.chunk_overlap)
                    for start in range(0, len(s), step):
                        final_chunks.append(s[start : start + self.chunk_size])
                else:
                    final_chunks.extend(self._split_text(s, new_separators))

        if good_splits:
            final_chunks.extend(self._merge_splits(good_splits, joiner))
        return final_chunks

    def _merge_splits(self, splits: list[str], separator: str) -> list[str]:
        docs: list[str] = []
        current: list[str] = []
        total = 0
        sep_len = len(separator)

        for d in splits:
            d_len = len(d)
            added = d_len + (sep_len if current else 0)
            if total + added > self.chunk_size and current:
                docs.append(separator.join(current))
                while total > self.chunk_overlap or (
                    total + d_len + (sep_len if current else 0) > self.chunk_size and current
                ):
                    removed = current.pop(0)
                    total -= len(removed) + (sep_len if current else 0)
            current.append(d)
            total += d_len + (sep_len if len(current) > 1 else 0)

        if current:
            docs.append(separator.join(current))
        return docs

    def split_text(self, text: str) -> list[str]:
        """Split a string into overlapping chunks."""
        return self._split_text(text, self.separators)

    def split_documents(self, documents: list[Document]) -> list[Document]:
        """Split Documents into chunked Documents preserving metadata."""
        chunks: list[Document] = []
        for doc in documents:
            for text in self.split_text(doc.page_content):
                chunks.append(Document(page_content=text, metadata=dict(doc.metadata)))
        return chunks

GROUP_CHUNK_CONFIG: dict[str, dict[str]] ={
    "stem": {
        "chunk_size": 800,"overlap": 150,"split_on":"section"
    },
    "pros": {
        "chunk_size": 1200,"overlap": 100,"split_on":"paragraph"
    },
    "math": {
        "chunk_size": 600,"overlap": 200,"split_on":"theorem_example"
    },
}

DEFAULT_CHUNK_CONFIG : dict = {
    "chunk_size": 1000, 
    "overlap": 150,
    "split_on": "paragraph"
}

SEPARATORS_BY_SPLIT_ON: dict[str, list[str]] = {
    # Section breaks: blank lines, then headings, then sentence, then word.
    "section": ["\n\n\n", "\n\n", "\n", ". ", " ", ""],
    # Theorem/example boundaries first, then normal paragraph/sentence breaks.
    "theorem_example": [
        "\nTheorem", "\nExample", "\nProof", "\nDefinition",
        "\n\n", "\n", ". ", " ", "",
    ],
    # Plain paragraph-first splitting for prose subjects.
    "paragraph": ["\n\n", "\n", ". ", " ", ""],
}
DEFAULT_SEPARATORS = SEPARATORS_BY_SPLIT_ON["paragraph"]

def get_chunk_config(group:str) -> dict:
    """
    Returns the chunking configuration for a given group. If the group is not recognized, it defaults to DEFAULT_CHUNK_CONFIG.
    """
    return GROUP_CHUNK_CONFIG.get(group, DEFAULT_CHUNK_CONFIG) 


def get_splitter(group:str) -> RecursiveCharacterTextSplitter:
    """
    Returns a RecursiveCharacterTextSplitter configured for the given group.
    If the group is not recognized, it defaults to a generic splitter configuration.
    """
    chunk_config = get_chunk_config(group)
    separators = SEPARATORS_BY_SPLIT_ON.get(chunk_config["split_on"], DEFAULT_SEPARATORS)

    return RecursiveCharacterTextSplitter(
        chunk_size=chunk_config["chunk_size"],
        chunk_overlap=chunk_config["overlap"],
        separators=separators
    )

_uncovered = GROUPS - set(GROUP_CHUNK_CONFIG)
if _uncovered:
    import warnings
    warnings.warn( f"Chunking configuration is missing for the following groups: {_uncovered}."
                  f" Default chunking configuration will be used for these groups.", UserWarning    )