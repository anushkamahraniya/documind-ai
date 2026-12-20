import { ExternalLink, MessageSquare, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { useToast } from "../context/ToastContext";
import { api, errorMessage } from "../lib/api";
import { formatBytes, formatDate, isProcessing } from "../lib/format";
import { useApi } from "../lib/hooks";
import type { DocumentItem } from "../lib/types";
import { FileIcon } from "./FileIcon";
import { StatusBadge } from "./StatusBadge";
import { Badge, Button, ButtonLink, ErrorState, Skeleton } from "./ui";

/** Side panel with a document's details and its text, chunked exactly as indexed. */
export function DocumentPreview({ doc, onClose }: { doc: DocumentItem; onClose: () => void }) {
  const toast = useToast();
  const { data: chunks, error, loading } = useApi(() => api.chunks(doc.id), [doc.id, doc.status]);
  const [opening, setOpening] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const openOriginal = async () => {
    setOpening(true);
    try {
      const url = await api.fileUrl(doc.id);
      window.open(url, "_blank", "noopener");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setOpening(false);
    }
  };

  const meta: [string, string][] = [
    ["Type", doc.file_type.toUpperCase()],
    ["Size", formatBytes(doc.size_bytes)],
    ["Pages", doc.num_pages ? String(doc.num_pages) : "n/a"],
    ["Words", doc.num_words.toLocaleString()],
    ["Version", String(doc.version)],
    ["Chunking", doc.chunk_strategy ?? "n/a"],
    ["Uploaded", formatDate(doc.created_at)],
  ];

  return (
    <div className="fixed inset-0 z-50" role="dialog" aria-modal="true" aria-label={`Preview ${doc.filename}`}>
      <div className="absolute inset-0 animate-fade-in bg-ink-950/25" onClick={onClose} />
      <aside className="absolute inset-y-0 right-0 flex w-full max-w-xl animate-slide-up flex-col bg-white shadow-pop">
        <div className="flex items-start gap-3 border-b border-slate-100 px-5 py-4">
          <FileIcon type={doc.file_type} />
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-[15px] font-semibold text-ink-900">{doc.filename}</h2>
            {doc.title && doc.title !== doc.filename && <p className="truncate text-xs text-ink-500">{doc.title}</p>}
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              <StatusBadge status={doc.status} error={doc.error} />
              {doc.collections.map((c) => <Badge key={c.id}>{c.name}</Badge>)}
            </div>
          </div>
          <button onClick={onClose} className="rounded-md p-1 text-ink-400 hover:bg-slate-100 hover:text-ink-700" aria-label="Close">
            <X className="size-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4 scrollbar-thin">
          {doc.error && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2.5 text-sm text-rose-700 ring-1 ring-rose-100">{doc.error}</div>}
          <dl className="grid grid-cols-2 gap-x-6 gap-y-2 rounded-lg border border-slate-200 p-4 text-sm sm:grid-cols-4">
            {meta.map(([k, v]) => (
              <div key={k}>
                <dt className="text-xs text-ink-400">{k}</dt>
                <dd className="font-medium text-ink-800">{v}</dd>
              </div>
            ))}
          </dl>

          <div className="mt-4 flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" icon={<ExternalLink className="size-3.5" />} loading={opening} onClick={openOriginal}>
              Open original
            </Button>
            {doc.status === "indexed" && (
              <ButtonLink to={`/app/chat?doc=${doc.id}`} size="sm" icon={<MessageSquare className="size-3.5" />}>
                Ask about this document
              </ButtonLink>
            )}
          </div>

          <h3 className="mt-6 mb-2 text-xs font-semibold tracking-wide text-ink-500 uppercase">Extracted passages (as indexed)</h3>
          {isProcessing(doc.status) ? (
            <p className="text-sm text-ink-500">The document is still being processed…</p>
          ) : error ? (
            <ErrorState message={error} />
          ) : loading ? (
            <div className="space-y-2">{Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-24" />)}</div>
          ) : chunks && chunks.length > 0 ? (
            <ol className="space-y-2">
              {chunks.map((c) => (
                <li key={c.id} className="rounded-lg border border-slate-200 p-3">
                  <div className="mb-1.5 flex flex-wrap items-center gap-1.5 text-[11px] text-ink-500">
                    <span className="font-semibold text-ink-700">#{c.chunk_index + 1}</span>
                    {c.page_start !== null && <Badge>{c.page_start === c.page_end ? `p. ${c.page_start}` : `pp. ${c.page_start}-${c.page_end}`}</Badge>}
                    {c.section && <span className="truncate">§ {c.section}</span>}
                    <span className="ml-auto">{c.n_words} words</span>
                  </div>
                  <p className="text-[13px] leading-6 whitespace-pre-line text-ink-700">{c.text}</p>
                </li>
              ))}
            </ol>
          ) : (
            <p className="text-sm text-ink-500">No passages.</p>
          )}
        </div>
        <div className="border-t border-slate-100 px-5 py-3 text-xs text-ink-400">
          <Link to="/about#processing" className="hover:text-ink-700">How are documents processed?</Link>
        </div>
      </aside>
    </div>
  );
}
