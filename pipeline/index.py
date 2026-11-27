import argparse
import asyncio
import fcntl
import os
from pathlib import Path

import chunking
import ocr
import parsing
import visual
from dotenv import load_dotenv
from topk_sdk import AsyncClient
from topk_sdk.error import CollectionAlreadyExistsError
from topk_sdk.query import field, select
from topk_sdk.schema import bool as bool_
from topk_sdk.schema import int as int_
from topk_sdk.schema import keyword_index, semantic_index, text

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
COLLECTION = "agent_papers_v1"
BATCH = 200
SCHEMA = {
    "doc_id": text().required(),
    "title": text().required().index(keyword_index()),
    "content_type": text().required(),
    "source": text().required(),
    "filename": text().required(),
    "filetype": text().required(),
    "file_hash": text().required(),
    "last_modified": text().required(),
    "total_pages": int_().required(),
    "page_number": int_().required(),
    "chunk_index": int_().required(),
    "text": text().required().index(semantic_index()),
    "has_table": bool_().required(),
    "has_figure": bool_().required(),
    "has_specs": bool_().required(),
}


async def upload(client: AsyncClient, chunks: list[dict], doc_ids: list[str]) -> None:
    if not chunks:
        raise SystemExit("No text chunks were produced; existing records were not changed.")
    try:
        await client.collections().create(COLLECTION, schema=SCHEMA)
    except CollectionAlreadyExistsError:
        pass
    collection = client.collection(COLLECTION)
    await collection.delete(field("doc_id").in_(doc_ids))
    lsn = ""
    for start in range(0, len(chunks), BATCH):
        lsn = await collection.upsert(chunks[start:start + BATCH])
    stored = await collection.query(
        select("_id").filter(field("doc_id").in_(doc_ids)).limit(len(chunks)),
        lsn=lsn,
    )
    if len(stored) != len(chunks):
        raise SystemExit(f"count mismatch: wrote {len(chunks)}, TopK returned {len(stored)}")
    print(f"indexed {len(stored)} chunks for {len(doc_ids)} documents in {COLLECTION}", flush=True)


async def main_async() -> None:
    parser = argparse.ArgumentParser(description="Index PDF passages and page images in TopK.")
    parser.add_argument("--doc", action="append", dest="selected_docs", help="PDF filename stem to index. Repeat to select several.")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    missing = [k for k in ("TOPK_API_KEY", "TOPK_REGION") if not os.environ.get(k)]
    if missing:
        raise SystemExit(f"Set {', '.join(missing)} in .env")

    client = AsyncClient(api_key=os.environ["TOPK_API_KEY"], region=os.environ["TOPK_REGION"])
    available = sorted(path.stem for path in DATA.glob("*.pdf"))
    doc_ids = sorted(set(args.selected_docs)) if args.selected_docs else available
    unknown = sorted(set(doc_ids) - set(available))
    if unknown:
        raise SystemExit(f"PDFs not found in data/: {', '.join(unknown)}")
    if not doc_ids:
        raise SystemExit("Add PDFs to data/")
    parsing.CACHE.mkdir(exist_ok=True)
    with (parsing.CACHE / "index.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ocr.run(doc_ids, False)
        parsing.run(doc_ids)
        await upload(client, chunking.run(doc_ids), doc_ids)
        await visual.upload(client, doc_ids)
        print(f"Indexed passages and page images for {len(doc_ids)} PDFs.", flush=True)


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
