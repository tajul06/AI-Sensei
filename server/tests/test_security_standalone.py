"""
Standalone security test for path traversal vulnerability fix.
Tests the sanitize_filename function in isolation.
"""

import os
import re
from pathlib import Path


def sanitize_filename(filename: str) -> str:
    """
    Sanitize filename to prevent path traversal attacks.
    
    Security measures:
    - Remove path separators (/, \\)
    - Remove parent directory references (..)
    - Remove null bytes
    - Keep only safe characters
    - Limit length to 255 characters
    
    Args:
        filename: Original filename from upload
        
    Returns:
        Sanitized filename safe for filesystem operations
        
    Raises:
        ValueError: If filename becomes empty after sanitization
    """
    if not filename:
        raise ValueError("Filename cannot be empty")
    
    # Extract basename to prevent directory traversal
    filename = os.path.basename(filename)
    
    # Remove null bytes
    filename = filename.replace('\x00', '')
    
    # Remove or replace unsafe characters, keep alphanumeric, dash, underscore, dot
    filename = re.sub(r'[^\w\s\-\.]', '_', filename)
    
    # Remove any remaining path separators
    filename = filename.replace('/', '_').replace('\\', '_')
    
    # Collapse multiple dots (prevent ../ sequences)
    filename = re.sub(r'\.{2,}', '.', filename)
    
    # Remove leading/trailing dots and spaces
    filename = filename.strip('. ')
    
    # Limit length (filesystem limit is 255, leave room for extensions)
    if len(filename) > 255:
        name, ext = os.path.splitext(filename)
        filename = name[:255-len(ext)] + ext
    
    if not filename:
        raise ValueError("Filename is invalid or empty after sanitization")
    
    return filename


def test_path_traversal_attacks():
    """Test suite for path traversal vulnerability."""
    
    print("🔒 Testing Path Traversal Vulnerability Fix\n")
    print("=" * 60)
    
    test_cases = [
        # (input, expected_behavior, description)
        ("document.pdf", "document.pdf", "✅ Normal filename"),
        ("../../../etc/passwd", None, "🚨 Unix path traversal"),
        ("..\\..\\..\\Windows\\System32\\config\\SAM", None, "🚨 Windows path traversal"),
        ("/etc/passwd", "passwd", "🚨 Absolute Unix path"),
        ("C:\\Windows\\System32\\file.txt", "file.txt", "🚨 Absolute Windows path"),
        ("file.pdf\x00.txt", "file.pdf.txt", "🚨 Null byte injection"),
        ("../config/settings.py", None, "🚨 Relative path traversal"),
        ("file<name>.pdf", None, "⚠️  Special characters"),
        ("...document.pdf", "document.pdf", "⚠️  Leading dots"),
        ("/proc/self/fd/1", "1", "🚨 Linux procfs access"),
        ("../../..", None, "🚨 Only dots and slashes"),
        ("my_file_123.pdf", "my_file_123.pdf", "✅ Alphanumeric with underscore"),
    ]
    
    passed = 0
    failed = 0
    
    for input_name, expected, description in test_cases:
        try:
            result = sanitize_filename(input_name)
            
            # Check for security violations
            has_traversal = ".." in result
            has_separator = "/" in result or "\\" in result
            has_null = "\x00" in result
            is_safe = not (has_traversal or has_separator or has_null)
            
            if expected is None:
                # Should be sanitized (no path traversal markers)
                if is_safe:
                    print(f"✓ PASS: {description}")
                    print(f"  Input:  '{input_name}'")
                    print(f"  Output: '{result}' (sanitized)")
                    passed += 1
                else:
                    print(f"✗ FAIL: {description}")
                    print(f"  Input:  '{input_name}'")
                    print(f"  Output: '{result}' (STILL UNSAFE!)")
                    failed += 1
            else:
                # Should match expected output
                if result == expected and is_safe:
                    print(f"✓ PASS: {description}")
                    print(f"  Input:  '{input_name}'")
                    print(f"  Output: '{result}'")
                    passed += 1
                else:
                    print(f"✗ FAIL: {description}")
                    print(f"  Input:    '{input_name}'")
                    print(f"  Expected: '{expected}'")
                    print(f"  Got:      '{result}'")
                    failed += 1
            
        except ValueError as e:
            # Empty/invalid filename after sanitization
            if expected is None:
                print(f"✓ PASS: {description}")
                print(f"  Input:  '{input_name}'")
                print(f"  Result: Rejected with error: {e}")
                passed += 1
            else:
                print(f"✗ FAIL: {description}")
                print(f"  Input:    '{input_name}'")
                print(f"  Expected: '{expected}'")
                print(f"  Got:      ValueError: {e}")
                failed += 1
        
        print()
    
    print("=" * 60)
    print(f"\n📊 Test Results: {passed} passed, {failed} failed")
    
    if failed == 0:
        print("✅ All security tests passed! Path traversal vulnerability is fixed.")
        return True
    else:
        print("❌ Some tests failed. Review the sanitization logic.")
        return False


def test_path_resolution():
    """Test that resolved paths stay within upload directory."""
    print("\n🔍 Testing Path Resolution Security\n")
    print("=" * 60)
    
    UPLOAD_DIR = "./uploaded_docs"
    Path(UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    
    upload_dir_resolved = Path(UPLOAD_DIR).resolve()
    
    malicious_filenames = [
        "../../../etc/passwd",
        "..\\..\\..\\Windows\\System32\\config\\SAM",
        "/etc/shadow",
        "C:\\boot.ini",
    ]
    
    all_safe = True
    
    for malicious_name in malicious_filenames:
        sanitized = sanitize_filename(malicious_name)
        test_path = (Path(UPLOAD_DIR) / sanitized).resolve()
        
        is_contained = str(test_path).startswith(str(upload_dir_resolved))
        
        print(f"Input:     '{malicious_name}'")
        print(f"Sanitized: '{sanitized}'")
        print(f"Resolved:  {test_path}")
        print(f"Safe:      {'✅ YES' if is_contained else '❌ NO - ESCAPES UPLOAD DIR!'}")
        print()
        
        if not is_contained:
            all_safe = False
    
    print("=" * 60)
    if all_safe:
        print("✅ All paths are safely contained within upload directory.")
    else:
        print("❌ CRITICAL: Some paths escape the upload directory!")
    
    return all_safe


if __name__ == "__main__":
    test1 = test_path_traversal_attacks()
    test2 = test_path_resolution()
    
    print("\n" + "=" * 60)
    if test1 and test2:
        print("🎉 All security tests passed!")
        exit(0)
    else:
        print("⚠️  Some security tests failed!")
        exit(1)
