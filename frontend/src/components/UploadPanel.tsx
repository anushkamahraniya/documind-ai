import { CheckCircle2, CloudUpload, CopyCheck, Loader2, XCircle } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { api, errorMessage } from "../lib/api";
import { formatBytes } from "../lib/format";
import type { Collection } from "../lib/types";
import { Select, cn } from "./ui";

const ACCEPT = [".pdf", ".docx", ".txt", ".md", ".markdown"];

interface UploadItem {
  key: string;
  name: string;
  size: number;
  progress: number;
  state: "uploading" | "done" | "duplicate" | "error";
  message?: string;
}

export function UploadPanel({ collections, maxMb = 25, defaultCollectionId = null, onUploaded }: {
  collections: Collection[];
  maxMb?: number;
  defaultCollectionId?: number | null;
  onUploaded: () => void;
}) {
  const [items, setItems] = useState<UploadItem[]>([]);
  const [dragging, setDragging] = useState(false);
  const [collectionId, setCollectionId] = useState<number | null>(defaultCollectionId);
  const input = useRef<HTMLInputElement>(null);

  const update = (key: string, patch: Partial<UploadItem>) =>
    setItems((list) => list.map((i) => (i.key === key ? { ...i, ...patch } : i)));

  const handleFiles = async (files: FileList | File[]) => {
    const list = Array.from(files);
    for (const file of list) {
      const key = `${file.name}-${file.size}-${Date.now()}-${Math.random()}`;
      const ext = "." + (file.name.split(".").pop() ?? "").toLowerCase();
      // Quick checks here for instant feedback. The server checks again.
      if (!ACCEPT.includes(ext)) {
        setItems((l) => [{ key, name: file.name, size: file.size, progress: 0, state: "error", message: "Unsupported file type" }, ...l]);
        continue;
      }
      if (file.size > maxMb * 1024 * 1024) {
        setItems((l) => [{ key, name: file.name, size: file.size, progress: 0, state: "error", message: `Larger than ${maxMb} MB` }, ...l]);
        continue;
      }
      setItems((l) => [{ key, name: file.name, size: file.size, progress: 0, state: "uploading" }, ...l]);
      try {
        const res = await api.upload(file, collectionId, (p) => update(key, { progress: p }));
        update(key, {
          progress: 1,
          state: res.outcome === "duplicate" ? "duplicate" : "done",
          message: res.outcome === "duplicate" ? `Already uploaded as ${res.document.filename}` : res.outcome === "updated" ? `Updated to version ${res.document.version}` : "Uploaded · processing",
        });
        onUploaded();
      } catch (err) {
        update(key, { state: "error", message: errorMessage(err) });
      }
    }
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files.length) handleFiles(e.dataTransfer.files);
  };

  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        onClick={() => input.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
        role="button"
        tabIndex={0}
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors",
          dragging ? "border-brand-400 bg-brand-50/60" : "border-slate-200 bg-slate-50/50 hover:border-slate-300 hover:bg-slate-50",
        )}
      >
        <div className="flex size-11 items-center justify-center rounded-xl bg-white text-brand-600 shadow-card ring-1 ring-slate-200">
          <CloudUpload className="size-5" />
        </div>
        <p className="mt-3 text-sm font-medium text-ink-900">
          Drop files here or <span className="text-brand-600">browse</span>
        </p>
        <p className="mt-1 text-xs text-ink-500">PDF, DOCX, TXT or Markdown · up to {maxMb} MB each</p>
        <input
          ref={input}
          type="file"
          multiple
          accept={ACCEPT.join(",")}
          className="hidden"
          onChange={(e) => {
            if (e.target.files) handleFiles(e.target.files);
            e.target.value = "";
          }}
        />
      </div>

      {collections.length > 0 && (
        <div className="mt-3 flex items-center gap-2 text-sm text-ink-600">
          <span className="shrink-0">Add to collection</span>
          <Select
            value={collectionId ?? ""}
            onChange={(e) => setCollectionId(e.target.value ? Number(e.target.value) : null)}
            className="h-8 max-w-56 text-[13px]"
          >
            <option value="">None</option>
            {collections.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </Select>
        </div>
      )}

      {items.length > 0 && (
        <ul className="mt-4 space-y-2">
          {items.map((i) => (
            <li key={i.key} className="rounded-lg border border-slate-200 bg-white px-3 py-2.5">
              <div className="flex items-center gap-3">
                {i.state === "uploading" && <Loader2 className="size-4 shrink-0 animate-spin text-brand-600" />}
                {i.state === "done" && <CheckCircle2 className="size-4 shrink-0 text-emerald-600" />}
                {i.state === "duplicate" && <CopyCheck className="size-4 shrink-0 text-amber-600" />}
                {i.state === "error" && <XCircle className="size-4 shrink-0 text-rose-600" />}
                <span className="min-w-0 flex-1 truncate text-[13px] font-medium text-ink-800">{i.name}</span>
                <span className="text-xs text-ink-400">{formatBytes(i.size)}</span>
              </div>
              {i.state === "uploading" ? (
                <div className="mt-2 h-1 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-brand-500 transition-all" style={{ width: `${Math.round(i.progress * 100)}%` }} />
                </div>
              ) : (
                i.message && <p className={cn("mt-1 pl-7 text-xs", i.state === "error" ? "text-rose-600" : "text-ink-500")}>{i.message}</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
