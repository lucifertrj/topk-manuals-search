import json
import os
from pathlib import Path

os.environ.setdefault("UNSTRUCTURED_DISABLE_NOTICE", "1")

from metadata import file_hash
from unstructured.partition.pdf import partition_pdf
from unstructured.staging.base import elements_to_dicts

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = ROOT / ".cache"


def partition(pdf: Path) -> list[dict]:
    elements = partition_pdf(
        filename=str(pdf),
        strategy="hi_res",
        infer_table_structure=True,
        languages=["eng"],
    )
    if not elements:
        raise RuntimeError(f"{pdf.name}: Unstructured returned no elements")
    return elements_to_dicts(elements)


def process(doc_id: str) -> str:
    pdf = DATA / f"{doc_id}.pdf"
    elements = partition(pdf)
    out = CACHE / doc_id
    out.mkdir(parents=True, exist_ok=True)
    partial = out / "elements.json.tmp"
    partial.write_text(json.dumps(elements, ensure_ascii=False))
    partial.replace(out / "elements.json")
    (out / "file_hash").write_text(file_hash(pdf))
    return f"ocr {doc_id}: {len(elements)} elements"


def is_current(doc_id: str) -> bool:
    elements, stored = CACHE / doc_id / "elements.json", CACHE / doc_id / "file_hash"
    return elements.exists() and stored.exists() and stored.read_text() == file_hash(DATA / f"{doc_id}.pdf")


def run(doc_ids: list[str], force: bool) -> None:
    pending = [d for d in doc_ids if force or not is_current(d)]
    print(f"ocr {len(pending)}/{len(doc_ids)} documents", flush=True)
    for doc_id in pending:
        print(process(doc_id), flush=True)
