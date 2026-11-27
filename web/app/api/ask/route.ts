import { answerStream, retrieve } from "@/lib/answer";
import type { SearchHit } from "@/lib/types";

export const runtime = "nodejs";

export async function POST(request: Request) {
  const body = await request.json().catch(() => null);
  const question = typeof body?.question === "string" ? body.question.trim().slice(0, 500) : "";
  if (!question) return Response.json({ error: "Ask a question." }, { status: 400 });

  const mode = body?.mode ?? "combined";
  if (!["combined", "visual", "text"].includes(mode)) return Response.json({ error: "Unknown search mode." }, { status: 400 });
  let hits: SearchHit[];
  try {
    hits = await retrieve(question, mode);
  } catch (error) {
    const message = error instanceof Error ? error.message : "";
    if (message === "not configured") {
      return Response.json({ error: "Add TOPK_API_KEY and TOPK_REGION to .env, then restart." }, { status: 503 });
    }
    if (message.toLowerCase().includes("collection not found")) {
      return Response.json({ error: "The search index is incomplete. Run uv run pipeline/index.py to index passages and page images." }, { status: 503 });
    }
    if (message.toLowerCase().includes("quotaexceeded") || message.toLowerCase().includes("too many requests")) {
      return Response.json({ error: "TopK search quota reached. Wait for the quota window to reset, then try again or request a higher quota from TopK." }, { status: 429 });
    }
    console.error("TopK retrieval failed:", error);
    return Response.json({ error: "Retrieval failed. Try again." }, { status: 502 });
  }

  const lean = hits.map(({ passage, ...rest }) => rest);
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    async start(controller) {
      controller.enqueue(encoder.encode(JSON.stringify({ hits: lean }) + "\n"));
      if (!hits.length) {
        controller.enqueue(encoder.encode("No matching pages found. Try another description or search mode."));
        controller.close();
        return;
      }
      try {
        const answer = await answerStream(question, hits);
        for await (const event of answer) {
          if (event.type === "content_block_delta" && event.delta.type === "text_delta") {
            controller.enqueue(encoder.encode(event.delta.text));
          }
        }
        await answer.finalMessage();
      } catch (error) {
        const message = error instanceof Error ? error.message : "";
        const note =
          message === "missing page evidence"
            ? "The matching pages could not be rendered for the answer. Open a page to inspect the original."
            : message === "no anthropic key"
            ? "Add ANTHROPIC_API_KEY to .env and restart to get written answers. Open a matching page to inspect the source."
            : "The answer model is unavailable right now. Open a matching page to inspect the source.";
        controller.enqueue(encoder.encode(note));
      }
      controller.close();
    },
  });

  return new Response(stream, {
    headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" },
  });
}
