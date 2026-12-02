"use client";

import React, { useEffect, useId, useState } from "react";
import { Check, Code2, Copy, Eye, AlertTriangle, Info, Lightbulb, ShieldAlert } from "lucide-react";

type MermaidApi = {
  initialize: (config: Record<string, unknown>) => void;
  render: (id: string, text: string) => Promise<{ svg: string }>;
};

let mermaidLoaderPromise: Promise<MermaidApi> | null = null;

function loadMermaid(): Promise<MermaidApi> {
  if (typeof window === "undefined") {
    return Promise.reject(new Error("Mermaid is browser-only"));
  }
  const win = window as unknown as { __ciamMermaid?: MermaidApi };
  if (win.__ciamMermaid) {
    return Promise.resolve(win.__ciamMermaid);
  }
  if (!mermaidLoaderPromise) {
    mermaidLoaderPromise = new Promise<MermaidApi>((resolve, reject) => {
      const dynamicImport = new Function("u", "return import(u)") as (u: string) => Promise<{ default: MermaidApi }>;
      dynamicImport("https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs")
        .then((mod) => {
          const m = mod.default;
          m.initialize({
            startOnLoad: false,
            theme: "default",
            securityLevel: "strict",
            fontFamily: "ui-sans-serif, system-ui, -apple-system, sans-serif",
          });
          win.__ciamMermaid = m;
          resolve(m);
        })
        .catch((err) => {
          mermaidLoaderPromise = null;
          reject(err);
        });
    });
  }
  return mermaidLoaderPromise;
}

function MermaidDiagramBlock({ code }: { code: string }) {
  const rawId = useId();
  const safeId = `mermaid-${rawId.replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [svg, setSvg] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [showSource, setShowSource] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let active = true;
    setSvg(null);
    setFailed(false);
    loadMermaid()
      .then((m) => m.render(`${safeId}-${Date.now()}`, code))
      .then((res) => {
        if (active) setSvg(res.svg);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
    };
  }, [code, safeId]);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {}
  };

  return (
    <div className="my-4 rounded-xl border border-slate-200 bg-slate-50/70 overflow-hidden shadow-2xs">
      <div className="px-3.5 py-2 bg-slate-100 border-b border-slate-200 flex items-center justify-between gap-2">
        <span className="text-[11px] font-bold text-slate-700 uppercase tracking-wide flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-indigo-500" />
          Mermaid Architecture / Flow Diagram
        </span>
        <div className="flex items-center gap-1.5 print:hidden">
          <button
            type="button"
            onClick={() => setShowSource((prev) => !prev)}
            className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-white border border-slate-300 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            {showSource ? <Eye className="w-3 h-3" /> : <Code2 className="w-3 h-3" />}
            <span>{showSource ? "ดูแผนภาพ" : "ดูโค้ด Mermaid"}</span>
          </button>
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-white border border-slate-300 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            {copied ? <Check className="w-3 h-3 text-emerald-600" /> : <Copy className="w-3 h-3" />}
            <span>{copied ? "คัดลอกแล้ว" : "คัดลอก"}</span>
          </button>
        </div>
      </div>

      {!showSource && svg ? (
        <div
          className="p-4 bg-white overflow-x-auto flex justify-center [&_svg]:max-w-full [&_svg]:h-auto"
          dangerouslySetInnerHTML={{ __html: svg }}
        />
      ) : !showSource && !failed ? (
        <div className="p-6 text-center text-xs text-slate-500 bg-white">
          กำลังเรนเดอร์แผนภาพ Mermaid...
        </div>
      ) : (
        <div className="p-3.5 bg-slate-900 text-slate-100 overflow-x-auto">
          {failed && !showSource && (
            <div className="mb-2 text-[11px] text-amber-300 font-medium">
              ไม่สามารถโหลดตัวเรนเดอร์แผนภาพออนไลน์ได้ — แสดงโค้ด Mermaid ต้นฉบับแทน
            </div>
          )}
          <pre className="text-xs font-mono leading-relaxed whitespace-pre">{code}</pre>
        </div>
      )}
    </div>
  );
}

function CodeBlock({ lang, code }: { lang: string; code: string }) {
  const [copied, setCopied] = useState(false);
  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {}
  };

  return (
    <div className="my-3.5 rounded-xl border border-slate-800 bg-slate-950 overflow-hidden shadow-xs">
      <div className="px-3.5 py-1.5 bg-slate-900 border-b border-slate-800 flex items-center justify-between">
        <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
          {lang || "code"}
        </span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-[10px] font-semibold text-slate-200 cursor-pointer print:hidden"
        >
          {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
          <span>{copied ? "คัดลอกแล้ว" : "คัดลอก"}</span>
        </button>
      </div>
      <pre className="p-3.5 text-xs font-mono text-slate-100 overflow-x-auto leading-relaxed">
        <code>{code}</code>
      </pre>
    </div>
  );
}

function renderInlineMarkdown(text: string): React.ReactNode[] {
  const tokens: React.ReactNode[] = [];
  const pattern = /(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let keyIdx = 0;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      tokens.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith("`") && token.endsWith("`")) {
      tokens.push(
        <code
          key={`c-${keyIdx++}`}
          className="px-1.5 py-0.5 mx-0.5 rounded bg-slate-100 border border-slate-200/80 text-blue-800 font-mono text-[12px]"
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("**") && token.endsWith("**")) {
      tokens.push(
        <strong key={`b-${keyIdx++}`} className="font-bold text-slate-900">
          {renderInlineMarkdown(token.slice(2, -2))}
        </strong>
      );
    } else if (token.startsWith("[")) {
      const linkMatch = token.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
      if (linkMatch) {
        tokens.push(
          <a
            key={`a-${keyIdx++}`}
            href={linkMatch[2]}
            target="_blank"
            rel="noopener noreferrer"
            className="text-blue-600 hover:text-blue-800 underline font-medium"
          >
            {linkMatch[1]}
          </a>
        );
      } else {
        tokens.push(token);
      }
    }
    lastIndex = match.index + token.length;
  }
  if (lastIndex < text.length) {
    tokens.push(text.slice(lastIndex));
  }
  return tokens;
}

function splitTableRow(row: string): string[] {
  const trimmed = row.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

function isTableSeparator(line: string): boolean {
  const trimmed = line.trim();
  if (!trimmed.includes("|")) return false;
  return /^[\s|:\-]+$/.test(trimmed) && trimmed.includes("-");
}

export default function BlueprintMarkdownViewer({ content }: { content: string }) {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let blockKey = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    // Fenced code / Mermaid block
    if (trimmed.startsWith("```")) {
      const lang = trimmed.slice(3).trim().toLowerCase();
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i++;
      }
      i++; // consume closing ```
      const codeText = codeLines.join("\n");
      if (lang === "mermaid") {
        blocks.push(<MermaidDiagramBlock key={`m-${blockKey++}`} code={codeText} />);
      } else {
        blocks.push(<CodeBlock key={`cb-${blockKey++}`} lang={lang} code={codeText} />);
      }
      continue;
    }

    // Horizontal Rule
    if (/^(-{3,}|\*{3,})$/.test(trimmed)) {
      blocks.push(<hr key={`hr-${blockKey++}`} className="my-5 border-slate-200" />);
      i++;
      continue;
    }

    // Headings
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.*)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const text = headingMatch[2];
      if (level === 1) {
        blocks.push(
          <h1
            key={`h1-${blockKey++}`}
            className="text-xl sm:text-2xl font-black text-slate-900 tracking-tight pb-2 border-b border-slate-200 mb-3 mt-1"
          >
            {renderInlineMarkdown(text)}
          </h1>
        );
      } else if (level === 2) {
        blocks.push(
          <h2
            key={`h2-${blockKey++}`}
            className="text-base sm:text-lg font-extrabold text-slate-900 mt-6 mb-2.5 flex items-center gap-2"
          >
            <span className="w-1.5 h-5 rounded-full bg-blue-600 inline-block shrink-0" />
            <span>{renderInlineMarkdown(text)}</span>
          </h2>
        );
      } else if (level === 3) {
        blocks.push(
          <h3 key={`h3-${blockKey++}`} className="text-sm sm:text-base font-bold text-slate-800 mt-4 mb-2">
            {renderInlineMarkdown(text)}
          </h3>
        );
      } else {
        blocks.push(
          <h4 key={`h4-${blockKey++}`} className="text-xs sm:text-sm font-bold text-slate-700 mt-3 mb-1.5">
            {renderInlineMarkdown(text)}
          </h4>
        );
      }
      i++;
      continue;
    }

    // Blockquote / GitHub Alert
    if (trimmed.startsWith(">")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
        i++;
      }
      const first = quoteLines[0] || "";
      const alertMatch = first.match(/^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]$/i);
      if (alertMatch) {
        const kind = alertMatch[1].toUpperCase();
        const body = quoteLines.slice(1);
        const palette =
          kind === "WARNING" || kind === "CAUTION"
            ? {
                wrap: "bg-amber-50 border-amber-300 text-amber-950",
                icon: <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />,
              }
            : kind === "IMPORTANT"
            ? {
                wrap: "bg-rose-50 border-rose-300 text-rose-950",
                icon: <ShieldAlert className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />,
              }
            : kind === "TIP"
            ? {
                wrap: "bg-emerald-50 border-emerald-300 text-emerald-950",
                icon: <Lightbulb className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />,
              }
            : {
                wrap: "bg-blue-50 border-blue-300 text-blue-950",
                icon: <Info className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />,
              };
        blocks.push(
          <div key={`al-${blockKey++}`} className={`my-3 rounded-xl border p-3.5 flex items-start gap-2.5 text-xs ${palette.wrap}`}>
            {palette.icon}
            <div className="space-y-1 leading-relaxed">
              {body.map((b, idx) => (
                <div key={idx}>{renderInlineMarkdown(b)}</div>
              ))}
            </div>
          </div>
        );
      } else {
        blocks.push(
          <blockquote
            key={`bq-${blockKey++}`}
            className="my-3 pl-3.5 py-2 border-l-4 border-blue-500 bg-slate-50 rounded-r-lg text-xs text-slate-700 space-y-1 leading-relaxed"
          >
            {quoteLines.map((q, idx) => (
              <div key={idx}>{renderInlineMarkdown(q)}</div>
            ))}
          </blockquote>
        );
      }
      continue;
    }

    // Markdown Table
    if (trimmed.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const headers = splitTableRow(lines[i]);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().includes("|") && lines[i].trim() !== "") {
        rows.push(splitTableRow(lines[i]));
        i++;
      }
      blocks.push(
        <div key={`tbl-${blockKey++}`} className="my-3.5 overflow-x-auto rounded-xl border border-slate-200 shadow-2xs">
          <table className="min-w-full divide-y divide-slate-200 text-xs text-left">
            <thead className="bg-slate-100 text-slate-800">
              <tr>
                {headers.map((h, hIdx) => (
                  <th key={hIdx} className="px-3.5 py-2.5 font-extrabold whitespace-nowrap border-b border-slate-200">
                    {renderInlineMarkdown(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {rows.map((row, rIdx) => (
                <tr key={rIdx} className="hover:bg-slate-50/80 transition-colors">
                  {headers.map((_, cIdx) => (
                    <td key={cIdx} className="px-3.5 py-2 text-slate-700 align-top leading-relaxed">
                      {renderInlineMarkdown(row[cIdx] ?? "")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Unordered or Ordered List
    if (/^[-*]\s+/.test(trimmed) || /^\d+\.\s+/.test(trimmed)) {
      const isOrdered = /^\d+\.\s+/.test(trimmed);
      const items: { text: string; checked?: boolean }[] = [];
      while (i < lines.length) {
        const cur = lines[i].trim();
        if (isOrdered && /^\d+\.\s+/.test(cur)) {
          items.push({ text: cur.replace(/^\d+\.\s+/, "") });
          i++;
        } else if (!isOrdered && /^[-*]\s+/.test(cur)) {
          const body = cur.replace(/^[-*]\s+/, "");
          if (/^\[x\]\s+/i.test(body)) {
            items.push({ text: body.replace(/^\[x\]\s+/i, ""), checked: true });
          } else if (/^\[\s\]\s+/.test(body)) {
            items.push({ text: body.replace(/^\[\s\]\s+/, ""), checked: false });
          } else {
            items.push({ text: body });
          }
          i++;
        } else {
          break;
        }
      }
      if (isOrdered) {
        blocks.push(
          <ol key={`ol-${blockKey++}`} className="my-2.5 pl-5 list-decimal space-y-1.5 text-xs sm:text-[13px] text-slate-700 leading-relaxed">
            {items.map((item, idx) => (
              <li key={idx}>{renderInlineMarkdown(item.text)}</li>
            ))}
          </ol>
        );
      } else {
        blocks.push(
          <ul key={`ul-${blockKey++}`} className="my-2.5 pl-5 list-disc space-y-1.5 text-xs sm:text-[13px] text-slate-700 leading-relaxed">
            {items.map((item, idx) => (
              <li key={idx} className={item.checked !== undefined ? "list-none -ml-4 flex items-start gap-2" : ""}>
                {item.checked !== undefined && (
                  <input type="checkbox" checked={item.checked} readOnly className="mt-1 rounded border-slate-300 text-blue-600" />
                )}
                <span>{renderInlineMarkdown(item.text)}</span>
              </li>
            ))}
          </ul>
        );
      }
      continue;
    }

    // Paragraph
    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !lines[i].trim().startsWith("#") &&
      !lines[i].trim().startsWith("```") &&
      !lines[i].trim().startsWith(">") &&
      !/^(-{3,}|\*{3,})$/.test(lines[i].trim()) &&
      !/^[-*]\s+/.test(lines[i].trim()) &&
      !/^\d+\.\s+/.test(lines[i].trim())
    ) {
      paraLines.push(lines[i].trim());
      i++;
    }
    blocks.push(
      <p key={`p-${blockKey++}`} className="my-2 text-xs sm:text-[13px] text-slate-700 leading-relaxed">
        {renderInlineMarkdown(paraLines.join(" "))}
      </p>
    );
  }

  return <div className="space-y-1">{blocks}</div>;
}
