import { Eye, FileText, FolderPlus, MoreHorizontal, RefreshCw, Search, Trash2, Upload } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { DocumentPreview } from "../components/DocumentPreview";
import { FileIcon } from "../components/FileIcon";
import { StatusBadge } from "../components/StatusBadge";
import { UploadPanel } from "../components/UploadPanel";
import { Badge, Button, Card, EmptyState, ErrorState, Input, Modal, PageHeader, Select, Skeleton } from "../components/ui";
import { useToast } from "../context/ToastContext";
import { api, errorMessage } from "../lib/api";
import { formatBytes, isProcessing, timeAgo } from "../lib/format";
import { useApi, useInterval, useSystemStatus } from "../lib/hooks";
import type { Collection, DocumentItem } from "../lib/types";

function RowMenu({ onPreview, onCollect, onReindex, onDelete, canReindex }: {
  onPreview: () => void; onCollect: () => void; onReindex: () => void; onDelete: () => void; canReindex: boolean;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  const item = "flex w-full items-center gap-2 px-3 py-2 text-left text-[13px] text-ink-700 hover:bg-slate-50 disabled:text-ink-300";
  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen(!open)} className="rounded-md p-1.5 text-ink-400 hover:bg-slate-100 hover:text-ink-700" aria-label="Actions">
        <MoreHorizontal className="size-4" />
      </button>
      {open && (
        <div className="absolute right-0 z-20 mt-1 w-48 animate-fade-in overflow-hidden rounded-lg border border-slate-200 bg-white py-1 shadow-pop">
          <button className={item} onClick={() => { setOpen(false); onPreview(); }}><Eye className="size-3.5" /> Preview</button>
          <button className={item} onClick={() => { setOpen(false); onCollect(); }}><FolderPlus className="size-3.5" /> Add to collection</button>
          <button className={item} disabled={!canReindex} onClick={() => { setOpen(false); onReindex(); }}><RefreshCw className="size-3.5" /> Re-index</button>
          <div className="my-1 border-t border-slate-100" />
          <button className={`${item} text-rose-600`} onClick={() => { setOpen(false); onDelete(); }}><Trash2 className="size-3.5" /> Delete</button>
        </div>
      )}
    </div>
  );
}

export function DocumentsPage() {
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [fileType, setFileType] = useState("");
  const [collectionFilter, setCollectionFilter] = useState("");
  const [showUpload, setShowUpload] = useState(params.get("upload") === "1");
  const [preview, setPreview] = useState<DocumentItem | null>(null);
  const [toDelete, setToDelete] = useState<DocumentItem | null>(null);
  const [toCollect, setToCollect] = useState<DocumentItem | null>(null);
  const [busy, setBusy] = useState(false);
  const system = useSystemStatus();

  const docs = useApi(() => api.documents({ q, status, file_type: fileType, collection_id: collectionFilter ? Number(collectionFilter) : null }), [q, status, fileType, collectionFilter]);
  const collections = useApi<Collection[]>(() => api.collections(), []);
  const anyProcessing = useMemo(() => docs.data?.some((d) => isProcessing(d.status)) ?? false, [docs.data]);
  useInterval(() => docs.reload(true), 2000, anyProcessing);

  // Keep the open preview in sync with polling updates.
  useEffect(() => {
    if (preview && docs.data) {
      const fresh = docs.data.find((d) => d.id === preview.id);
      if (fresh && fresh.status !== preview.status) setPreview(fresh);
    }
  }, [docs.data, preview]);

  const remove = async () => {
    if (!toDelete) return;
    setBusy(true);
    try {
      await api.deleteDocument(toDelete.id);
      toast(`Deleted ${toDelete.filename} and its vectors`);
      setToDelete(null);
      docs.reload(true);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBusy(false);
    }
  };

  const reindex = async (d: DocumentItem) => {
    try {
      await api.reindex(d.id);
      toast(`Re-indexing ${d.filename}`, "info");
      docs.reload(true);
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  const filtersActive = q || status || fileType || collectionFilter;

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Documents"
        description="Your private knowledge base. Every file is parsed, chunked, embedded and indexed for search."
        actions={
          <Button icon={<Upload className="size-4" />} onClick={() => {
            setShowUpload(!showUpload);
            if (params.has("upload")) setParams({});
          }}>
            Upload
          </Button>
        }
      />

      {showUpload && (
        <Card className="mb-6 animate-slide-up p-5">
          <UploadPanel
            collections={collections.data ?? []}
            maxMb={system?.upload.max_upload_mb}
            onUploaded={() => {
              docs.reload(true);
              collections.reload(true);
            }}
          />
        </Card>
      )}

      <div className="mb-4 flex flex-col gap-2 sm:flex-row">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-400" />
          <Input placeholder="Search by file name…" value={q} onChange={(e) => setQ(e.target.value)} className="pl-9" />
        </div>
        <div className="grid grid-cols-3 gap-2 sm:flex">
          <Select value={status} onChange={(e) => setStatus(e.target.value)} className="sm:w-36" aria-label="Status">
            <option value="">All statuses</option>
            <option value="indexed">Ready</option>
            <option value="processing">Processing</option>
            <option value="failed">Failed</option>
          </Select>
          <Select value={fileType} onChange={(e) => setFileType(e.target.value)} className="sm:w-32" aria-label="File type">
            <option value="">All types</option>
            <option value="pdf">PDF</option>
            <option value="docx">DOCX</option>
            <option value="txt">TXT</option>
            <option value="md">Markdown</option>
          </Select>
          <Select value={collectionFilter} onChange={(e) => setCollectionFilter(e.target.value)} className="sm:w-44" aria-label="Collection">
            <option value="">All collections</option>
            {collections.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </div>
      </div>

      <Card>
        {docs.error ? (
          <div className="p-5"><ErrorState message={docs.error} onRetry={docs.reload} /></div>
        ) : docs.loading && !docs.data ? (
          <div className="space-y-3 p-5">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-12" />)}</div>
        ) : !docs.data?.length ? (
          filtersActive ? (
            <EmptyState icon={<Search className="size-5" />} title="No matching documents" description="Try a different search or clear the filters." />
          ) : (
            <EmptyState
              icon={<FileText className="size-5" />}
              title="Your knowledge base is empty"
              description="Upload PDFs, Word documents, text or Markdown files. They're processed in the background and become searchable within seconds."
              action={<Button icon={<Upload className="size-4" />} onClick={() => setShowUpload(true)}>Upload documents</Button>}
            />
          )
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-xs text-ink-500">
                  <th className="px-5 py-3 font-medium">Name</th>
                  <th className="hidden px-3 py-3 font-medium md:table-cell">Collections</th>
                  <th className="hidden px-3 py-3 font-medium sm:table-cell">Details</th>
                  <th className="px-3 py-3 font-medium">Status</th>
                  <th className="hidden px-3 py-3 font-medium lg:table-cell">Uploaded</th>
                  <th className="w-12 px-3 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {docs.data.map((d) => (
                  <tr key={d.id} className="group transition-colors hover:bg-slate-50/70">
                    <td className="px-5 py-3">
                      <button onClick={() => setPreview(d)} className="flex max-w-[280px] items-center gap-3 text-left">
                        <FileIcon type={d.file_type} size="sm" />
                        <span className="truncate font-medium text-ink-900 group-hover:text-brand-700">{d.filename}</span>
                        {d.version > 1 && <Badge>v{d.version}</Badge>}
                      </button>
                    </td>
                    <td className="hidden px-3 py-3 md:table-cell">
                      <div className="flex flex-wrap gap-1">
                        {d.collections.length ? d.collections.map((c) => <Badge key={c.id}>{c.name}</Badge>) : <span className="text-xs text-ink-400">None</span>}
                      </div>
                    </td>
                    <td className="hidden px-3 py-3 text-xs whitespace-nowrap text-ink-500 sm:table-cell">
                      {formatBytes(d.size_bytes)}
                      {d.num_pages ? ` · ${d.num_pages} pages` : ""}
                    </td>
                    <td className="px-3 py-3"><StatusBadge status={d.status} error={d.error} /></td>
                    <td className="hidden px-3 py-3 text-xs whitespace-nowrap text-ink-500 lg:table-cell">{timeAgo(d.created_at)}</td>
                    <td className="px-3 py-3">
                      <RowMenu
                        onPreview={() => setPreview(d)}
                        onCollect={() => setToCollect(d)}
                        onReindex={() => reindex(d)}
                        onDelete={() => setToDelete(d)}
                        canReindex={!isProcessing(d.status)}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {preview && <DocumentPreview doc={preview} onClose={() => setPreview(null)} />}

      <Modal
        open={toDelete !== null}
        onClose={() => setToDelete(null)}
        title="Delete document?"
        description={toDelete?.filename}
        footer={
          <>
            <Button variant="secondary" onClick={() => setToDelete(null)}>Cancel</Button>
            <Button variant="danger" loading={busy} onClick={remove}>Delete permanently</Button>
          </>
        }
      >
        <p className="text-sm leading-6 text-ink-600">
          The file, its extracted passages and its vectors are removed permanently. Answers will no longer be able to use it.
        </p>
      </Modal>

      <CollectModal
        doc={toCollect}
        collections={collections.data ?? []}
        onClose={() => setToCollect(null)}
        onDone={() => {
          docs.reload(true);
          collections.reload(true);
        }}
      />
    </div>
  );
}

function CollectModal({ doc, collections, onClose, onDone }: {
  doc: DocumentItem | null; collections: Collection[]; onClose: () => void; onDone: () => void;
}) {
  const toast = useToast();
  const [busyId, setBusyId] = useState<number | null>(null);
  const [newName, setNewName] = useState("");
  const member = new Set(doc?.collections.map((c) => c.id));

  const toggle = async (c: Collection) => {
    if (!doc) return;
    setBusyId(c.id);
    try {
      if (member.has(c.id)) await api.removeFromCollection(c.id, doc.id);
      else await api.addToCollection(c.id, [doc.id]);
      onDone();
      onClose();
      toast(member.has(c.id) ? `Removed from ${c.name}` : `Added to ${c.name}`);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBusyId(null);
    }
  };

  const createAndAdd = async () => {
    if (!doc || !newName.trim()) return;
    try {
      const c = await api.createCollection(newName.trim());
      await api.addToCollection(c.id, [doc.id]);
      setNewName("");
      onDone();
      onClose();
      toast(`Created ${c.name} and added the document`);
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  return (
    <Modal open={doc !== null} onClose={onClose} title="Collections" description={doc?.filename}>
      <ul className="space-y-1.5">
        {collections.map((c) => (
          <li key={c.id}>
            <button
              onClick={() => toggle(c)}
              disabled={busyId !== null}
              className="flex w-full items-center justify-between rounded-lg border border-slate-200 px-3 py-2.5 text-left text-sm transition hover:bg-slate-50"
            >
              <span className="font-medium text-ink-800">{c.name}</span>
              {member.has(c.id) ? <Badge tone="brand">In collection · remove</Badge> : <span className="text-xs text-ink-500">Add</span>}
            </button>
          </li>
        ))}
      </ul>
      <div className="mt-4 flex gap-2">
        <Input placeholder="New collection name" value={newName} onChange={(e) => setNewName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && createAndAdd()} />
        <Button variant="secondary" onClick={createAndAdd} disabled={!newName.trim()}>Create</Button>
      </div>
    </Modal>
  );
}
