from config.demo_samples import DEMO_SAMPLE_FILES
from services.chat_history import _get_supabase
from services.guest_store import guest_store, is_guest_user
from services.pinecone_client import get_async_pinecone_index


async def record_uploaded_file(user_id: str, subject: str, filename: str):
    """Record uploaded file metadata."""
    if is_guest_user(user_id):
        return guest_store.record_uploaded_file(user_id, subject, filename)
    supabase = await _get_supabase()
    await supabase.table("uploaded_files").insert({
        "user_id": user_id, "subject": subject, "filename": filename
    }).execute()


async def get_uploaded_files(user_id: str, subject: str) -> list[dict]:
    """Get uploaded files for user and subject."""
    if is_guest_user(user_id):
        samples = [dict(sample) for sample in DEMO_SAMPLE_FILES.get(subject, [])]
        return samples + guest_store.get_uploaded_files(user_id, subject)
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
    """Delete an uploaded file's Pinecone vectors and metadata row."""
    if file_id.startswith("demo_"):
        raise PermissionError("Demo sample files cannot be deleted")

    if is_guest_user(user_id):
        record = guest_store.get_uploaded_file(user_id, file_id)
        if record is None:
            return False
        index = await get_async_pinecone_index()
        await index.delete(
            filter={
                "user_id": user_id,
                "subject": record["subject"],
                "filename": record["filename"],
            },
            namespace=user_id,
        )
        guest_store.delete_uploaded_file(user_id, file_id)
        return True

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
