import argparse
import asyncio
import csv
import json
import math
import os
import statistics
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache" / "matplotlib"))
os.environ.setdefault("MPLBACKEND", "Agg")

from dotenv import dotenv_values
from topk_sdk import AsyncClient, BackoffConfig, RetryConfig
from topk_sdk.query import field, fn, match, select

TEXT_COLLECTION = "agent_papers_v1"
IMAGE_COLLECTION = "agent_page_images_v1"
RRF_OFFSET = 60
MODES = ("text", "visual", "combined")
CASES = (
    {
        "id": "charger-requirements",
        "query": "What hardware do I need and how do I connect it to power the USB-uLiPo board?",
        "relevant_pages": [("usb-ulipo-users-manual", 6), ("usb-ulipo-users-manual", 7)],
    },
    {
        "id": "charger-status",
        "query": "How can I tell when the battery has finished charging?",
        "relevant_pages": [("usb-ulipo-users-manual", 7)],
    },
    {
        "id": "battery-polarity",
        "query": "How should I connect the positive and negative battery leads to the charger?",
        "relevant_pages": [("usb-ulipo-users-manual", 8)],
    },
    {
        "id": "charger-lower-current-mode",
        "query": "When should I switch the charger to its lower current setting?",
        "relevant_pages": [("usb-ulipo-users-manual", 7)],
    },
    {
        "id": "charger-schematic",
        "query": "Find the page that shows the battery charger circuit schematic.",
        "relevant_pages": [("usb-ulipo-users-manual", 10)],
    },
    {
        "id": "board-layout",
        "query": "Find the top-view board diagram that labels the USB, battery, LEDs, and UEXT connector.",
        "relevant_pages": [("olimexino-32u4-users-manual", 11)],
    },
    {
        "id": "board-voltage-jumper",
        "query": "What does the 3.3V/5V jumper select on the development board?",
        "relevant_pages": [("olimexino-32u4-users-manual", 18)],
    },
    {
        "id": "board-led-jumper",
        "query": "Which LED does the LED1_E jumper enable?",
        "relevant_pages": [("olimexino-32u4-users-manual", 19)],
    },
    {
        "id": "uext-sda-pin",
        "query": "Which UEXT pin carries the SDA signal?",
        "relevant_pages": [("olimexino-32u4-users-manual", 16)],
    },
    {
        "id": "usb-connector-mode",
        "query": "Does the development board's USB port act as a host or a device?",
        "relevant_pages": [("olimexino-32u4-users-manual", 18)],
    },
    {
        "id": "ace-context-collapse",
        "query": "What failure does Figure 2 in the ACE paper show in the context-collapse example?",
        "relevant_pages": [("ace-2510.04618", 3)],
    },
    {
        "id": "ace-appworld-table",
        "query": "In the ACE AppWorld results table, what average score does offline ReAct plus ACE get with ground-truth labels?",
        "relevant_pages": [("ace-2510.04618", 7)],
    },
    {
        "id": "alphaevolve-overview",
        "query": "Find the overview diagram showing AlphaEvolve's language model, evaluator, and evolutionary loop.",
        "relevant_pages": [("alphaevolve-2506.13131", 3)],
    },
    {
        "id": "alphaevolve-matrix-table",
        "query": "In AlphaEvolve's matrix-multiplication table, what multiplication count is listed for the 2 by 4 by 5 case?",
        "relevant_pages": [("alphaevolve-2506.13131", 9)],
    },
    {
        "id": "dgm-process-diagram",
        "query": "What stages does Figure 1 show in the Darwin Godel Machine loop?",
        "relevant_pages": [("dgm-2505.22954", 2)],
    },
    {
        "id": "dgm-benchmark-plot",
        "query": "Which coding-agent benchmarks appear in the Darwin Godel Machine's improvement plots?",
        "relevant_pages": [("dgm-2505.22954", 7)],
    },
    {
        "id": "gepa-core-algorithm",
        "query": "How does GEPA use task feedback to select and revise prompts in its core algorithm?",
        "relevant_pages": [("gepa-2507.19457", 6)],
    },
    {
        "id": "gepa-ifbench-table",
        "query": "In the GEPA results table for Qwen3 8B, what IFBench score does GEPA report?",
        "relevant_pages": [("gepa-2507.19457", 8)],
    },
    {
        "id": "sica-meta-agent-loop",
        "query": "What stages connect code changes and benchmark results in SICA's Meta Agent Loop?",
        "relevant_pages": [("sica-2504.15228", 2)],
    },
    {
        "id": "sica-iteration-table",
        "query": "What benchmark and cost metrics does SICA Table 1 report for each agent iteration?",
        "relevant_pages": [("sica-2504.15228", 6)],
    },
)


def load_credentials() -> None:
    for env_file in (ROOT / ".env", ROOT / "web" / ".env.local"):
        for name, value in dotenv_values(env_file).items():
            if name in {"TOPK_API_KEY", "TOPK_REGION"} and value and not os.environ.get(name):
                os.environ[name] = value
    missing = [name for name in ("TOPK_API_KEY", "TOPK_REGION") if not os.environ.get(name)]
    if missing:
        raise SystemExit(f"Set {', '.join(missing)} in .env or web/.env.local")


def page_key(row: dict) -> str:
    return f"{row['doc_id']}:{int(row['page_number'])}"


async def text_semantic(client: AsyncClient, query: str, limit: int) -> list[dict]:
    rows = await client.collection(TEXT_COLLECTION).query(
        select(
            "_id",
            "doc_id",
            "page_number",
            "title",
            "section",
            "content_type",
            "text",
            "coordinates",
            "has_table",
            "has_figure",
            "has_specs",
            semantic=fn.semantic_similarity("text", query),
        )
        .filter(field("content_type").ne("toc"))
        .sort(field("semantic"), asc=False)
        .limit(limit)
    )
    return rows


async def text_keyword(client: AsyncClient, query: str, limit: int) -> list[dict]:
    rows = await client.collection(TEXT_COLLECTION).query(
        select(
            "_id",
            "doc_id",
            "page_number",
            "title",
            "section",
            "content_type",
            "text",
            "coordinates",
            "has_table",
            "has_figure",
            "has_specs",
            keyword=fn.bm25_score(),
        )
        .filter(field("content_type").ne("toc"))
        .filter(match(query, field="text"))
        .sort(field("keyword"), asc=False)
        .limit(limit)
    )
    return rows


async def image_semantic(client: AsyncClient, query: str, limit: int) -> list[dict]:
    rows = await client.collection(IMAGE_COLLECTION).query(
        select(
            "doc_id",
            "page_number",
            "title",
            similarity=fn.semantic_similarity("page_image", query),
        )
        .sort(field("similarity"), asc=False)
        .limit(limit)
    )
    return rows


async def fetch_signals(client: AsyncClient, query: str, mode: str, limit: int) -> tuple[dict[str, list[dict]], float]:
    functions = {}
    if mode in {"text", "combined"}:
        functions["semantic"] = lambda: text_semantic(client, query, limit)
        functions["keyword"] = lambda: text_keyword(client, query, limit)
    if mode in {"visual", "combined"}:
        functions["visual"] = lambda: image_semantic(client, query, limit)

    names = list(functions)
    started = time.perf_counter()
    results = await asyncio.gather(*(functions[name]() for name in names))
    return dict(zip(names, results, strict=True)), (time.perf_counter() - started) * 1000


def fuse(signals: dict[str, list[dict]], top_k: int) -> list[dict]:
    ranked: dict[str, dict] = {}
    for signal, rows in signals.items():
        seen: set[str] = set()
        for row in rows:
            key = page_key(row)
            if key in seen:
                continue
            seen.add(key)
            hit = ranked.setdefault(
                key,
                {
                    "key": key,
                    "doc_id": row["doc_id"],
                    "page_number": int(row["page_number"]),
                    "title": row.get("title", ""),
                    "score": 0.0,
                    "matched": [],
                },
            )
            hit["score"] += 1 / (RRF_OFFSET + len(seen))
            hit["matched"].append(signal)
    return sorted(ranked.values(), key=lambda hit: hit["score"], reverse=True)[:top_k]


async def collection_inventory(client: AsyncClient, name: str) -> dict:
    collection = client.collection(name)
    records = await collection.count()
    rows = await collection.query(select("doc_id").limit(min(records, 10_000))) if records else []
    document_ids = sorted({row["doc_id"] for row in rows})
    return {"records": records, "documents": document_ids}


async def ranked_pages(client: AsyncClient, query: str, mode: str, top_k: int) -> tuple[list[dict], dict[str, float]]:
    started = time.perf_counter()
    signals, fanout_wall_ms = await fetch_signals(client, query, mode, top_k * 6)
    fusion_started = time.perf_counter()
    hits = fuse(signals, top_k)
    fusion_ms = (time.perf_counter() - fusion_started) * 1000
    return hits, {
        "fanout_wall_ms": fanout_wall_ms,
        "fusion_ms": fusion_ms,
        "retrieval_step_wall_ms": (time.perf_counter() - started) * 1000,
    }


def score_case(case: dict, hits: list[dict], top_k: int) -> dict:
    relevant = {f"{doc_id}:{page}" for doc_id, page in case["relevant_pages"]}
    keys = [hit["key"] for hit in hits[:top_k]]
    relevant_ranks = [rank for rank, key in enumerate(keys, 1) if key in relevant]
    reciprocal_rank = 1 / relevant_ranks[0] if relevant_ranks else 0.0
    dcg = sum(1 / math.log2(rank + 2) for rank, key in enumerate(keys) if key in relevant)
    ideal_dcg = sum(1 / math.log2(rank + 2) for rank in range(min(len(relevant), top_k)))
    return {
        "relevant_ranks": relevant_ranks,
        "hit_at_1": int(bool(set(keys[:1]) & relevant)),
        "hit_at_3": int(bool(set(keys[:3]) & relevant)),
        "hit_at_5": int(bool(set(keys[:top_k]) & relevant)),
        "recall_at_5": len(set(keys[:top_k]) & relevant) / len(relevant),
        "mrr_at_5": reciprocal_rank,
        "ndcg_at_5": dcg / ideal_dcg if ideal_dcg else 0.0,
        "retrieved": keys,
    }


def summarize(records: list[dict]) -> dict[str, dict]:
    summary = {}
    for mode in MODES:
        rows = [record for record in records if record["mode"] == mode]
        summary[mode] = {
            metric: statistics.mean(row[metric] for row in rows)
            for metric in ("hit_at_1", "hit_at_3", "hit_at_5", "recall_at_5", "mrr_at_5", "ndcg_at_5", "fanout_wall_ms", "fusion_ms", "retrieval_step_wall_ms")
        }
    return summary


def write_chart(summary: dict[str, dict], output: Path) -> None:
    import matplotlib.pyplot as plt

    labels = {"text": "Text", "visual": "Page images", "combined": "Combined"}
    colors = {"text": "#2878B5", "visual": "#E17C05", "combined": "#3A923A"}
    fig, (quality_ax, latency_ax) = plt.subplots(1, 2, figsize=(11, 4.8), gridspec_kw={"width_ratios": [2.1, 1]})
    metrics = (("hit_at_1", "Hit@1"), ("recall_at_5", "Recall@5"), ("mrr_at_5", "MRR@5"), ("ndcg_at_5", "nDCG@5"))
    positions = list(range(len(metrics)))
    width = 0.24
    for mode_index, mode in enumerate(MODES):
        values = [summary[mode][key] for key, _ in metrics]
        offsets = [position + (mode_index - 1) * width for position in positions]
        quality_ax.bar(offsets, values, width, label=labels[mode], color=colors[mode])
    quality_ax.set_xticks(positions, [label for _, label in metrics])
    quality_ax.set_ylim(0, 1.05)
    quality_ax.set_ylabel("Metric score (0 to 1)")
    quality_ax.set_title("Relevant page retrieval")
    quality_ax.grid(axis="y", alpha=0.25)
    quality_ax.legend(frameon=False, loc="upper left")
    latency_ax.bar(
        [labels[mode] for mode in MODES],
        [summary[mode]["retrieval_step_wall_ms"] for mode in MODES],
        color=[colors[mode] for mode in MODES],
    )
    latency_ax.set_ylabel("Mean retrieval-step wall time (ms)")
    latency_ax.set_title("Concurrent retrieval step")
    latency_ax.grid(axis="y", alpha=0.25)
    fig.suptitle("PDF retrieval benchmark: IR metrics", fontsize=14)
    fig.text(0.5, 0.01, "Fan-out: text 2 searches, page images 1, combined 3. Wall times are not directly comparable.", ha="center", fontsize=9)
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    fig.savefig(output, dpi=180, bbox_inches="tight")
    plt.close(fig)


async def main_async() -> None:
    parser = argparse.ArgumentParser(description="Measure retrieval quality on fixed PDF questions.")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "benchmark_results")
    args = parser.parse_args()
    if args.top_k != 5:
        raise SystemExit("This benchmark reports metrics at k=5; use the default --top-k 5.")

    load_credentials()
    client = AsyncClient(
        api_key=os.environ["TOPK_API_KEY"],
        region=os.environ["TOPK_REGION"],
        retry_config=RetryConfig(max_retries=0, timeout=20_000, backoff=BackoffConfig()),
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    inventories = {
        TEXT_COLLECTION: await collection_inventory(client, TEXT_COLLECTION),
        IMAGE_COLLECTION: await collection_inventory(client, IMAGE_COLLECTION),
    }
    expected_docs = sorted(path.stem for path in (ROOT / "data").glob("*.pdf"))
    print("Indexed text documents:", ", ".join(inventories[TEXT_COLLECTION]["documents"]), flush=True)
    print("Indexed image documents:", ", ".join(inventories[IMAGE_COLLECTION]["documents"]), flush=True)
    missing_text = sorted(set(expected_docs) - set(inventories[TEXT_COLLECTION]["documents"]))
    missing_images = sorted(set(expected_docs) - set(inventories[IMAGE_COLLECTION]["documents"]))
    if missing_text or missing_images:
        print("Missing text documents:", ", ".join(missing_text) or "none", flush=True)
        print("Missing image documents:", ", ".join(missing_images) or "none", flush=True)
    records = []
    for case in CASES:
        for mode in MODES:
            hits, timing = await ranked_pages(client, case["query"], mode, args.top_k)
            scores = score_case(case, hits, args.top_k)
            records.append(
                {
                    "case_id": case["id"],
                    "query": case["query"],
                    "mode": mode,
                    **timing,
                    **scores,
                }
            )
            rank = scores["relevant_ranks"][0] if scores["relevant_ranks"] else "miss"
            print(
                f"{case['id']:24} {mode:8} relevant rank={rank!s:>4} "
                f"fanout={timing['fanout_wall_ms']:7.1f} ms "
                f"fusion={timing['fusion_ms']:5.2f} ms "
                f"step={timing['retrieval_step_wall_ms']:7.1f} ms",
                flush=True,
            )

    summary = summarize(records)
    (args.output_dir / "summary.json").write_text(
        json.dumps({"queries": len(CASES), "index_inventory": inventories, "summary": summary}, indent=2) + "\n"
    )
    with (args.output_dir / "query_results.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=("case_id", "query", "mode", "fanout_wall_ms", "fusion_ms", "retrieval_step_wall_ms", "relevant_ranks", "hit_at_1", "hit_at_3", "hit_at_5", "recall_at_5", "mrr_at_5", "ndcg_at_5", "retrieved"),
        )
        writer.writeheader()
        for row in records:
            writer.writerow({**row, "relevant_ranks": json.dumps(row["relevant_ranks"]), "retrieved": json.dumps(row["retrieved"])})
    chart_path = args.output_dir / "retrieval_metrics.png"
    write_chart(summary, chart_path)
    print("\nMean metrics across the fixed query set")
    for mode in MODES:
        values = summary[mode]
        print(
            f"{mode:8} Hit@1={values['hit_at_1']:.3f} Hit@3={values['hit_at_3']:.3f} "
            f"Hit@5={values['hit_at_5']:.3f} Recall@5={values['recall_at_5']:.3f} "
            f"MRR@5={values['mrr_at_5']:.3f} "
            f"nDCG@5={values['ndcg_at_5']:.3f} "
            f"mean_fanout={values['fanout_wall_ms']:.1f}ms "
            f"mean_fusion={values['fusion_ms']:.2f}ms "
            f"mean_retrieval_step={values['retrieval_step_wall_ms']:.1f}ms"
        )
    print(f"Chart: {chart_path.relative_to(ROOT)}")


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
