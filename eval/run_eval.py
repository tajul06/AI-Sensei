"""Run Baseline vs. Reranked RAG evaluation against RagPipelineService."""

import argparse
import asyncio
import csv
import json
import random
import re
import sys
import time
from pathlib import Path
from typing import Any

SERVER_DIR = Path(__file__).resolve().parent.parent / "server"
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from services.rag_pipeline import RagPipelineService  # noqa: E402

CSV_FIELDNAMES = [
    "id",
    "subject",
    "mode",
    "is_answerable",
    "question",
    "expected_pages",
    "retrieved_pages",
    "latency_s",
    "hit_at_5",
    "mrr",
    "citation_page_match",
    "answer",
    "ground_truth_answer",
    "faithfulness_score",
    "refusal_accuracy_score",
    "judge_notes",
]


def _percentile(values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile for a non-empty list of floats."""
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return ordered[f]
    return ordered[f] + (ordered[c] - ordered[f]) * (k - f)


def _extract_expected_pages(item: dict[str, Any]) -> list[int]:
    """Return expected_pdf_pages if non-empty, else fall back to [book_page]."""
    raw = item.get("expected_pdf_pages") or []
    pages = [int(p) for p in raw if p is not None]
    if not pages and item.get("book_page") is not None:
        pages = [int(item["book_page"])]
    return pages


def _compute_deterministic_metrics(
    retrieved_pages: list[Any],
    expected_pages: list[int],
    answer: str,
    is_answerable: bool,
) -> dict[str, Any]:
    """Compute Hit Rate@5, MRR, and citation page match with zero LLM calls."""
    if not is_answerable or not expected_pages:
        return {"hit_at_5": "", "mrr": "", "citation_page_match": ""}

    expected_set = set(expected_pages)
    norm_retrieved = [int(p) for p in retrieved_pages if p is not None]

    hit_at_5 = 1 if any(p in expected_set for p in norm_retrieved[:5]) else 0

    mrr = 0.0
    for rank, p in enumerate(norm_retrieved, start=1):
        if p in expected_set:
            mrr = round(1.0 / rank, 4)
            break

    citation_match = (
        1
        if any(re.search(rf"\b{p}\b", answer) for p in expected_set)
        else 0
    )
    return {
        "hit_at_5": hit_at_5,
        "mrr": mrr,
        "citation_page_match": citation_match,
    }


def _load_items(args: argparse.Namespace) -> list[dict[str, Any]]:
    """Load evaluation items from --query or --dataset."""
    if args.query:
        return [
            {
                "id": "cli_01",
                "subject": args.subject,
                "is_answerable": True,
                "question": args.query,
                "ground_truth_answer": "",
                "expected_pdf_pages": [],
                "book_page": None,
            }
        ]

    data = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    raw_items = data if isinstance(data, list) else data.get("questions", [])
    items = [
        item
        for item in raw_items
        if isinstance(item, dict) and (item.get("query") or item.get("question"))
    ]
    if args.limit > 0:
        items = items[: args.limit]
    return items


async def run_eval(args: argparse.Namespace) -> None:
    pipeline = RagPipelineService()
    items = _load_items(args)
    rows: list[dict[str, Any]] = []
    latencies: dict[str, list[float]] = {"baseline": [], "reranked": []}

    total_calls = len(items) * 2
    call_idx = 0

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    csv_file = out_path.open("w", encoding="utf-8", newline="")
    writer = csv.DictWriter(csv_file, fieldnames=CSV_FIELDNAMES)
    writer.writeheader()
    csv_file.flush()

    try:
        for idx, item in enumerate(items, 1):
            query = item.get("query") or item.get("question")
            item_id = item.get("id", f"q_{idx:02d}")
            subject = (item.get("subject") or args.subject).strip().title()
            is_answerable = bool(item.get("is_answerable", True))
            expected_pages = _extract_expected_pages(item)
            ground_truth = item.get("ground_truth_answer", "")

            print(f"\n=== [{idx}/{len(items)}] ({item_id}) {query} ===")

            for mode, rerank in [("baseline", False), ("reranked", True)]:
                call_idx += 1
                res = None
                elapsed = 0.0
                for attempt in range(2):
                    t0 = time.perf_counter()
                    try:
                        res = await pipeline.evaluate(
                            user_query=query,
                            subject=subject,
                            user_id=args.user_id,
                            rerank_enabled=rerank,
                        )
                        elapsed = round(time.perf_counter() - t0, 3)
                        break
                    except Exception as exc:
                        elapsed = round(time.perf_counter() - t0, 3)
                        if attempt == 0 and any(
                            k in str(exc).lower() for k in ("429", "rate", "quota", "resourceexhausted")
                        ):
                            print(f"[{mode.upper()}] Rate limit hit, backing off 20s...")
                            time.sleep(20.0)
                            continue
                        print(f"[{mode.upper()}] ERROR: {exc}")
                        res = {"contexts": [], "answer": f"ERROR: {exc}"}
                        break

                latencies[mode].append(elapsed)

                retrieved_pages = [
                    c.get("metadata", {}).get("page") for c in res.get("contexts", [])
                ]
                answer = res.get("answer", "")
                metrics = _compute_deterministic_metrics(
                    retrieved_pages=retrieved_pages,
                    expected_pages=expected_pages,
                    answer=answer,
                    is_answerable=is_answerable,
                )

                print(
                    f"[{mode.upper()}] {elapsed}s | hit@5={metrics['hit_at_5']} | "
                    f"mrr={metrics['mrr']} | cite={metrics['citation_page_match']} | "
                    f"pages={retrieved_pages}"
                )

                row = {
                    "id": item_id,
                    "subject": subject,
                    "mode": mode,
                    "is_answerable": is_answerable,
                    "question": query,
                    "expected_pages": json.dumps(expected_pages),
                    "retrieved_pages": json.dumps(retrieved_pages),
                    "latency_s": elapsed,
                    "hit_at_5": metrics["hit_at_5"],
                    "mrr": metrics["mrr"],
                    "citation_page_match": metrics["citation_page_match"],
                    "answer": answer,
                    "ground_truth_answer": ground_truth,
                    "faithfulness_score": "",
                    "refusal_accuracy_score": "",
                    "judge_notes": "",
                }
                rows.append(row)
                writer.writerow(row)
                csv_file.flush()

                if call_idx < total_calls and args.max_delay > 0:
                    delay = random.uniform(args.min_delay, args.max_delay)
                    time.sleep(delay)
    finally:
        csv_file.close()

    print(f"\nSaved {len(rows)} rows to {out_path}")
    print("\n=== SUMMARY ===")
    for mode in ("baseline", "reranked"):
        mode_rows = [r for r in rows if r["mode"] == mode]
        ans_rows = [r for r in mode_rows if r["hit_at_5"] != ""]
        hit_avg = (
            round(sum(r["hit_at_5"] for r in ans_rows) / len(ans_rows), 3)
            if ans_rows
            else "N/A"
        )
        mrr_avg = (
            round(sum(r["mrr"] for r in ans_rows) / len(ans_rows), 3)
            if ans_rows
            else "N/A"
        )
        cite_avg = (
            round(sum(r["citation_page_match"] for r in ans_rows) / len(ans_rows), 3)
            if ans_rows
            else "N/A"
        )
        p50 = round(_percentile(latencies[mode], 50), 3)
        p95 = round(_percentile(latencies[mode], 95), 3)
        print(
            f"{mode.upper():8s} | Hit@5={hit_avg} | MRR={mrr_avg} | "
            f"CiteMatch={cite_avg} | P50={p50}s | P95={p95}s"
        )


def main() -> None:
    default_dataset = str(Path(__file__).resolve().parent / "eval_dataset.json")
    parser = argparse.ArgumentParser(description="Baseline vs. Reranked RAG eval")
    parser.add_argument("--subject", default="chemistry", help="Fallback subject name")
    parser.add_argument(
        "--user-id",
        default="2df0f5c6-2a7a-453b-b708-4e7bc0a5a94a",
        help="User ID whose indexed PDFs to query",
    )
    parser.add_argument("--query", help="Single query string")
    parser.add_argument("--dataset", default=default_dataset, help="Path to JSON dataset")
    parser.add_argument("--limit", type=int, default=0, help="Max questions from dataset (0 for all)")
    parser.add_argument(
        "--output",
        default=str(Path(__file__).resolve().parent / "eval_results.csv"),
        help="Output CSV path",
    )
    parser.add_argument("--min-delay", type=float, default=2.0, help="Min sleep seconds between calls")
    parser.add_argument("--max-delay", type=float, default=4.0, help="Max sleep seconds between calls")
    args = parser.parse_args()

    asyncio.run(run_eval(args))


if __name__ == "__main__":
    main()
