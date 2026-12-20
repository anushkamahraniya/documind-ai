import { ChevronDown, Quote } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Citation } from "../lib/types";
import { FileIcon } from "./FileIcon";
import { Badge, cn } from "./ui";

function fileType(name: string) {
  return name.split(".").pop()?.toLowerCase() ?? "txt";
}

/** One passage with its location and (expandable) full text. */
export function EvidenceCard({ c, highlighted, defaultOpen }: {
  c: Citation; highlighted?: boolean; defaultOpen?: boolean; /** Shown outside an answer (search results). */ standalone?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen ?? false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (highlighted) {
      setOpen(true);
      ref.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [highlighted]);

  return (
    <div
      ref={ref}
      className={cn(
        "rounded-lg border bg-white transition-colors",
        highlighted ? "border-brand-300 ring-2 ring-brand-100" : "border-slate-200",
      )}
    >
      <button type="button" onClick={() => setOpen(!open)} className="flex w-full items-center gap-3 px-3 py-2.5 text-left">
        <span className={cn("flex size-5.5 shrink-0 items-center justify-center rounded-md text-[11px] font-semibold",
          c.cited ? "bg-brand-600 text-white" : "bg-slate-100 text-ink-500")}>
          {c.n}
        </span>
        <FileIcon type={fileType(c.filename)} size="sm" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
            <span className="truncate text-[13px] font-medium text-ink-900">{c.filename}</span>
            {c.page_label && <Badge>{c.page_label}</Badge>}
            {c.section && <span className="truncate text-xs text-ink-500">§ {c.section}</span>}
          </div>
          {!open && <p className="mt-0.5 truncate text-xs text-ink-500">{c.text}</p>}
        </div>
        <ChevronDown className={cn("size-4 shrink-0 text-ink-400 transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="animate-fade-in border-t border-slate-100 px-3 pt-2.5 pb-3">
          <div className="flex gap-2 rounded-md bg-slate-50 p-3 text-[13px] leading-6 text-ink-700">
            <Quote className="mt-1 size-3.5 shrink-0 text-ink-400" />
            <p className="whitespace-pre-line">{c.text}</p>
          </div>
        </div>
      )}
    </div>
  );
}

export function EvidenceList({ citations, highlight, title = "Sources" }: { citations: Citation[]; highlight?: number | null; title?: string }) {
  const [expanded, setExpanded] = useState(false);
  if (!citations.length) return null;
  const cited = citations.filter((c) => c.cited);
  const visible = expanded || highlight ? citations : (cited.length ? cited : citations).slice(0, 3);

  return (
    <div className="mt-4">
      <div className="mb-2 flex items-center justify-between">
        <p className="text-xs font-medium text-ink-500">{title}</p>
        {citations.length > visible.length && (
          <button className="text-xs font-medium text-brand-600 hover:text-brand-700" onClick={() => setExpanded(true)}>
            Show all
          </button>
        )}
      </div>
      <div className="space-y-1.5">
        {visible.map((c) => (
          <EvidenceCard key={c.chunk_id + c.n} c={c} highlighted={highlight === c.n} />
        ))}
      </div>
    </div>
  );
}
