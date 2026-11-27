# Topk Manuals Search

Semantic Q&A over a collection of technical PDFs, retrieved with TopK. The local collection combines scientific papers on self-improving agents with electronics manuals for development and charging hardware. The manuals are included in `data/`; [`data/SOURCES.md`](data/SOURCES.md) lists sources and licenses for those manuals and links to the papers.

Sample sources include [A Self-Improving Coding Agent papers](https://arxiv.org/abs/2504.15228), [AlphaEvolve](https://arxiv.org/abs/2506.13131), a [Development board manual](https://www.olimex.com/Products/Duino/AVR/OLIMEXINO-32U4/resources/OLIMEXINO-32U4.pdf), and a [Battery charger manual](https://www.olimex.com/Products/Power-Supply/Modules/USB-uLiPo/resources/USB-uLiPo.pdf).

> Drop more PDF manuals, research papers, patents, or other technical documents in `data/`, index them, and ask questions that jump to the relevant passage, table, or figure.

## Setup

```bash
brew install tesseract poppler
uv sync
cp -n .env.example .env
```

Set these in `.env`:

```bash
TOPK_API_KEY=
TOPK_REGION=aws-eu-central-1-monstera
ANTHROPIC_API_KEY=
```

TopK for retrieval; `ANTHROPIC_API_KEY` (Claude Haiku 4.5) writes the answers. Without it, search still works and the retrieved passages still show — only the written answer is skipped.

## Build the index

```bash
uv run pipeline/index.py
```

## Run the app

```bash
cd web
npm install
npm run dev
```

Open http://localhost:3000

## Benchmark retrieval

Run the fixed question set against the indexed TopK collections:

```bash
uv run benchmark.py
```

The script compares text search, page-image search, and combined search over 20 questions from the manuals and research papers. It reports Hit@k, Recall@5, MRR@5, nDCG@5, and mean retrieval-step wall time. Each question has manually assigned relevant pages in `benchmark.py`; I have not independently audited the labels against every PDF page, so metric quality depends on those judgments being correct. These results describe this question set and index, not general retrieval quality.

Latest run, across 20 manually labeled questions with 21 relevant-page judgments:

| Search path | Hit@1 | Hit@5 | Recall@5 | MRR@5 | nDCG@5 | Mean retrieval-step wall time |
|---|---:|---:|---:|---:|---:|---:|
| Text | 9/20 | 18/20 | 0.875 | 0.603 | 0.668 | 1,049 ms |
| Page images | 12/20 | 20/20 | 1.000 | 0.760 | 0.821 | 303 ms |
| Combined | 11/20 | 20/20 | 1.000 | 0.713 | 0.788 | 1,107 ms |

> We can set up EDD workflow as well for the same and run the IR Metrics from my library [Evret](https://github.com/kaivid-labs/evret/)

## Design notes

### Page retrieval

The indexer renders every PDF page with Poppler, including pages without OCR text. It sends one JPEG per page to the managed image semantic index in `agent_page_images_v1`. TopK encodes the pixels using its multimodal multi-vector model. Small JPEG previews are stored under `.cache/<doc_id>/previews/`. Keep the PDFs and previews available to the web server.

Choose **Visuals** to search the page images with a text description, **Text** to search extracted passages with semantic and BM25 retrieval, or **Text + visuals** to combine all three ranked lists. Each page contributes once per list to reciprocal rank fusion (offset 60). Results show which sources matched and open the original PDF page. For visual matches the answer model receives the rendered page even when OCR found no figure or table.

Run `uv run pipeline/index.py` after adding or replacing PDFs. Every run indexes both passages and page images and verifies both TopK record counts before reporting completion.

[TopK image semantic search](https://docs.topk.io/guides/semantic-search)
