import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def document_title(path: Path, elements: list[dict]) -> str:
    try:
        info = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, errors="replace", timeout=10)
        title = re.search(r"^Title:[ \t]*(.+)$", info.stdout, re.M)
        if title and title[1].strip():
            return title[1].strip()[:240]
    except (OSError, subprocess.TimeoutExpired):
        pass
    titles = [
        (element["metadata"]["page_number"], element["text"].strip())
        for element in elements
        if element.get("type") == "Title"
        and element.get("metadata", {}).get("page_number") is not None
        and 4 <= len((element.get("text") or "").strip()) <= 120
        and re.search(r"[A-Za-z]{3}", element["text"])
    ]
    return min(titles, key=lambda item: item[0])[1] if titles else path.stem.replace("-", " ")


def document_metadata(path: Path, elements: list[dict]) -> dict:
    fields = [element.get("metadata", {}) for element in elements]
    modified = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
    return {
        "doc_id": path.stem,
        "source": path.relative_to(ROOT).as_posix(),
        "file_directory": path.parent.relative_to(ROOT).as_posix(),
        "filename": path.name,
        "filetype": next((f["filetype"] for f in fields if f.get("filetype")), "application/pdf"),
        "languages": sorted({language for f in fields for language in f.get("languages") or []}) or ["eng"],
        "last_modified": next((f["last_modified"] for f in fields if f.get("last_modified")), modified),
        "file_hash": file_hash(path),
        "total_pages": max((f["page_number"] for f in fields if f.get("page_number") is not None), default=0),
        "title": document_title(path, elements),
    }


def element_metadata(element: dict) -> dict:
    fields = element.get("metadata", {})
    return {
        "element_id": element.get("element_id"),
        "parent_id": fields.get("parent_id"),
        "category": element.get("type"),
        "coordinates": fields.get("coordinates"),
    }


def chunk_metadata(document: dict, page_number: int, elements: list[dict]) -> dict:
    merged = {
        **document,
        "page_number": page_number,
        "element_ids": [e["element_id"] for e in elements if e["element_id"]],
        "parent_ids": list(dict.fromkeys(e["parent_id"] for e in elements if e["parent_id"])),
        "categories": list(dict.fromkeys(e["category"] for e in elements if e["category"])),
        "coordinates": json.dumps([
            {"element_id": e["element_id"], **e["coordinates"]} for e in elements if e["coordinates"]
        ]),
    }
    return {key: value for key, value in merged.items() if value != []}
