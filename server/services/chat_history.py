try:
    from supabase import acreate_client, AsyncClient
except ImportError:
    try:
        from supabase import create_async_client as acreate_client, AsyncClient
    except ImportError:
        try:
            from supabase._async.client import AsyncClient, create_client as acreate_client
        except ImportError:
            from supabase._async.client import AsyncClient

            async def acreate_client(supabase_url: str, supabase_key: str) -> AsyncClient:
                """Fallback async client factory when acreate_client is not exported."""
                return await AsyncClient.create(supabase_url, supabase_key)
from config.settings import SUPABASE_URL, SUPABASE_SECRET_KEY

_async_supabase: AsyncClient | None = None


async def _get_supabase() -> AsyncClient:
    """Get or create async Supabase client."""
    global _async_supabase
    if _async_supabase is None:
        _async_supabase = await acreate_client(SUPABASE_URL, SUPABASE_SECRET_KEY)
    return _async_supabase


async def create_session(user_id: str, subject: str) -> str:
    """Create a new chat session."""
    supabase = await _get_supabase()
    result = await supabase.table("chat_sessions").insert({
        "user_id": user_id,
        "subject": subject,
    }).execute()
    return result.data[0]["id"]


async def save_message(session_id: str, role: str, content: str):
    """Save a message to chat history."""
    supabase = await _get_supabase()
    await supabase.table("chat_messages").insert({
        "session_id": session_id,
        "role": role,
        "content": content,
    }).execute()


async def get_recent_messages(session_id: str, limit: int = 6) -> list[dict]:
    """Get recent messages from a chat session, oldest first."""
    supabase = await _get_supabase()
    result = await (
        supabase.table("chat_messages")
        .select("role, content")
        .eq("session_id", session_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return list(reversed(result.data))


async def get_full_history(session_id: str, user_id: str) -> list[dict]:
    """Get full chat history for a session, with permission check."""
    supabase = await _get_supabase()
    
    session = await (
        supabase.table("chat_sessions")
        .select("user_id")
        .eq("id", session_id)
        .single()
        .execute()
    )
    
    if session.data["user_id"] != user_id:
        raise PermissionError("Not your session")

    result = await (
        supabase.table("chat_messages")
        .select("role, content, created_at")
        .eq("session_id", session_id)
        .order("created_at")
        .execute()
    )
    return result.data


async def list_user_sessions(user_id: str) -> list[dict]:
    """List all chat sessions for a user."""
    supabase = await _get_supabase()
    result = await (
        supabase.table("chat_sessions")
        .select("id, subject, created_at")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return result.data