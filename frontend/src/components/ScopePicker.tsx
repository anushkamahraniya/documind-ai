import { Check, ChevronDown, FileText, FolderOpen, Library } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Collection, DocumentItem, Scope } from "../lib/types";
import { cn } from "./ui";

/**
 * Pick which collections or documents a question can use. Nothing picked means all
 * of them. The server re-checks ownership of every id.
 */
export function ScopePicker({ scope, onChange, collections, documents, align = "left", direction = "down" }: {
  scope: Scope;
  onChange: (scope: Scope) => void;
  collections: Collection[];
  documents: DocumentItem[];
  align?: "left" | "right";
  direction?: "up" | "down";
}) {
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<"collections" | "documents">("collections");
  const ref = useRef<HTMLDivElement>(null);
  const indexed = documents.filter((d) => d.status === "indexed");

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  const nC = scope.collection_ids.length;
  const nD = scope.document_ids.length;
  const parts: string[] = [];
  if (nC) parts.push(nC === 1 ? collections.find((c) => c.id === scope.collection_ids[0])?.name ?? "1 collection" : `${nC} collections`);
  if (nD) parts.push(nD === 1 ? documents.find((d) => d.id === scope.document_ids[0])?.filename ?? "1 document" : `${nD} documents`);
  const label = parts.length ? parts.join(" + ") : "All documents";

  const toggleCollection = (id: number) =>
    onChange({ ...scope, collection_ids: scope.collection_ids.includes(id) ? scope.collection_ids.filter((x) => x !== id) : [...scope.collection_ids, id] });
  const toggleDocument = (id: string) =>
    onChange({ ...scope, document_ids: scope.document_ids.includes(id) ? scope.document_ids.filter((x) => x !== id) : [...scope.document_ids, id] });

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className={cn(
          "inline-flex h-8 max-w-[260px] items-center gap-1.5 rounded-lg border px-2.5 text-[13px] transition",
          nC || nD ? "border-brand-200 bg-brand-50 text-brand-700" : "border-slate-200 bg-white text-ink-600 hover:bg-slate-50",
        )}
      >
        <Library className="size-3.5 shrink-0" />
        <span className="truncate">{label}</span>
        <ChevronDown className="size-3.5 shrink-0 opacity-60" />
      </button>

      {open && (
        <div
          className={cn(
            "absolute z-30 w-80 animate-fade-in overflow-hidden rounded-xl border border-slate-200 bg-white shadow-pop",
            align === "right" ? "right-0" : "left-0",
            direction === "up" ? "bottom-full mb-2" : "top-full mt-2",
          )}
        >
          <div className="flex border-b border-slate-100 p-1">
            {(["collections", "documents"] as const).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => setTab(t)}
                className={cn("flex-1 rounded-md py-1.5 text-xs font-medium capitalize", tab === t ? "bg-slate-100 text-ink-900" : "text-ink-500 hover:text-ink-800")}
              >
                {t}
              </button>
            ))}
          </div>
          <div className="max-h-64 overflow-y-auto p-1.5 scrollbar-thin">
            {tab === "collections" &&
              (collections.length ? (
                collections.map((c) => (
                  <Option key={c.id} checked={scope.collection_ids.includes(c.id)} onClick={() => toggleCollection(c.id)}
                    icon={<FolderOpen className="size-3.5" />} label={c.name} hint={`${c.indexed_count} indexed`} />
                ))
              ) : (
                <p className="px-3 py-6 text-center text-xs text-ink-500">No collections yet.</p>
              ))}
            {tab === "documents" &&
              (indexed.length ? (
                indexed.map((d) => (
                  <Option key={d.id} checked={scope.document_ids.includes(d.id)} onClick={() => toggleDocument(d.id)}
                    icon={<FileText className="size-3.5" />} label={d.filename} />
                ))
              ) : (
                <p className="px-3 py-6 text-center text-xs text-ink-500">No ready documents yet.</p>
              ))}
          </div>
          <div className="flex items-center justify-between border-t border-slate-100 px-3 py-2 text-xs">
            <span className="text-ink-500">{nC || nD ? "Only the selected documents are used" : "Using all your documents"}</span>
            <button type="button" className="font-medium text-brand-600 disabled:text-ink-300" disabled={!nC && !nD} onClick={() => onChange({ document_ids: [], collection_ids: [] })}>
              Clear
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function Option({ checked, onClick, icon, label, hint }: { checked: boolean; onClick: () => void; icon: ReactNode; label: string; hint?: string }) {
  return (
    <button type="button" onClick={onClick} className="flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-[13px] text-ink-700 hover:bg-slate-50">
      <span className={cn("flex size-4 shrink-0 items-center justify-center rounded border", checked ? "border-brand-600 bg-brand-600 text-white" : "border-slate-300")}>
        {checked && <Check className="size-3" />}
      </span>
      <span className="text-ink-400">{icon}</span>
      <span className="min-w-0 flex-1 truncate">{label}</span>
      {hint && <span className="text-[11px] text-ink-400">{hint}</span>}
    </button>
  );
}
