"""
Security tests for path traversal vulnerabilities in file upload functionality.
"""

import pytest
from pathlib import Path
from services.pdf_loader import sanitize_filename


class TestPathTraversalSecurity:
    """Test suite for path traversal attack prevention."""
    
    def test_sanitize_basic_filename(self):
        """Test that normal filenames pass through."""
        assert sanitize_filename("document.pdf") == "document.pdf"
        assert sanitize_filename("my_file_123.pdf") == "my_file_123.pdf"
        assert sanitize_filename("Test-Document.pdf") == "Test-Document.pdf"
    
    def test_sanitize_path_traversal_unix(self):
        """Test that Unix-style path traversal is blocked."""
        # Parent directory references
        assert ".." not in sanitize_filename("../../../etc/passwd")
        assert "/" not in sanitize_filename("../config/settings.py")
        
        # Should remove path separators
        result = sanitize_filename("../../etc/passwd")
        assert "/" not in result
        assert "\\" not in result
        assert ".." not in result
    
    def test_sanitize_path_traversal_windows(self):
        """Test that Windows-style path traversal is blocked."""
        # Backslash separators
        assert "\\" not in sanitize_filename("..\\..\\..\\Windows\\System32\\config\\SAM")
        assert "\\" not in sanitize_filename("C:\\sensitive\\file.txt")
        
        result = sanitize_filename("..\\config\\settings.py")
        assert "\\" not in result
        assert ".." not in result
    
    def test_sanitize_null_byte_injection(self):
        """Test that null byte injection is prevented."""
        result = sanitize_filename("file.pdf\x00.txt")
        assert "\x00" not in result
        assert result == "file.pdf.txt"
    
    def test_sanitize_absolute_paths(self):
        """Test that absolute paths are stripped to basename."""
        assert sanitize_filename("/etc/passwd") == "passwd"
        assert sanitize_filename("C:\\Windows\\System32\\file.txt") == "file.txt"
        assert sanitize_filename("/var/www/html/index.html") == "index.html"
    
    def test_sanitize_special_characters(self):
        """Test that special characters are replaced."""
        # Unsafe characters should be replaced with underscores
        result = sanitize_filename("file<name>.pdf")
        assert "<" not in result
        assert ">" not in result
        
        result = sanitize_filename("file|name:test?.pdf")
        assert "|" not in result
        assert ":" not in result
        assert "?" not in result
    
    def test_sanitize_leading_trailing_dots(self):
        """Test that leading/trailing dots are removed."""
        assert not sanitize_filename("document.pdf").startswith(".")
        assert not sanitize_filename("...document.pdf").startswith(".")
        assert not sanitize_filename("document.pdf...").endswith("...")
    
    def test_sanitize_long_filename(self):
        """Test that excessively long filenames are truncated."""
        long_name = "a" * 300 + ".pdf"
        result = sanitize_filename(long_name)
        assert len(result) <= 255
        assert result.endswith(".pdf")
    
    def test_sanitize_empty_filename(self):
        """Test that empty filenames raise an error."""
        with pytest.raises(ValueError, match="cannot be empty"):
            sanitize_filename("")
        
        with pytest.raises(ValueError, match="cannot be empty"):
            sanitize_filename(None)
    
    def test_sanitize_only_dots_and_slashes(self):
        """Test that filenames consisting only of dots and slashes are rejected."""
        with pytest.raises(ValueError, match="invalid or empty after sanitization"):
            sanitize_filename("../../..")
        
        with pytest.raises(ValueError, match="invalid or empty after sanitization"):
            sanitize_filename("////")
    
    def test_sanitize_unicode_filename(self):
        """Test that unicode filenames are handled correctly."""
        # Unicode should be preserved for valid characters
        result = sanitize_filename("документ.pdf")
        assert len(result) > 0
        
        result = sanitize_filename("文档.pdf")
        assert len(result) > 0
    
    def test_path_resolution_check(self):
        """Test that resolved paths stay within upload directory."""
        from services.pdf_loader import UPLOAD_DIR
        
        # Simulate what happens in save_uploaded_files
        upload_dir_resolved = Path(UPLOAD_DIR).resolve()
        
        # Safe filename
        safe_name = sanitize_filename("document.pdf")
        safe_path = (Path(UPLOAD_DIR) / safe_name).resolve()
        assert str(safe_path).startswith(str(upload_dir_resolved))
        
        # Even after sanitization, verify path resolution
        potentially_unsafe = sanitize_filename("../../../etc/passwd")
        test_path = (Path(UPLOAD_DIR) / potentially_unsafe).resolve()
        assert str(test_path).startswith(str(upload_dir_resolved))
    
    def test_sanitize_preserves_extension(self):
        """Test that file extensions are preserved."""
        assert sanitize_filename("document.pdf").endswith(".pdf")
        assert sanitize_filename("image.png").endswith(".png")
        assert sanitize_filename("archive.tar.gz").endswith(".tar.gz")
    
    def test_sanitize_multiple_extensions(self):
        """Test handling of multiple extensions."""
        result = sanitize_filename("backup.tar.gz")
        assert ".tar.gz" in result or result.endswith(".gz")
    
    def test_sanitize_no_extension(self):
        """Test filenames without extensions."""
        result = sanitize_filename("README")
        assert len(result) > 0
        assert result == "README"
    
    def test_sanitize_hidden_files(self):
        """Test that hidden file markers are handled."""
        # Leading dots should be stripped
        result = sanitize_filename(".htaccess")
        assert result == "htaccess"
    
    def test_sanitize_mixed_attack_vectors(self):
        """Test combination of multiple attack techniques."""
        # Combine path traversal, null bytes, and special chars
        malicious = "../../../etc/passwd\x00<script>alert('xss')</script>.pdf"
        result = sanitize_filename(malicious)
        
        assert ".." not in result
        assert "/" not in result
        assert "\\" not in result
        assert "\x00" not in result
        assert "<" not in result
        assert ">" not in result
        assert "script" in result or result  # Some chars will be replaced
        
    def test_sanitize_symlink_attempt(self):
        """Test that symlink-style names are sanitized."""
        # While this doesn't create actual symlinks, test name sanitization
        result = sanitize_filename("/proc/self/fd/1")
        assert "/" not in result
        assert result != "/proc/self/fd/1"
