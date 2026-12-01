from services.chat_history import _get_supabase


async def record_uploaded_file(user_id: str, subject: str, filename: str):
    """Record uploaded file metadata."""
    supabase = await _get_supabase()
    await supabase.table("uploaded_files").insert({
        "user_id": user_id, "subject": subject, "filename": filename
    }).execute()


async def get_uploaded_files(user_id: str, subject: str) -> list[dict]:
    """Get uploaded files for user and subject."""
    supabase = await _get_supabase()
    result = await (
        supabase.table("uploaded_files")
        .select("id, filename, uploaded_at")
        .eq("user_id", user_id)
        .eq("subject", subject)
        .order("uploaded_at", desc=True)
        .execute()
    )
    return result.data