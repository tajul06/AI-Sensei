from services.chat_history import _get_supabase
from services.pinecone_client import get_async_pinecone_index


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


async def delete_uploaded_file(user_id: str, file_id: str) -> bool:
    """Delete an uploaded file's Pinecone vectors and Supabase metadata row."""
    supabase = await _get_supabase()
    lookup = await (
        supabase.table("uploaded_files")
        .select("id, subject, filename")
        .eq("id", file_id)
        .eq("user_id", user_id)
        .execute()
    )
    if not lookup.data:
        return False

    record = lookup.data[0]
    index = await get_async_pinecone_index()
    await index.delete(
        filter={
            "user_id": user_id,
            "subject": record["subject"],
            "filename": record["filename"],
        }
    )

    await (
        supabase.table("uploaded_files")
        .delete()
        .eq("id", file_id)
        .eq("user_id", user_id)
        .execute()
    )
    return True
