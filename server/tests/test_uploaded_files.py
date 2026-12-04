"""Tests for uploaded files listing and deletion."""
import pytest
from unittest.mock import Mock, patch, AsyncMock
from fastapi import HTTPException

from services.uploaded_files import delete_uploaded_file
from api.uploaded_files import delete_uploaded_file_endpoint


@pytest.mark.asyncio
async def test_delete_uploaded_file_success():
    """Deletes Pinecone vectors and Supabase row for a file owned by user_id."""
    mock_client = Mock()

    # Select chain: table("uploaded_files").select(...).eq("id", ...).eq("user_id", ...).execute()
    select_resp = Mock()
    select_resp.data = [{"id": "file-1", "subject": "Physics", "filename": "notes.pdf"}]
    select_execute = AsyncMock(return_value=select_resp)
    select_eq_user = Mock(execute=select_execute)
    select_eq_id = Mock()
    select_eq_id.eq.return_value = select_eq_user
    select_chain = Mock()
    select_chain.eq.return_value = select_eq_id

    # Delete chain: table("uploaded_files").delete().eq("id", ...).eq("user_id", ...).execute()
    delete_resp = Mock()
    delete_resp.data = [{"id": "file-1"}]
    delete_execute = AsyncMock(return_value=delete_resp)
    delete_eq_user = Mock(execute=delete_execute)
    delete_eq_id = Mock()
    delete_eq_id.eq.return_value = delete_eq_user
    delete_chain = Mock()
    delete_chain.eq.return_value = delete_eq_id

    mock_table = Mock()
    mock_table.select.return_value = select_chain
    mock_table.delete.return_value = delete_chain
    mock_client.table.return_value = mock_table

    mock_index = Mock()
    mock_index.delete = AsyncMock()

    with (
        patch("services.uploaded_files._get_supabase", AsyncMock(return_value=mock_client)),
        patch("services.uploaded_files.get_async_pinecone_index", AsyncMock(return_value=mock_index)),
    ):
        deleted = await delete_uploaded_file("user-1", "file-1")

    assert deleted is True
    mock_index.delete.assert_awaited_once_with(
        filter={"user_id": "user-1", "subject": "Physics", "filename": "notes.pdf"}
    )
    delete_execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_uploaded_file_not_found():
    """Returns False and does not call Pinecone when file is missing or not owned by user."""
    mock_client = Mock()
    select_resp = Mock()
    select_resp.data = []
    select_execute = AsyncMock(return_value=select_resp)
    select_eq_user = Mock(execute=select_execute)
    select_eq_id = Mock()
    select_eq_id.eq.return_value = select_eq_user
    select_chain = Mock()
    select_chain.eq.return_value = select_eq_id

    mock_table = Mock()
    mock_table.select.return_value = select_chain
    mock_client.table.return_value = mock_table

    mock_index = Mock()
    mock_index.delete = AsyncMock()

    with (
        patch("services.uploaded_files._get_supabase", AsyncMock(return_value=mock_client)),
        patch("services.uploaded_files.get_async_pinecone_index", AsyncMock(return_value=mock_index)),
    ):
        deleted = await delete_uploaded_file("user-1", "missing-id")

    assert deleted is False
    mock_index.delete.assert_not_called()
    mock_table.delete.assert_not_called()


@pytest.mark.asyncio
async def test_delete_uploaded_file_endpoint_success():
    """DELETE /uploaded_files/{file_id} returns confirmation message on success."""
    with patch("api.uploaded_files.delete_uploaded_file", AsyncMock(return_value=True)) as mock_del:
        res = await delete_uploaded_file_endpoint("file-1", user_id="user-1")

    mock_del.assert_awaited_once_with("user-1", "file-1")
    assert res == {"message": "File deleted successfully."}


@pytest.mark.asyncio
async def test_delete_uploaded_file_endpoint_404():
    """DELETE /uploaded_files/{file_id} raises 404 when file is not found."""
    with patch("api.uploaded_files.delete_uploaded_file", AsyncMock(return_value=False)):
        with pytest.raises(HTTPException) as exc_info:
            await delete_uploaded_file_endpoint("missing-id", user_id="user-1")

    assert exc_info.value.status_code == 404
