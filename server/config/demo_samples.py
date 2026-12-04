"""Read-only demo sample files and shared Pinecone namespace for guest users."""

DEMO_NAMESPACE = "demo-samples"

DEMO_SAMPLE_FILES: dict[str, list[dict]] = {
    "Math": [
        {
            "id": "demo_math",
            "filename": "calculus-volume-1_-_WEB chap 3.1& 3.2-001.pdf",
            "uploaded_at": "2026-01-01T00:00:00+00:00",
            "readonly": True,
        }
    ],
    "Chemistry": [
        {
            "id": "demo_chemistry",
            "filename": "chemistry-2e_-_WEB-001.pdf",
            "uploaded_at": "2026-01-01T00:00:00+00:00",
            "readonly": True,
        }
    ],
    "History": [
        {
            "id": "demo_history",
            "filename": "World_History_Volume_1-WEB-001.pdf",
            "uploaded_at": "2026-01-01T00:00:00+00:00",
            "readonly": True,
        }
    ],
}
