from datetime import date
from services.chat_history import _get_supabase
from services.guest_store import guest_store, is_guest_user

DAILY_LIMIT = 30
GUEST_QUESTION_LIMIT = 15

async def check_and_increment_quota(user_id: str) -> bool:
    """Check and increment user's daily quota."""
    if is_guest_user(user_id):
        return guest_store.check_and_increment_quota(user_id, limit=GUEST_QUESTION_LIMIT)
    supabase = await _get_supabase()
    today = date.today().isoformat()
    result = await supabase.table("usage_quota").select("*").eq("user_id", user_id).execute()

    if not result.data:
        await supabase.table("usage_quota").insert({"user_id": user_id, "request_count": 1, "quota_date": today}).execute()
        return True

    row = result.data[0]
    if row["quota_date"] != today:
        await supabase.table("usage_quota").update({"request_count": 1, "quota_date": today}).eq("user_id", user_id).execute()
        return True

    if row["request_count"] >= DAILY_LIMIT:
        return False

    await supabase.table("usage_quota").update({"request_count": row["request_count"] + 1}).eq("user_id", user_id).execute()
    return True