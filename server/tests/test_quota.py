"""User quota management tests."""
import pytest
from unittest.mock import Mock, patch, AsyncMock
from services.quota import check_and_increment_quota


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
