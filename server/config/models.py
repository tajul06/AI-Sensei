import os

EMBEDDING_PROVIDER = "gemini"  # Options: "huggingface", "voyage", "gemini", "openai", etc.
HF_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
VOYAGE_MODEL = "voyage-context-4"
GEMINI_EMBEDDING_MODEL = "gemini-embedding-2"
EMBEDDING_DIMENSION = 768  # gemini-embedding-2: 768, voyage-3: 1024, voyage-3-lite: 512

GEMINI_MODEL ="gemini-3.5-flash-lite"

NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
NVIDIA_ROUTER_MODEL = os.getenv("NVIDIA_MODEL", "meta/llama-3.3-70b-instruct")
