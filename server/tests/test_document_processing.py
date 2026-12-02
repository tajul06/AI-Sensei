"""Document processing and embedding tests."""
import pytest
from unittest.mock import Mock, patch, MagicMock
from config.chunking import get_chunk_config, get_splitter
from config.subjects import group_for_subject
from services.load_vectorstore import load_and_embed_documents


def test_group_for_subject_valid():
    """Test group mapping for valid subjects."""
    assert group_for_subject("Math") == "math"
    assert group_for_subject("Physics") == "stem"
    assert group_for_subject("Bangla") == "pros"


def test_group_for_subject_invalid():
    """Test group mapping for invalid subject raises ValueError."""
    with pytest.raises(ValueError):
        group_for_subject("invalid_subject")


def test_chunk_config_structure():
    """Test chunk config has required fields."""
    config = get_chunk_config("pros")
    
    assert "chunk_size" in config
    assert "overlap" in config
    assert isinstance(config["chunk_size"], int)
    assert isinstance(config["overlap"], int)
    assert config["chunk_size"] > config["overlap"]


def test_chunk_config_stem_specific():
    """Test stem group has specific chunk config."""
    config = get_chunk_config("stem")
    
    assert config is not None
    assert config["chunk_size"] == 800
    assert config["overlap"] == 150


def test_get_splitter_returns_valid():
    """Test splitter creation returns valid object."""
    splitter = get_splitter("stem")
    
    assert splitter is not None
    assert hasattr(splitter, "split_text")


def test_splitter_splits_text():
    """Test splitter actually splits text."""
    splitter = get_splitter("pros")
    text = "This is a test. " * 1000
    
    chunks = splitter.split_text(text)
    
    assert len(chunks) > 1


def test_chunk_config_math_specific():
    """Test math group has theorem-specific config."""
    config = get_chunk_config("math")
    
    assert config["chunk_size"] == 600
    assert config["overlap"] == 200
    assert config["split_on"] == "theorem_example"
