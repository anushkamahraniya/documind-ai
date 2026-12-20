import { FolderOpen, FolderPlus, MoreHorizontal, Pencil, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { Button, Card, EmptyState, ErrorState, Input, Label, Modal, PageHeader, Skeleton, Textarea } from "../components/ui";
import { useToast } from "../context/ToastContext";
import { api, errorMessage } from "../lib/api";
import { pluralize, timeAgo } from "../lib/format";
import { useApi } from "../lib/hooks";
import type { Collection } from "../lib/types";

const SUGGESTIONS = ["Research", "Finance", "Business", "Education", "Personal Documents"];

export function CollectionForm({ open, onClose, initial, onSaved }: {
  open: boolean; onClose: () => void; initial?: Collection | null; onSaved: (c: Collection) => void;
}) {
  const toast = useToast();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setName(initial?.name ?? "");
      setDescription(initial?.description ?? "");
      setError(null);
    }
  }, [open, initial]);

  const save = async () => {
    if (!name.trim()) return setError("Give the collection a name.");
    setBusy(true);
    try {
      const saved = initial
        ? await api.updateCollection(initial.id, { name: name.trim(), description })
        : await api.createCollection(name.trim(), description);
      toast(initial ? "Collection updated" : `Created ${saved.name}`);
      onSaved(saved);
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={initial ? "Edit collection" : "New collection"}
      description="Group related documents and ask questions within them."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button loading={busy} onClick={save}>{initial ? "Save" : "Create collection"}</Button>
        </>
      }
    >
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save(); }}>
        {error && <p className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>}
        <div>
          <Label htmlFor="cname">Name</Label>
          <Input id="cname" autoFocus maxLength={100} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Research Papers" />
          {!initial && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {SUGGESTIONS.map((s) => (
                <button type="button" key={s} onClick={() => setName(s)} className="rounded-full border border-slate-200 px-2.5 py-0.5 text-xs text-ink-600 hover:border-slate-300 hover:bg-slate-50">
                  {s}
                </button>
              ))}
            </div>
          )}
        </div>
        <div>
          <Label htmlFor="cdesc">Description <span className="font-normal text-ink-400">(optional)</span></Label>
          <Textarea id="cdesc" rows={2} maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
        </div>
      </form>
    </Modal>
  );
}

function CardMenu({ onEdit, onDelete }: { onEdit: () => void; onDelete: () => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);
  return (
    <div className="relative" ref={ref}>
      <button onClick={(e) => { e.preventDefault(); setOpen(!open); }} className="rounded-md p-1.5 text-ink-400 hover:bg-slate-100 hover:text-ink-700" aria-label="Collection actions">
        <MoreHorizontal className="size-4" />
      </button>
      {open && (
        <div className="absolute right-0 z-20 mt-1 w-40 animate-fade-in overflow-hidden rounded-lg border border-slate-200 bg-white py-1 shadow-pop">
          <button className="flex w-full items-center gap-2 px-3 py-2 text-[13px] text-ink-700 hover:bg-slate-50" onClick={(e) => { e.preventDefault(); setOpen(false); onEdit(); }}>
            <Pencil className="size-3.5" /> Rename
          </button>
          <button className="flex w-full items-center gap-2 px-3 py-2 text-[13px] text-rose-600 hover:bg-slate-50" onClick={(e) => { e.preventDefault(); setOpen(false); onDelete(); }}>
            <Trash2 className="size-3.5" /> Delete
          </button>
        </div>
      )}
    </div>
  );
}

export function CollectionsPage() {
  const toast = useToast();
  const { data, error, loading, reload } = useApi(() => api.collections(), []);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Collection | null>(null);
  const [deleting, setDeleting] = useState<Collection | null>(null);
  const [busy, setBusy] = useState(false);

  const remove = async () => {
    if (!deleting) return;
    setBusy(true);
    try {
      await api.deleteCollection(deleting.id);
      toast(`Deleted ${deleting.name}`);
      setDeleting(null);
      reload(true);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Collections"
        description="Organise documents by topic and limit questions to the sources that matter."
        actions={<Button icon={<FolderPlus className="size-4" />} onClick={() => { setEditing(null); setFormOpen(true); }}>New collection</Button>}
      />

      {error ? (
        <ErrorState message={error} onRetry={() => reload()} />
      ) : loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-36 rounded-xl" />)}</div>
      ) : !data?.length ? (
        <Card>
          <EmptyState
            icon={<FolderOpen className="size-5" />}
            title="No collections yet"
            description="Create collections like Research, Finance or Personal Documents, then add documents to them."
            action={<Button icon={<FolderPlus className="size-4" />} onClick={() => setFormOpen(true)}>Create a collection</Button>}
          />
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {data.map((c) => (
            <Link key={c.id} to={`/app/collections/${c.id}`} className="group">
              <Card className="flex h-full flex-col p-5 transition duration-200 group-hover:-translate-y-0.5 group-hover:border-slate-300 group-hover:shadow-lift">
                <div className="flex items-start justify-between">
                  <div className="flex size-10 items-center justify-center rounded-lg bg-brand-50 text-brand-600 ring-1 ring-brand-100 ring-inset">
                    <FolderOpen className="size-5" />
                  </div>
                  <CardMenu onEdit={() => { setEditing(c); setFormOpen(true); }} onDelete={() => setDeleting(c)} />
                </div>
                <h3 className="mt-4 truncate text-[15px] font-semibold text-ink-900">{c.name}</h3>
                <p className="mt-1 line-clamp-2 min-h-10 text-sm text-ink-500">{c.description || "No description"}</p>
                <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-ink-500">
                  <span>{pluralize(c.document_count, "document")}{c.document_count !== c.indexed_count && ` · ${c.indexed_count} indexed`}</span>
                  <span>Updated {timeAgo(c.updated_at)}</span>
                </div>
              </Card>
            </Link>
          ))}
        </div>
      )}

      <CollectionForm open={formOpen} onClose={() => setFormOpen(false)} initial={editing} onSaved={() => reload(true)} />
      <Modal
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        title={`Delete "${deleting?.name ?? ""}"?`}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeleting(null)}>Cancel</Button>
            <Button variant="danger" loading={busy} onClick={remove}>Delete collection</Button>
          </>
        }
      >
        <p className="text-sm leading-6 text-ink-600">Only the collection is deleted. Its documents stay in your knowledge base.</p>
      </Modal>
    </div>
  );
}
