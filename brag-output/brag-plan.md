# Brag plan: Topk Manuals Search

**What it is:** Ask a question in plain words and get the exact page of a scanned electronics manual or datasheet, whether the answer is text, a table, or a schematic.
**Who it's for:** Hardware people stuck scrolling scanned PDFs that have no usable text for Ctrl+F.
**What sets it apart:** TopK indexes every rendered page *image* as well as the OCR'd passages. That means a query like "battery charger schematic" lands on a page that is almost entirely drawing.
**Most impressive claim (README benchmark):** page-image search hit the right page in the top 5 for 20 of 20 questions, with a mean retrieval time of 303 ms. Footnoted as "20 hand-labeled questions".
**Focus (user):** TopK usage and the topk-embed-v1 model family. No voice. About 20 s.
**Tone:** `polished` / `app-store`: the app's own paper and iris palette, Newsreader + Space Grotesk.
**Share caption:** "Ctrl+F can't read a schematic."

## Storyboard (30 fps, 1920×1080, 20.0 s; cuts land on music beats)

| # | Time | Scene | On screen |
|---|---|---|---|
| 1 | 0.0–3.0 | Hook | Real scanned manual pages fan in. "Somewhere in this scan is the charger schematic." |
| 2 | 3.0–6.5 | Reveal: the app | Rebuilt app UI: "Search manuals by meaning, text, and visuals." The Visuals chip is clicked, then "Find the page with the battery charger schematic." is typed and Ask is pressed. |
| 3 | 6.5–11.5 | How: TopK | "Every page, embedded by TopK." Hero pipeline art (PDF → text / schematic / table → search) beside the real schema code: `semantic_index()` on text and on `image()`, `fn.semantic_similarity("page_image", q)`, with a topk-embed-v1 badge. |
| 4 | 11.5–16.5 | Result | Matching-pages card for USB-uLiPo p.10 (Visual match). It opens into the real page and zooms to the LiPo Charger schematic with an iris highlight. "Matched on the picture, not the OCR." |
| 5 | 16.5–18.5 | Proof | 20/20 Hit@5 · 1.000 Recall@5 · 303 ms (page-image search, 20 hand-labeled questions). |
| 6 | 18.5–20.0 | Outro | "Topk Manuals Search" · "Powered by TopK · topk-embed-v1" · repo URL. |

Transitions: dip through the paper background (old out, then new in).
Audio: the bundled "happy beats business moves vol 1" track with beat grid 3.02 + 0.5n. Cuts fall at 3.02 / 6.52 / 11.52 / 16.52 / 18.52. Soft key-presses under the typing, clicks on the chip and on Ask, and a soft drop when the result lands. Fade out over the last 1.5 s.
