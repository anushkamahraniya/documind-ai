import { Check, Copy, FileSearch, Globe, Info, SearchX, XCircle } from "lucide-react";
import { useState, type ReactNode } from "react";
import type { AnswerMode, Citation } from "../lib/types";
import { AnswerMarkdown } from "./AnswerMarkdown";
import { EvidenceList } from "./EvidenceList";
import { Badge } from "./ui";

// Only unusual answers get a badge.
const MODE_BADGE: Record<string, ReactNode> = {
  general: (
    <Badge>
      <Globe className="size-3" /> General answer · not from your documents
    </Badge>
  ),
  extractive: (
    <Badge>
      <FileSearch className="size-3" /> Quotes from your documents
    </Badge>
  ),
  insufficient: (
    <Badge>
      <SearchX className="size-3" /> Not found in your documents
    </Badge>
  ),
  error: (
    <Badge tone="red">
      <XCircle className="size-3" /> Something went wrong
    </Badge>
  ),
};

export function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        // Copy without the [S1] markers, which mean nothing outside the app.
        await navigator.clipboard.writeText(text.replace(/\s?\[S\d+\]/g, ""));
        setCopied(true);
        setTimeout(() => setCopied(false), 1500);
      }}
      className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-xs text-ink-500 transition hover:bg-slate-100 hover:text-ink-800"
    >
      {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

export function AnswerView({ content, mode, citations, warnings = [] }: {
  content: string;
  mode: AnswerMode | string | null;
  citations: Citation[];
  warnings?: string[];
}) {
  const [highlight, setHighlight] = useState<number | null>(null);
  const citable = new Set(citations.map((c) => c.n));
  const isInsufficient = mode === "insufficient";
  const badge = mode ? MODE_BADGE[mode] : null;

  return (
    <div>
      {badge && <div className="mb-2 flex flex-wrap items-center gap-2">{badge}</div>}

      {isInsufficient ? (
        <p className="text-[15px] leading-7 text-ink-800">{content}</p>
      ) : (
        <AnswerMarkdown content={content} citable={citable} onCite={(n) => setHighlight(n)} />
      )}

      {warnings.length > 0 && (
        <div className="mt-3 space-y-1.5">
          {warnings.map((w) => (
            <div key={w} className="flex items-start gap-2 text-xs leading-5 text-ink-500">
              <Info className="mt-0.5 size-3.5 shrink-0" /> {w}
            </div>
          ))}
        </div>
      )}

      <EvidenceList citations={citations} highlight={highlight} title={isInsufficient ? "Closest passages I checked" : "Sources"} />

      {content && mode !== "insufficient" && mode !== "error" && (
        <div className="mt-2 -ml-1.5">
          <CopyButton text={content} />
        </div>
      )}
    </div>
  );
}
