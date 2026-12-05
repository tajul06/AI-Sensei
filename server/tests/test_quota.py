"""User quota management tests."""
from datetime import date
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi.testclient import TestClient

from services.quota import DAILY_LIMIT, check_and_increment_quota, get_quota_status


def create_mock_supabase_client():
    """Create a mock Supabase client that returns regular Mock (not awaitable)."""
    mock_client = Mock()
    return mock_client


@pytest.mark.asyncio
async def test_check_quota_under_limit():
    """Test quota check passes when under limit (new user)."""
    with patch("services.quota._get_supabase", new_callable=AsyncMock) as mock_get:
        mock_client = create_mock_supabase_client()
        
        # First call: select() returns empty (new user)
        mock_response_select = Mock()
        mock_response_select.data = []
        
        # Setup method chain: table().select().eq().execute()
        mock_execute_select = AsyncMock(return_value=mock_response_select)
        mock_eq = Mock()
        mock_eq.execute = mock_execute_select
        mock_select = Mock()
        mock_select.eq.return_value = mock_eq
        mock_table_select = Mock()
        mock_table_select.select.return_value = mock_select
        
        # Second call: insert() for new user
        mock_response_insert = Mock()
        mock_response_insert.data = [{"user_id": "user123", "request_count": 1}]
        mock_execute_insert = AsyncMock(return_value=mock_response_insert)
        mock_insert = Mock()
        mock_insert.execute = mock_execute_insert
        mock_table_insert = Mock()
        mock_table_insert.insert.return_value = mock_insert
        
        # Mock table() to return appropriate mock based on call
        def table_side_effect(table_name):
            if table_name == "usage_quota":
                # Return select mock first time, insert mock second time
                if not hasattr(table_side_effect, 'call_count'):
                    table_side_effect.call_count = 0
                table_side_effect.call_count += 1
                if table_side_effect.call_count == 1:
                    return mock_table_select
                else:
                    return mock_table_insert
        
        mock_client.table.side_effect = table_side_effect
        mock_get.return_value = mock_client
        
        result = await check_and_increment_quota("user123")
        
        assert result is True


@pytest.mark.asyncio
async def test_check_quota_over_limit():
    """Test quota check fails when daily limit exceeded."""
    with patch("services.quota._get_supabase", new_callable=AsyncMock) as mock_get:
        mock_client = create_mock_supabase_client()
        
        # Mock today's date to match quota_date in response
        from datetime import date
        today = date.today().isoformat()
        
        # Mock response showing user at daily limit (30) with today's date
        mock_response = Mock()
        mock_response.data = [{"user_id": "user123", "request_count": 30, "quota_date": today}]
        
        # Setup method chain: table().select().eq().execute()
        mock_execute = AsyncMock(return_value=mock_response)
        mock_eq = Mock()
        mock_eq.execute = mock_execute
        mock_select = Mock()
        mock_select.eq.return_value = mock_eq
        mock_table = Mock()
        mock_table.select.return_value = mock_select
        mock_client.table.return_value = mock_table
        
        # _get_supabase() is async function, so mock should return client when awaited
        mock_get.return_value = mock_client
        
        result = await check_and_increment_quota("user123")
        
        assert result is False


@pytest.mark.asyncio
async def test_quota_increment_recorded():
    """Test quota increment is recorded for existing user."""
    with patch("services.quota._get_supabase", new_callable=AsyncMock) as mock_get:
        mock_client = create_mock_supabase_client()
        
        # Mock response showing existing user with count < limit
        mock_response_select = Mock()
        mock_response_select.data = [{"user_id": "user123", "request_count": 5, "quota_date": "2026-12-01"}]
        
        # Setup select chain
        mock_execute_select = AsyncMock(return_value=mock_response_select)
        mock_eq_select = Mock()
        mock_eq_select.execute = mock_execute_select
        mock_select = Mock()
        mock_select.eq.return_value = mock_eq_select
        mock_table_select = Mock()
        mock_table_select.select.return_value = mock_select
        
        # Setup update chain: table().update().eq().execute()
        mock_response_update = Mock()
        mock_response_update.data = [{"user_id": "user123", "request_count": 6}]
        mock_execute_update = AsyncMock(return_value=mock_response_update)
        mock_eq_update = Mock()
        mock_eq_update.execute = mock_execute_update
        mock_update = Mock()
        mock_update.eq.return_value = mock_eq_update
        mock_table_update = Mock()
        mock_table_update.update.return_value = mock_update
        
        # Mock table() to alternate between select and update
        def table_side_effect(table_name):
            if not hasattr(table_side_effect, 'call_count'):
                table_side_effect.call_count = 0
            table_side_effect.call_count += 1
            if table_side_effect.call_count == 1:
                return mock_table_select
            else:
                return mock_table_update
        
        mock_client.table.side_effect = table_side_effect
        mock_get.return_value = mock_client
        
        result = await check_and_increment_quota("user123")
        
        assert result is True
        # Verify update was called (second table() call)
        assert mock_client.table.call_count == 2


@pytest.mark.asyncio
async def test_get_quota_status_returns_used_and_limit_without_incrementing():
    """get_quota_status returns today's request_count and DAILY_LIMIT without updating."""
    with patch("services.quota._get_supabase", new_callable=AsyncMock) as mock_get:
        mock_client = create_mock_supabase_client()
        today = date.today().isoformat()

        mock_response = Mock()
        mock_response.data = [{"user_id": "u1", "request_count": 7, "quota_date": today}]

        mock_execute = AsyncMock(return_value=mock_response)
        mock_eq = Mock()
        mock_eq.execute = mock_execute
        mock_select = Mock()
        mock_select.eq.return_value = mock_eq
        mock_table = Mock()
        mock_table.select.return_value = mock_select
        mock_client.table.return_value = mock_table
        mock_get.return_value = mock_client

        status = await get_quota_status("u1")

        assert status == {"used": 7, "limit": DAILY_LIMIT, "is_guest": False}
        mock_table.update.assert_not_called()
        mock_table.insert.assert_not_called()


@pytest.mark.asyncio
async def test_get_quota_status_resets_stale_date():
    """get_quota_status returns used=0 when quota_date is not today."""
    with patch("services.quota._get_supabase", new_callable=AsyncMock) as mock_get:
        mock_client = create_mock_supabase_client()

        mock_response = Mock()
        mock_response.data = [{"user_id": "u1", "request_count": 12, "quota_date": "2000-01-01"}]

        mock_execute = AsyncMock(return_value=mock_response)
        mock_eq = Mock()
        mock_eq.execute = mock_execute
        mock_select = Mock()
        mock_select.eq.return_value = mock_eq
        mock_table = Mock()
        mock_table.select.return_value = mock_select
        mock_client.table.return_value = mock_table
        mock_get.return_value = mock_client

        status = await get_quota_status("u1")

        assert status == {"used": 0, "limit": DAILY_LIMIT, "is_guest": False}
        mock_table.update.assert_not_called()
        mock_table.insert.assert_not_called()


@pytest.mark.asyncio
async def test_get_quota_status_new_user_returns_zero():
    """get_quota_status returns used=0 without inserting when user has no quota row."""
    with patch("services.quota._get_supabase", new_callable=AsyncMock) as mock_get:
        mock_client = create_mock_supabase_client()

        mock_response = Mock()
        mock_response.data = []

        mock_execute = AsyncMock(return_value=mock_response)
        mock_eq = Mock()
        mock_eq.execute = mock_execute
        mock_select = Mock()
        mock_select.eq.return_value = mock_eq
        mock_table = Mock()
        mock_table.select.return_value = mock_select
        mock_client.table.return_value = mock_table
        mock_get.return_value = mock_client

        status = await get_quota_status("u_new")

        assert status == {"used": 0, "limit": DAILY_LIMIT, "is_guest": False}
        mock_table.insert.assert_not_called()
        mock_table.update.assert_not_called()


def test_get_quota_endpoint_returns_status():
    """GET /quota/ returns quota status JSON for the authenticated user."""
    from main import app
    from services.auth import get_current_user

    app.dependency_overrides[get_current_user] = lambda: "u1"
    try:
        with patch(
            "api.user_qs.get_quota_status",
            new=AsyncMock(return_value={"used": 7, "limit": DAILY_LIMIT, "is_guest": False}),
        ) as mock_status:
            client = TestClient(app)
            response = client.get("/quota/")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"used": 7, "limit": DAILY_LIMIT, "is_guest": False}
    mock_status.assert_awaited_once_with("u1")
