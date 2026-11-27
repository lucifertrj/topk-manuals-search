import json
import subprocess
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image
from topk_sdk import AsyncClient
from topk_sdk.data import image as image_value
from topk_sdk.error import CollectionAlreadyExistsError
from topk_sdk.query import field, fn, select
from topk_sdk.schema import image, semantic_index, text, int as integer

ROOT = Path(__file__).resolve().parent.parent
COLLECTION = "agent_page_images_v1"
SCHEMA = {
    "page_image": image().required().index(semantic_index()),
    "doc_id": text().required(),
    "page_number": integer().required(),
    "generation": text().required(),
}


def page_records(doc_id, generation):
    cache = ROOT / ".cache" / doc_id
    document = json.loads((cache / "document.json").read_text())
    pdf = ROOT / document["source"]
    info = subprocess.check_output(["pdfinfo", str(pdf)], text=True)
    count = int(next(line.split(":")[1] for line in info.splitlines() if line.startswith("Pages:")))
    previews = cache / "previews"
    previews.mkdir(exist_ok=True)
    for number in range(1, count + 1):
        page = str(number)
        raw = subprocess.check_output([
            "pdftoppm", "-f", page, "-l", page, "-singlefile", "-scale-to", "1568", "-jpeg", str(pdf)
        ])
        with Image.open(BytesIO(raw)) as raster:
            while len(raw) > 100_000:
                raster.thumbnail((raster.width * 4 // 5, raster.height * 4 // 5))
                encoded = BytesIO()
                raster.save(encoded, "JPEG", quality=85)
                raw = encoded.getvalue()
            raster.thumbnail((220, 280))
            preview = previews / f"{page}.jpg"
            pending = preview.with_suffix(".part")
            raster.save(pending, "JPEG", quality=80)
            pending.replace(preview)
        yield {
            "_id": f"{doc_id}:{page}", "doc_id": doc_id, "page_number": number,
            "title": document["title"], "generation": generation, "page_image": image_value(raw)
        }


async def upload(client: AsyncClient, doc_ids: list[str]) -> None:
    try:
        await client.collections().create(COLLECTION, schema=SCHEMA)
    except CollectionAlreadyExistsError:
        pass
    collection = client.collection(COLLECTION)
    generation = uuid4().hex
    batch, count = [], 0
    for doc_id in doc_ids:
        for record in page_records(doc_id, generation):
            if count == 0:
                query_text = record["title"]
            batch.append(record)
            count += 1
            if len(batch) == 8:
                lsn = await collection.upsert(batch)
                batch = []
    if batch:
        lsn = await collection.upsert(batch)
    if count:
        current_pages = field("doc_id").in_(doc_ids) & (field("generation") == generation)
        lsn = await collection.delete(field("doc_id").in_(doc_ids) & (field("generation") != generation))
        stored = await collection.query(
            select("doc_id", "page_number").filter(current_pages).limit(count),
            lsn=lsn,
        )
        if len(stored) != count:
            raise RuntimeError(f"Visual index page count mismatch: wrote {count}, found {len(stored)}")
        hits = await collection.query(
            select("doc_id", "page_number", score=fn.semantic_similarity("page_image", query_text))
            .sort(field("score"), asc=False)
            .limit(1),
            lsn=lsn,
        )
        if not hits:
            raise RuntimeError("TopK returned no image hits after indexing")
        hit = hits[0]
        print(f'Live image query {query_text!r}: {hit["doc_id"]}, page {hit["page_number"]}, score {hit["score"]}', flush=True)
    print(f"indexed {count} page images in {COLLECTION}", flush=True)
