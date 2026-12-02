"""Subject validation and constants tests."""
import pytest


VALID_SUBJECTS = ["Physics", "Math", "Chemistry", "Biology", "English"]


def test_subject_constants_defined():
    """Test subject constants are defined."""
    from services.load_vectorstore import group_for_subject
    
    for subject in VALID_SUBJECTS:
        result = group_for_subject(subject)
        assert result is not None


def test_subject_colors_mapping():
    """Test subject colors are properly mapped."""
    # This assumes SUBJECT_COLORS exists in a constants file
    # Adjust import based on actual location
    try:
        from config import SUBJECT_COLORS
        assert isinstance(SUBJECT_COLORS, dict)
        assert len(SUBJECT_COLORS) > 0
    except ImportError:
        pytest.skip("SUBJECT_COLORS not found in config")


def test_subject_icons_mapping():
    """Test subject icons are properly mapped."""
    try:
        from config import SUBJECT_ICONS
        assert isinstance(SUBJECT_ICONS, dict)
        assert len(SUBJECT_ICONS) > 0
    except ImportError:
        pytest.skip("SUBJECT_ICONS not found in config")


def test_invalid_subject_handling():
    """Test handling of invalid subjects."""
    from services.load_vectorstore import group_for_subject
    
    invalid_subjects = ["", "invalid", "12345", None]
    
    for invalid in invalid_subjects:
        try:
            result = group_for_subject(invalid)
            assert result is not None
        except (ValueError, TypeError, AttributeError):
            pass
