import { readFile } from "node:fs/promises";
import { join } from "node:path";

export const runtime = "nodejs";

export async function GET(request: Request, { params }: { params: Promise<{ doc: string }> }) {
  const { doc } = await params;
  if (doc === "." || doc === ".." || !/^[a-zA-Z0-9_.-]+$/.test(doc)) return new Response("Not found", { status: 404 });
  try {
    const preview = new URL(request.url).searchParams.get("preview");
    if (preview !== null) {
      if (!/^[1-9]\d{0,5}$/.test(preview)) return new Response(null, { status: 400 });
      const image = await readFile(join(process.cwd(), "..", ".cache", doc, "previews", preview + ".jpg"));
      return new Response(image, { headers: { "Content-Type": "image/jpeg" } });
    }
    const file = await readFile(join(process.cwd(), "..", "data", `${doc}.pdf`));
    return new Response(file, {
      headers: { "Content-Type": "application/pdf", "Content-Disposition": "inline" },
    });
  } catch {
    return new Response("Not found", { status: 404 });
  }
}
