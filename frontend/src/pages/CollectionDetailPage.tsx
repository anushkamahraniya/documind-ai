import { ArrowLeft, FilePlus2, FolderOpen, MessageSquare, Pencil, Search, X } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { FileIcon } from "../components/FileIcon";
import { StatusBadge } from "../components/StatusBadge";
import { Button, ButtonLink, Card, EmptyState, ErrorState, Input, Modal, Skeleton, cn } from "../components/ui";
import { useToast } from "../context/ToastContext";
import { api, errorMessage } from "../lib/api";
import { formatBytes, isProcessing, pluralize, timeAgo } from "../lib/format";
import { useApi, useInterval } from "../lib/hooks";
import type { DocumentItem } from "../lib/types";
import { CollectionForm } from "./CollectionsPage";

function AddDocumentsModal({ open, onClose, collectionId, existing, onAdded }: {
  open: boolean; onClose: () => void; collectionId: number; existing: Set<string>; onAdded: () => void;
}) {
  const toast = useToast();
  const { data, loading } = useApi(() => (open ? api.documents() : Promise.resolve([] as DocumentItem[])), [open]);
  const [selected, setSelected] = useState<string[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const candidates = (data ?? []).filter((d) => !existing.has(d.id) && d.filename.toLowerCase().includes(q.toLowerCase()));

  const add = async () => {
    setBusy(true);
    try {
      await api.addToCollection(collectionId, selected);
      toast(`Added ${pluralize(selected.length, "document")}`);
      setSelected([]);
      onAdded();
      onClose();
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Add documents"
      description="Choose documents from your library. A document can belong to several collections."
      wide
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button disabled={!selected.length} loading={busy} onClick={add}>
            Add {selected.length ? pluralize(selected.length, "document") : ""}
          </Button>
        </>
      }
    >
      <Input placeholder="Filter by name…" value={q} onChange={(e) => setQ(e.target.value)} className="mb-3" />
      {loading ? (
        <Skeleton className="h-32" />
      ) : candidates.length === 0 ? (
        <p className="py-8 text-center text-sm text-ink-500">
          {data?.length ? "Every document is already in this collection." : "You haven't uploaded any documents yet."}
        </p>
      ) : (
        <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
          {candidates.map((d) => {
            const checked = selected.includes(d.id);
            return (
              <label key={d.id} className="flex cursor-pointer items-center gap-3 px-3 py-2.5 hover:bg-slate-50">
                <input
                  type="checkbox"
                  className="size-4 accent-brand-600"
                  checked={checked}
                  onChange={() => setSelected(checked ? selected.filter((x) => x !== d.id) : [...selected, d.id])}
                />
                <FileIcon type={d.file_type} size="sm" />
                <span className="min-w-0 flex-1 truncate text-sm text-ink-800">{d.filename}</span>
                <StatusBadge status={d.status} />
              </label>
            );
          })}
        </div>
      )}
    </Modal>
  );
}

export function CollectionDetailPage() {
  const { id } = useParams();
  const collectionId = Number(id);
  const toast = useToast();
  const { data, error, loading, reload } = useApi(() => api.collection(collectionId), [collectionId]);
  const [q, setQ] = useState("");
  const [addOpen, setAddOpen] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);

  const processing = data?.documents.some((d) => isProcessing(d.status)) ?? false;
  useInterval(() => reload(true), 2500, processing);

  const docs = useMemo(
    () => (data?.documents ?? []).filter((d) => d.filename.toLowerCase().includes(q.toLowerCase()) || (d.title ?? "").toLowerCase().includes(q.toLowerCase())),
    [data, q],
  );
  const existing = useMemo(() => new Set((data?.documents ?? []).map((d) => d.id)), [data]);

  const remove = async (doc: DocumentItem) => {
    setRemoving(doc.id);
    try {
      await api.removeFromCollection(collectionId, doc.id);
      toast(`Removed ${doc.filename} from the collection`);
      reload(true);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setRemoving(null);
    }
  };

  if (error) {
    return (
      <div className="animate-fade-in">
        <BackLink />
        <ErrorState message={error} onRetry={() => reload()} />
      </div>
    );
  }
  if (loading || !data) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-60" />
        <Skeleton className="h-64 rounded-xl" />
      </div>
    );
  }

  return (
    <div className="animate-fade-in">
      <BackLink />
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600 ring-1 ring-brand-100 ring-inset">
            <FolderOpen className="size-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-semibold tracking-tight text-ink-900">{data.name}</h1>
              <button onClick={() => setEditOpen(true)} className="rounded-md p-1 text-ink-400 hover:bg-slate-100 hover:text-ink-700" aria-label="Edit collection">
                <Pencil className="size-3.5" />
              </button>
            </div>
            <p className="mt-0.5 text-sm text-ink-500">
              {data.description || "No description"} · {pluralize(data.document_count, "document")}, {data.indexed_count} indexed
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" icon={<FilePlus2 className="size-4" />} onClick={() => setAddOpen(true)}>Add documents</Button>
          {data.indexed_count > 0 ? (
            <ButtonLink to={`/app/chat?collection=${data.id}`} icon={<MessageSquare className="size-4" />}>Chat with this collection</ButtonLink>
          ) : (
            <Button disabled icon={<MessageSquare className="size-4" />}>Chat with this collection</Button>
          )}
        </div>
      </div>

      <Card>
        <div className="flex items-center gap-2 border-b border-slate-100 p-3">
          <div className="relative flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-400" />
            <Input placeholder="Search in this collection…" value={q} onChange={(e) => setQ(e.target.value)} className="pl-9" />
          </div>
        </div>
        {data.documents.length === 0 ? (
          <EmptyState
            icon={<FolderOpen className="size-5" />}
            title="This collection is empty"
            description="Add documents from your library, or upload new ones and pick this collection."
            action={<Button icon={<FilePlus2 className="size-4" />} onClick={() => setAddOpen(true)}>Add documents</Button>}
          />
        ) : docs.length === 0 ? (
          <p className="py-12 text-center text-sm text-ink-500">No documents match "{q}".</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {docs.map((d) => (
              <li key={d.id} className="flex items-center gap-3 px-4 py-3">
                <FileIcon type={d.file_type} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-ink-900">{d.filename}</p>
                  <p className="truncate text-xs text-ink-500">
                    {formatBytes(d.size_bytes)}
                    {d.num_pages ? ` · ${pluralize(d.num_pages, "page")}` : ""}
 · added {timeAgo(d.created_at)}
                  </p>
                </div>
                <StatusBadge status={d.status} error={d.error} />
                {d.status === "indexed" && (
                  <Link to={`/app/chat?doc=${d.id}`} className="hidden rounded-md px-2 py-1 text-xs font-medium text-brand-600 hover:bg-brand-50 sm:block">
                    Ask
                  </Link>
                )}
                <button
                  onClick={() => remove(d)}
                  disabled={removing === d.id}
                  className={cn("rounded-md p-1.5 text-ink-400 hover:bg-slate-100 hover:text-rose-600", removing === d.id && "opacity-50")}
                  aria-label={`Remove ${d.filename} from collection`}
                  title="Remove from collection"
                >
                  <X className="size-4" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <AddDocumentsModal open={addOpen} onClose={() => setAddOpen(false)} collectionId={data.id} existing={existing} onAdded={() => reload(true)} />
      <CollectionForm open={editOpen} onClose={() => setEditOpen(false)} initial={data} onSaved={() => reload(true)} />
    </div>
  );
}

function BackLink() {
  return (
    <Link to="/app/collections" className="mb-4 inline-flex items-center gap-1.5 text-sm text-ink-500 hover:text-ink-800">
      <ArrowLeft className="size-4" /> Collections
    </Link>
  );
}
