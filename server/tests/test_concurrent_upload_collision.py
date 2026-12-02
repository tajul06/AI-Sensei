"""
Test for filename collision race condition in concurrent uploads.

This test demonstrates the data corruption issue when two users
upload files with identical names simultaneously.
"""

import pytest
import asyncio
from pathlib import Path
from fastapi import UploadFile
from io import BytesIO
from unittest.mock import Mock

from services.pdf_loader import save_uploaded_files_async, UPLOAD_DIR


@pytest.mark.asyncio
async def test_concurrent_same_filename_collision():
    """
    Demonstrates race condition: two users uploading 'report.pdf' simultaneously
    causes the second upload to overwrite the first user's file.
    
    Expected behavior: Both files should be saved with unique paths.
    Actual behavior: Second file overwrites first, causing data corruption.
    """
    # Clean upload directory
    upload_dir = Path(UPLOAD_DIR)
    for f in upload_dir.glob("report.pdf"):
        f.unlink()
    
    # Create two distinct PDF files with same name
    user_a_content = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\nUser A's document content"
    user_b_content = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\nUser B's document content DIFFERENT"
    
    # Simulate two UploadFile objects with same filename
    async def create_upload_file(content: bytes, filename: str) -> UploadFile:
        file_obj = BytesIO(content)
        upload = UploadFile(filename=filename, file=file_obj)
        return upload
    
    file_a = await create_upload_file(user_a_content, "report.pdf")
    file_b = await create_upload_file(user_b_content, "report.pdf")
    
    # Upload both files concurrently (simulates race condition)
    results = await asyncio.gather(
        save_uploaded_files_async([file_a]),
        save_uploaded_files_async([file_b]),
    )
    
    # Extract saved paths
    path_a, filename_a = results[0][0]
    path_b, filename_b = results[1][0]
    
    print(f"User A saved to: {path_a}")
    print(f"User B saved to: {path_b}")
    
    # CRITICAL ASSERTION: Paths should be DIFFERENT
    # Current implementation FAILS this - both paths are identical
    assert path_a != path_b, (
        f"COLLISION DETECTED: Both files saved to same path!\n"
        f"User A: {path_a}\n"
        f"User B: {path_b}\n"
        f"This causes data corruption - User B's file overwrites User A's"
    )
    
    # Verify both files exist
    assert Path(path_a).exists(), f"User A's file missing: {path_a}"
    assert Path(path_b).exists(), f"User B's file missing: {path_b}"
    
    # Verify content integrity
    content_a = Path(path_a).read_bytes()
    content_b = Path(path_b).read_bytes()
    
    assert content_a == user_a_content, "User A's content was corrupted"
    assert content_b == user_b_content, "User B's content was corrupted"
    
    # Cleanup
    Path(path_a).unlink(missing_ok=True)
    Path(path_b).unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_collision_causes_wrong_embeddings():
    """
    Demonstrates how filename collision leads to embeddings pointing to wrong content.
    
    Scenario:
    1. User A uploads "physics.pdf" containing physics content
    2. User B uploads "physics.pdf" containing chemistry content (overlapping)
    3. User A's processing continues but reads User B's file (overwritten)
    4. User A's embeddings now contain chemistry content, not physics
    """
    # This test would require mocking the full pipeline
    # For now, we document the failure mode
    pytest.skip("Requires full pipeline mock - documented for issue tracking")


if __name__ == "__main__":
    # Run test to demonstrate the issue
    asyncio.run(test_concurrent_same_filename_collision())
