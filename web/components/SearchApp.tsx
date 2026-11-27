"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import EvolutionTree from "./EvolutionTree";
import type { SearchHit, SearchMode } from "@/lib/types";

const PdfPage = dynamic(() => import("./PdfPage"), { ssr: false });

const EXAMPLES = [
  "In the ACE paper, what scores does the table on page 7 report for ReAct and ReAct + ACE on Test-Normal and Test-Challenge?",
  "In AlphaEvolve, what does the diagram of the evolutionary loop show happening to candidate programs?",
  "How does the Darwin Gödel Machine evaluate a code change before keeping it?",
];

type Status = "loading" | "streaming" | "done" | "error";
type Turn = { mode: SearchMode; id: string; question: string; hits: SearchHit[]; answer: string; status: Status };

function tags(hit: SearchHit) {
  return [hit.hasTable && "Table", hit.hasFigure && "Figure", hit.hasSpecs && "Numbers"].filter(Boolean) as string[];
}

export default function SearchApp() {
  const [mode, setMode] = useState<SearchMode>("combined");
  const [input, setInput] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [openHit, setOpenHit] = useState<SearchHit | null>(null);
  const feedRef = useRef<HTMLDivElement>(null);

  const active = turns.find((turn) => turn.id === activeId) ?? null;
  const busy = turns.some((turn) => turn.status === "loading" || turn.status === "streaming");

  function patch(id: string, update: Partial<Turn>) {
    setTurns((current) => current.map((turn) => (turn.id === id ? { ...turn, ...update } : turn)));
  }

  async function ask(question: string) {
    const text = question.trim();
    if (!text || busy) return;
    const id = `${Date.now()}`;
    setTurns((current) => [...current, { id, mode, question: text, hits: [], answer: "", status: "loading" }]);
    setActiveId(id);
    setInput("");

    let response: Response;
    try {
      response = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text, mode }),
      });
    } catch {
      patch(id, { status: "error", answer: "Network error. Try again." });
      return;
    }

    if (!response.ok || !response.body) {
      const data = await response.json().catch(() => ({}));
      patch(id, { status: "error", answer: data.error ?? "Something went wrong." });
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let headerEnd = -1;
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      if (headerEnd === -1) {
        headerEnd = buffer.indexOf("\n");
        if (headerEnd === -1) continue;
        const meta = JSON.parse(buffer.slice(0, headerEnd));
        patch(id, { hits: meta.hits, answer: buffer.slice(headerEnd + 1), status: "streaming" });
      } else {
        patch(id, { answer: buffer.slice(headerEnd + 1) });
      }
    }
    patch(id, { status: "done" });
  }

  useEffect(() => {
    feedRef.current?.scrollTo({ top: feedRef.current.scrollHeight, behavior: "smooth" });
  }, [turns]);

  useEffect(() => {
    if (!openHit) return;
    const close = (event: KeyboardEvent) => event.key === "Escape" && setOpenHit(null);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [openHit]);

  return (
    <div className="app">
      <section className="context">
        {active && active.hits.length > 0 ? (
          <>
            <header className="context-head">
              <h2>Matching pages</h2>
              <p>{active.hits.length} sources. Select a page to inspect the original.</p>
            </header>
            <div className="passages">
              {active.hits.map((hit) => (
                <button key={hit.id} className="passage" onClick={() => setOpenHit(hit)}>
                  <span className="page-preview">
                    <img alt="" loading="lazy" src={`/api/pdf/${encodeURIComponent(hit.docId)}?preview=${hit.page}`} onError={event => { event.currentTarget.hidden = true; }} />
                    <span>p. {hit.page}</span>
                  </span>
                  <span className="passage-main">
                    <span className="passage-title">{hit.title}</span>
                    <span className="passage-loc">
                      {hit.matched.length === 2 ? "Text and visual match" : hit.matched.includes("visual") ? "Visual match" : "Text match"}
                      {hit.section ? `, ${hit.section}` : ""}
                    </span>
                    {hit.snippet && <span className="passage-text">{hit.snippet}</span>}
                    {tags(hit).length > 0 && (
                      <span className="tags">
                        {tags(hit).map((tag) => (
                          <span key={tag}>{tag}</span>
                        ))}
                      </span>
                    )}
                  </span>
                </button>
              ))}
            </div>
          </>
        ) : (
          <div className="context-empty">
            <EvolutionTree />
            <div className="context-empty-inner">
              <h1>Search manuals by meaning, text, and visuals.</h1>
            </div>
          </div>
        )}
      </section>

      <section className="chat">
        <div className="chat-feed" ref={feedRef}>
          {turns.length === 0 && (
            <div className="greeting">
              <p className="greeting-lead">What do you want to know?</p>
              <ul className="examples">
                {EXAMPLES.map((example) => (
                  <li key={example}>
                    <button onClick={() => ask(example)}>{example}</button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {turns.map((turn) => (
            <div
              key={turn.id}
              className={`turn ${turn.id === activeId ? "active" : ""}`}
              onClick={() => setActiveId(turn.id)}
            >
              <p className="question">{turn.question}</p>
              <div className="answer">
                {turn.status === "loading" ? (
                  <span className="thinking">{turn.mode === "visual" ? "Searching page images…" : turn.mode === "text" ? "Searching passages…" : "Searching passages and page images…"}</span>
                ) : turn.status === "error" ? (
                  <span className="answer-error">{turn.answer}</span>
                ) : (
                  <>
                    {turn.answer}
                    {turn.status === "streaming" && <span className="caret" />}
                  </>
                )}
              </div>
            </div>
          ))}
        </div>

        <form
          className="composer"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            ask(input);
          }}
        >
          <fieldset className="mode-picker">
            <legend>Search in</legend>
            {(["combined", "visual", "text"] as const).map(option => (
              <label key={option}>
                <input type="radio" name="search-mode" checked={mode === option} onChange={() => setMode(option)} />
                <span>{option === "combined" ? "Text + visuals" : option === "visual" ? "Visuals" : "Text"}</span>
              </label>
            ))}
          </fieldset>
          <div className="question-entry">
            <input
              aria-label="Ask a question"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder={mode === "visual" ? "Describe a figure, diagram, or table…" : "Ask about a method, figure, or result…"}
              autoFocus
            />
            <button disabled={busy || !input.trim()} aria-label="Send">
              {busy ? "…" : "Ask"}
            </button>
          </div>
        </form>
      </section>

      {openHit && (
        <div
          className="viewer"
          role="dialog"
          aria-modal="true"
          aria-label={`${openHit.title}, page ${openHit.page}`}
          onClick={() => setOpenHit(null)}
        >
          <div className="viewer-panel" onClick={(event) => event.stopPropagation()}>
            <header>
              <span className="viewer-title">
                {openHit.title}, page {openHit.page}
              </span>
              <span className="viewer-actions">
                <a href={`/api/pdf/${openHit.docId}#page=${openHit.page}`} target="_blank" rel="noreferrer">
                  Open PDF
                </a>
                <button onClick={() => setOpenHit(null)}>Close</button>
              </span>
            </header>
            <div className="viewer-body">
              <PdfPage key={openHit.id} docId={openHit.docId} page={openHit.page} boxes={openHit.boxes} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
