import json
import re
from pathlib import Path

from metadata import chunk_metadata

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
MAX_BODY = 3000
OVERLAP = 200
MAX_TOTAL = 4000
SPEC_RE = re.compile(r"\b\d+(?:\.\d+)?\s?(?:[mkMGnpµμ]?(?:V|A|Hz|W|F|H|Ω|ohm|s)|°C|ppm|dB|%)(?![A-Za-z])")


def split_long(value: str) -> list[str]:
    parts = []
    while len(value) > MAX_BODY:
        parts.append(value[:MAX_BODY])
        value = value[MAX_BODY - OVERLAP:]
    return parts + [value]


def prose_units(blocks: list[dict]) -> list[tuple[str, list[dict]]]:
    units, body, elements = [], "", []
    for block in blocks:
        for line in block["text"].splitlines():
            for part in split_long(line):
                if body and len(body) + len(part) + 1 > MAX_BODY:
                    units.append((body, elements))
                    body, elements = body[-OVERLAP:], elements[-1:]
                body = f"{body}\n{part}" if body else part
                if block["element"] not in elements:
                    elements = elements + [block["element"]]
    if body.strip():
        units.append((body, elements))
    return units


def split_table(rows: list[str]) -> list[str]:
    header = rows[0][:600]
    parts, current = [], ""
    for row in rows:
        if current and len(current) + len(row) + 1 <= MAX_BODY:
            current += "\n" + row
            continue
        if current:
            parts.append(current)
        prefix = header + "\n" if parts else ""
        while len(prefix) + len(row) > MAX_BODY:
            size = MAX_BODY - len(prefix)
            parts.append(prefix + row[:size])
            row = row[size:]
            prefix = header + "\n"
        current = prefix + row
    if current:
        parts.append(current)
    return parts


def page_chunks(page: dict, document: dict) -> list[dict]:
    prose_type = "toc" if page["is_toc"] else "text"
    table_type = "toc" if page["is_toc"] else "table"
    units = [(prose_type, body, items) for body, items in prose_units([b for b in page["blocks"] if b["kind"] == "text"])]
    for block in page["blocks"]:
        if block["kind"] == "table":
            units += [(table_type, part, [block["element"]]) for part in split_table(block["rows"])]
        elif block["kind"] == "figure":
            units += [("figure", part, [block["element"]]) for part in split_long(block["text"])]

    chunks = []
    for index, (content_type, body, elements) in enumerate(units):
        context = f"{document['title']} ({document['filename']}), page {page['page_number']}"
        if page["section"]:
            context += f", section {page['section']}"
        chunks.append({
            **chunk_metadata(document, page["page_number"], elements),
            "_id": f"{document['doc_id']}:{page['page_number']}:{index}",
            "chunk_index": index,
            "content_type": content_type,
            "section": page["section"],
            "text": f"{context}\n{content_type.upper()}:\n{body}"[:MAX_TOTAL],
            "has_table": page["has_table"],
            "has_figure": page["has_figure"],
            "has_specs": len(SPEC_RE.findall(body)) >= 3,
        })
    return chunks


def run(doc_ids: list[str]) -> list[dict]:
    chunks = []
    for doc_id in doc_ids:
        document = json.loads((CACHE / doc_id / "document.json").read_text())
        for line in (CACHE / doc_id / "pages.jsonl").open():
            chunks.extend(page_chunks(json.loads(line), document))
    with (CACHE / "chunks.jsonl").open("w") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk, ensure_ascii=False) + "\n")
    print(f"chunked {len(chunks)} chunks, longest {max(len(c['text']) for c in chunks)} characters", flush=True)
    return chunks
