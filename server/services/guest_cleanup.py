"""24-hour TTL cleanup for ephemeral guest Pinecone namespaces and in-memory state."""

import asyncio
import time

from config.demo_samples import DEMO_NAMESPACE
from config.models import EMBEDDING_DIMENSION
from logger import logger
from services.guest_store import guest_store
from services.pinecone_client import get_async_pinecone_index


def _extract_namespaces(stats) -> dict:
    """Return the namespaces mapping from a Pinecone describe_index_stats response."""
    if isinstance(stats, dict):
        return stats.get("namespaces") or {}
    return getattr(stats, "namespaces", None) or {}


def _extract_matches(query_result) -> list:
    """Return the matches list from a Pinecone query response."""
    if isinstance(query_result, dict):
        return query_result.get("matches") or []
    return getattr(query_result, "matches", None) or []


def _is_namespace_expired(matches: list, now: float, ttl_seconds: int) -> bool:
    """Return True if a guest namespace has no vectors or its uploaded_at timestamp expired."""
    if not matches:
        return True
    first = matches[0]
    metadata = (first.get("metadata") if isinstance(first, dict) else getattr(first, "metadata", None)) or {}
    uploaded_at = metadata.get("uploaded_at")
    if uploaded_at is None:
        return True
    try:
        return (now - float(uploaded_at)) >= ttl_seconds
    except (TypeError, ValueError):
        return True


async def cleanup_expired_guest_namespaces(ttl_seconds: int = 86400) -> list[str]:
    """Purge expired in-memory guest state and delete expired guest_* Pinecone namespaces."""
    guest_store.purge_expired()

    index = await get_async_pinecone_index()
    stats = await index.describe_index_stats()
    namespaces = _extract_namespaces(stats)

    now = time.time()
    probe_vector = [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1)
    removed: list[str] = []

    for ns in namespaces:
        if not ns or ns == DEMO_NAMESPACE or not ns.startswith("guest_"):
            continue

        try:
            result = await index.query(
                vector=probe_vector,
                top_k=1,
                include_metadata=True,
                namespace=ns,
            )
            matches = _extract_matches(result)
            if _is_namespace_expired(matches, now, ttl_seconds):
                await index.delete(delete_all=True, namespace=ns)
                removed.append(ns)
        except Exception as e:
            logger.exception(f"[GUEST_CLEANUP] Failed to clean namespace {ns}: {e}")

    return removed


async def run_periodic_cleanup(interval_seconds: int = 86400) -> None:
    """Run guest namespace cleanup at startup and periodically every interval_seconds."""
    while True:
        try:
            removed = await cleanup_expired_guest_namespaces()
            if removed:
                logger.info(
                    f"[GUEST_CLEANUP] Deleted {len(removed)} expired guest namespace(s): {removed}"
                )
        except Exception as exc:
            logger.exception(f"[GUEST_CLEANUP] Periodic cleanup failed: {exc}")
        await asyncio.sleep(interval_seconds)
