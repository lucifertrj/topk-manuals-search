"use client";

import { useEffect, useRef, useState } from "react";
import * as pdfjs from "pdfjs-dist";
import type { PDFPageProxy } from "pdfjs-dist";
import type { Box } from "@/lib/types";

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  "pdfjs-dist/build/pdf.worker.min.mjs",
  import.meta.url,
).toString();

export default function PdfPage({ docId, page, boxes }: { docId: string; page: number; boxes: Box[] }) {
  const holder = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const pageRef = useRef<PDFPageProxy | null>(null);
  const renderRef = useRef<pdfjs.RenderTask | null>(null);
  const widthRef = useRef(0);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

  useEffect(() => {
    let cancelled = false;
    widthRef.current = 0;
    setStatus("loading");

    async function draw() {
      const target = holder.current;
      const element = canvas.current;
      const loaded = pageRef.current;
      if (!target || !element || !loaded) return;
      const width = Math.round(target.clientWidth);
      if (width === 0 || width === widthRef.current) return;
      widthRef.current = width;

      renderRef.current?.cancel();
      const base = loaded.getViewport({ scale: 1 });
      const scale = width / base.width;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const viewport = loaded.getViewport({ scale: scale * dpr });
      element.width = viewport.width;
      element.height = viewport.height;
      element.style.width = `${width}px`;
      element.style.height = `${base.height * scale}px`;
      try {
        renderRef.current = loaded.render({ canvas: element, canvasContext: element.getContext("2d")!, viewport });
        await renderRef.current.promise;
        if (!cancelled) setStatus("ready");
      } catch (error) {
        if (!cancelled && (error as { name?: string })?.name !== "RenderingCancelledException") setStatus("error");
      }
    }

    const task = pdfjs.getDocument(`/api/pdf/${docId}`);
    task.promise
      .then((pdf) => pdf.getPage(page))
      .then((loaded) => {
        if (cancelled) return;
        pageRef.current = loaded;
        draw();
      })
      .catch(() => !cancelled && setStatus("error"));

    const observer = new ResizeObserver(() => draw());
    if (holder.current) observer.observe(holder.current);

    return () => {
      cancelled = true;
      observer.disconnect();
      renderRef.current?.cancel();
      pageRef.current = null;
      task.destroy();
    };
  }, [docId, page]);

  return (
    <div className="pdf-page" ref={holder}>
      <canvas ref={canvas} />
      {status === "ready" && (
        <div className="pdf-highlights">
          {boxes.map((box, index) => (
            <span
              key={index}
              className="pdf-highlight"
              style={{
                left: `${box.x * 100}%`,
                top: `${box.y * 100}%`,
                width: `${box.w * 100}%`,
                height: `${box.h * 100}%`,
              }}
            />
          ))}
        </div>
      )}
      {status === "loading" && <p className="pdf-status">Loading page…</p>}
      {status === "error" && <p className="pdf-status">Could not render this page. Use Open PDF.</p>}
    </div>
  );
}
