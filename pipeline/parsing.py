import json
import math
import subprocess
import re
from html.parser import HTMLParser
from pathlib import Path

from metadata import document_metadata, element_metadata

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = ROOT / ".cache"
SKIPPED = {"Header", "Footer", "PageNumber", "PageBreak"}
LEADER_RE = re.compile(r"(?:\.\s?){4,}\s*\d+\s*$", re.M)
CAPTION_RE = re.compile(r"^\s*(?:Figure|Fig\.?)\s*\d+(?:[-.]\d+)*\b", re.I)
LEADER_NOISE_RE = re.compile(r"(?:(?:^|(?<=\s))[.\-·ceanrotsw]{1,14}(?:\s+|$)){4,}")


def clean_text(value: str) -> str:
    cleaned = LEADER_NOISE_RE.sub(lambda m: " " if ".." in m.group(0) or "cece" in m.group(0) else m.group(0), value)
    return re.sub(r"[ \t]+", " ", re.sub(r"\s*\.{3,}\s*", " ", cleaned)).strip()


class TableRows(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.pending: dict[int, tuple[int, str]] = {}
        self.header_rows = 0
        self.in_header = False
        self.cell: list[str] | None = None

    def handle_starttag(self, tag, attrs) -> None:
        if tag == "thead":
            self.in_header = True
        if tag == "tr":
            self.header_rows += int(self.in_header)
            self.rows.append([])
        elif tag in {"td", "th"}:
            spans = dict(attrs)
            self.width = self.span(spans.get("colspan"))
            self.height = self.span(spans.get("rowspan"))
            self.cell = []
        elif tag == "br" and self.cell is not None:
            self.cell.append(" ")

    def handle_data(self, data) -> None:
        if self.cell is not None:
            self.cell.append(data)

    @staticmethod
    def span(value) -> int:
        return min(256, max(1, int(value))) if value and value.isdecimal() else 1

    def fill_spans(self) -> None:
        row = self.rows[-1]
        while len(row) in self.pending:
            column = len(row)
            remaining, value = self.pending.pop(column)
            row.append(value)
            if remaining > 1:
                self.pending[column] = (remaining - 1, value)

    def handle_endtag(self, tag) -> None:
        if tag == "thead":
            self.in_header = False
        if tag == "tr" and self.rows:
            self.fill_spans()
        if tag in {"td", "th"} and self.cell is not None:
            if not self.rows:
                self.rows.append([])
            value = clean_text("".join(self.cell))
            for _ in range(self.width):
                self.fill_spans()
                column = len(self.rows[-1])
                self.rows[-1].append(value)
                if self.height > 1:
                    self.pending[column] = (self.height - 1, value)
            self.cell = None


def table_rows(element: dict) -> list[str]:
    html = element.get("metadata", {}).get("text_as_html")
    if html:
        parser = TableRows()
        parser.feed(html)
        headers = parser.rows[:parser.header_rows]
        rows = []
        if headers:
            columns = []
            for index in range(max(map(len, headers))):
                labels = dict.fromkeys(row[index] for row in headers if index < len(row) and row[index])
                columns.append(" / ".join(labels))
            rows.append(" | ".join(columns))
        rows.extend(" | ".join(row) for row in parser.rows[parser.header_rows:] if any(row))
        if rows:
            return rows
    return [clean_text(line) for line in element.get("text", "").splitlines() if clean_text(line)]


def check_numeric_table(pdf: Path, element: dict, rows: list[str]) -> list[str]:
    suspicious = re.compile(r"\b\d+\.\d+\.\d+")
    if not any(suspicious.search(row) for row in rows):
        return rows
    metadata = element["metadata"]
    page = str(metadata["page_number"])
    box = metadata.get("coordinates") or {}
    uncertain = ["OCR warning: verify numeric cells against the original page.", *rows]
    if box.get("system") != "PixelSpace" or not box.get("points"):
        return uncertain
    info = subprocess.check_output(["pdfinfo", "-f", page, "-l", page, str(pdf)], text=True)
    size = re.search(r"size:\s*([\d.]+) x ([\d.]+) pts", info)
    if not size or not re.search(r"rot:\s*0\s*$", info, re.M):
        return uncertain
    xs, ys = zip(*box["points"])
    sx = float(size[1]) / box["layout_width"]
    sy = float(size[2]) / box["layout_height"]
    x, y = max(0, math.floor(min(xs) * sx) - 1), max(0, math.floor(min(ys) * sy) - 1)
    width, height = math.ceil(max(xs) * sx) + 1 - x, math.ceil(max(ys) * sy) + 1 - y
    native = subprocess.check_output([
        "pdftotext", "-layout", "-f", page, "-l", page, "-r", "72", "-x", str(x),
        "-y", str(y), "-W", str(width), "-H", str(height), str(pdf), "-"
    ], text=True)
    lines = [line.rstrip() for line in native.splitlines() if line.strip()]
    numeric = re.compile(r"\b\d+\.\d+\b")
    shared = set(numeric.findall(native)) & set(numeric.findall(" ".join(rows)))
    if len(shared) < 3 or suspicious.search(native):
        return uncertain
    return lines


def build_pages(elements: list[dict], pdf: Path | None = None) -> list[dict]:
    grouped: dict[int, list[dict]] = {}
    for element in elements:
        number = element.get("metadata", {}).get("page_number")
        if number is not None and element.get("type") not in SKIPPED:
            grouped.setdefault(number, []).append(element)

    pages, section = [], ""
    for number in sorted(grouped):
        blocks, has_image = [], False
        for element in grouped[number]:
            kind, value = element.get("type"), clean_text(element.get("text") or "")
            info = element_metadata(element)
            if kind == "Table":
                rows = table_rows(element)
                if rows and pdf:
                    rows = check_numeric_table(pdf, element, rows)
                if rows:
                    blocks.append({"kind": "table", "rows": rows, "element": info})
            elif kind == "Image":
                has_image = True
                if value:
                    blocks.append({"kind": "figure", "text": value, "element": info})
            elif kind == "FigureCaption" or CAPTION_RE.match(value):
                blocks.append({"kind": "figure", "text": value, "element": info})
            elif value:
                blocks.append({"kind": "text", "text": value, "element": info})
                if kind == "Title" and len(value) > 3 and not LEADER_RE.search(value):
                    section = value[:120]
        all_text = "\n".join(
            "\n".join(block["rows"]) if block["kind"] == "table" else block["text"] for block in blocks
        )
        pages.append({
            "page_number": number,
            "section": section,
            "is_toc": len(LEADER_RE.findall("\n".join(e.get("text") or "" for e in grouped[number]))) >= 6 or bool(re.search(r"^\s*(table of )?contents\s*$", all_text[:300], re.I | re.M)),
            "has_table": any(block["kind"] == "table" for block in blocks),
            "has_figure": has_image or any(block["kind"] == "figure" for block in blocks),
            "blocks": blocks,
        })
    return pages


def run(doc_ids: list[str]) -> None:
    for doc_id in doc_ids:
        elements = json.loads((CACHE / doc_id / "elements.json").read_text())
        document = document_metadata(DATA / f"{doc_id}.pdf", elements)
        pages = build_pages(elements, DATA / f"{doc_id}.pdf")
        (CACHE / doc_id / "document.json").write_text(json.dumps(document, ensure_ascii=False))
        with (CACHE / doc_id / "pages.jsonl").open("w") as handle:
            for page in pages:
                handle.write(json.dumps(page, ensure_ascii=False) + "\n")
        print(
            f"parsed {doc_id}: {document['total_pages']} pages, "
            f"{sum(b['kind'] == 'table' for p in pages for b in p['blocks'])} tables, "
            f"{sum(p['has_figure'] for p in pages)} figure pages",
            flush=True,
        )
