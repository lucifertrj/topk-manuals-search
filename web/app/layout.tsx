import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Topk manuals search",
  description: "Search scanned manuals and datasheets with TopK semantic, keyword, and visual retrieval.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
