"""Chat session management tests."""
import pytest
from unittest.mock import Mock, patch, AsyncMock
from services.chat_history import (
    create_session,
    list_user_sessions,
    get_recent_messages,
    get_full_history,
    verify_session_access,
)


def create_mock_supabase_client():
    """Create a mock Supabase client that returns regular Mock (not awaitable)."""
    mock_client = Mock()
    return mock_client


@pytest.mark.asyncio
async def test_create_session_success():
    """Test session creation succeeds."""
    with patch("services.chat_history._get_supabase") as mock_get:
        # Create mock client (NOT AsyncMock - _get_supabase returns the client, not a coroutine)
        mock_client = create_mock_supabase_client()
        
        # Setup response
        mock_response = Mock()
        mock_response.data = [{"id": "session123", "subject": "Physics"}]
        
        # Setup method chain: table().insert().execute()
        mock_execute = AsyncMock(return_value=mock_response)
        mock_insert = Mock()
        mock_insert.execute = mock_execute
        mock_table = Mock()
        mock_table.insert.return_value = mock_insert
        mock_client.table.return_value = mock_table
        
        # _get_supabase is async, so return awaitable
        mock_get.return_value = mock_client
        
        result = await create_session("user123", "Physics")
        
        assert result == "session123"
        mock_client.table.assert_called_once_with("chat_sessions")


@pytest.mark.asyncio
async def test_create_session_valid_subject():
    """Test session creation with valid subject."""
    with patch("services.chat_history._get_supabase") as mock_get:
        mock_client = create_mock_supabase_client()
        
        mock_response = Mock()
        mock_response.data = [{"id": "session456", "subject": "Math"}]
        
        mock_execute = AsyncMock(return_value=mock_response)
        mock_insert = Mock()
        mock_insert.execute = mock_execute
        mock_table = Mock()
        mock_table.insert.return_value = mock_insert
        mock_client.table.return_value = mock_table
        
        mock_get.return_value = mock_client
        
        result = await create_session("user123", "Math")
        
        assert result == "session456"


@pytest.mark.asyncio
async def test_list_user_sessions_empty():
    """Test listing sessions for user with no sessions."""
    with patch("services.chat_history._get_supabase") as mock_get:
        mock_client = create_mock_supabase_client()
        
        mock_response = Mock()
        mock_response.data = []
        
        # Setup method chain: table().select().eq().order().execute()
        mock_execute = AsyncMock(return_value=mock_response)
        mock_order = Mock()
        mock_order.execute = mock_execute
        mock_eq = Mock()
        mock_eq.order.return_value = mock_order
        mock_select = Mock()
        mock_select.eq.return_value = mock_eq
        mock_table = Mock()
        mock_table.select.return_value = mock_select
        mock_client.table.return_value = mock_table
        
        mock_get.return_value = mock_client
        
        result = await list_user_sessions("user123")
        
        assert result == []


@pytest.mark.asyncio
async def test_list_user_sessions_with_data():
    """Test listing sessions returns correct data."""
    with patch("services.chat_history._get_supabase") as mock_get:
        mock_client = create_mock_supabase_client()
        
        mock_response = Mock()
        mock_response.data = [
            {"id": "s1", "subject": "Physics", "created_at": "2026-01-01"},
            {"id": "s2", "subject": "Math", "created_at": "2026-01-02"}
        ]
        
        mock_execute = AsyncMock(return_value=mock_response)
        mock_order = Mock()
        mock_order.execute = mock_execute
        
        mock_eq = Mock()
        mock_eq.order.return_value = mock_order
        mock_select = Mock()
        mock_select.eq.return_value = mock_eq
        mock_table = Mock()
        mock_table.select.return_value = mock_select
        mock_client.table.return_value = mock_table
        
        mock_get.return_value = mock_client
        
        result = await list_user_sessions("user123")
        
        assert len(result) == 2
        assert result[0]["id"] == "s1"
        assert result[0]["subject"] == "Physics"


@pytest.mark.asyncio
async def test_get_recent_messages_limit():
    """Test recent messages respects limit parameter."""
    with patch("services.chat_history._get_supabase") as mock_get:
        mock_client = create_mock_supabase_client()
        
        mock_response = Mock()
        mock_response.data = [
            {"role": "user", "content": "msg5"},
            {"role": "assistant", "content": "msg4"},
            {"role": "user", "content": "msg3"},
            {"role": "assistant", "content": "msg2"},
            {"role": "user", "content": "msg1"},
        ]
        
        # Setup method chain: table().select().eq().order().limit().execute()
        mock_execute = AsyncMock(return_value=mock_response)
        mock_limit = Mock()
        mock_limit.execute = mock_execute
        mock_order = Mock()
        mock_order.limit.return_value = mock_limit
        mock_eq = Mock()
        mock_eq.order.return_value = mock_order
        mock_select = Mock()
        mock_select.eq.return_value = mock_eq
        mock_table = Mock()
        mock_table.select.return_value = mock_select
        mock_client.table.return_value = mock_table
        
        mock_get.return_value = mock_client
        
        result = await get_recent_messages("session123", limit=5)
        
        assert len(result) == 5
        # Messages should be reversed (oldest first)
        assert result[0]["content"] == "msg1"
        assert result[-1]["content"] == "msg5"


@pytest.mark.asyncio
async def test_chat_history_imports_with_async_client_create_fallback(monkeypatch):
    """Ensure chat_history imports and initializes when acreate_client is absent (e.g. supabase 2.34.1)."""
    import importlib
    import sys
    import types
    import services.chat_history as chat_history

    fake_client = Mock()

    class FakeAsyncClient:
        create = AsyncMock(return_value=fake_client)

    fake_supabase = types.ModuleType("supabase")
    fake_supabase.AsyncClient = FakeAsyncClient

    fake_async_pkg = types.ModuleType("supabase._async")
    fake_async_client_mod = types.ModuleType("supabase._async.client")
    fake_async_client_mod.AsyncClient = FakeAsyncClient

    monkeypatch.setitem(sys.modules, "supabase", fake_supabase)
    monkeypatch.setitem(sys.modules, "supabase._async", fake_async_pkg)
    monkeypatch.setitem(sys.modules, "supabase._async.client", fake_async_client_mod)

    try:
        reloaded = importlib.reload(chat_history)
        reloaded._async_supabase = None
        client = await reloaded._get_supabase()
        assert client is fake_client
        FakeAsyncClient.create.assert_awaited_once()
    finally:
        monkeypatch.undo()
        importlib.reload(chat_history)


def test_chat_sessions_routes_await_async_handlers(monkeypatch):
    """Route handlers must await async chat_history functions instead of returning coroutines."""
    from fastapi.testclient import TestClient
    import api.chat_sessions as chat_sessions_api
    from main import app
    from services.auth import get_current_user

    monkeypatch.setattr(chat_sessions_api, "create_session", AsyncMock(return_value="sess-42"))
    monkeypatch.setattr(
        chat_sessions_api,
        "list_user_sessions",
        AsyncMock(return_value=[{"id": "sess-42", "subject": "Physics"}]),
    )
    monkeypatch.setattr(
        chat_sessions_api,
        "get_full_history",
        AsyncMock(return_value=[{"role": "user", "content": "hi"}]),
    )

    app.dependency_overrides[get_current_user] = lambda: "user-123"
    try:
        client = TestClient(app)

        post_resp = client.post("/chat_sessions/", data={"subject": "Physics"})
        assert post_resp.status_code == 200
        assert post_resp.json() == {"session_id": "sess-42"}

        list_resp = client.get("/chat_sessions/")
        assert list_resp.status_code == 200
        assert list_resp.json() == {"sessions": [{"id": "sess-42", "subject": "Physics"}]}

        hist_resp = client.get("/chat_sessions/sess-42/history")
        assert hist_resp.status_code == 200
        assert hist_resp.json() == {"messages": [{"role": "user", "content": "hi"}]}
    finally:
        app.dependency_overrides.pop(get_current_user, None)


@pytest.mark.asyncio
async def test_verify_session_access_authenticated_owner_and_non_owner():
    """verify_session_access allows matching owner row and raises PermissionError otherwise."""
    with patch("services.chat_history._get_supabase") as mock_get:
        mock_client = create_mock_supabase_client()

        owner_resp = Mock(data=[{"id": "sess-1"}])
        non_owner_resp = Mock(data=[])
        mock_execute = AsyncMock(side_effect=[owner_resp, non_owner_resp])
        mock_eq_user = Mock(execute=mock_execute)
        mock_eq_id = Mock()
        mock_eq_id.eq.return_value = mock_eq_user
        mock_select = Mock()
        mock_select.eq.return_value = mock_eq_id
        mock_table = Mock()
        mock_table.select.return_value = mock_select
        mock_client.table.return_value = mock_table
        mock_get.return_value = mock_client

        await verify_session_access("sess-1", "user-1")
        with pytest.raises(PermissionError):
            await verify_session_access("sess-1", "user-2")
