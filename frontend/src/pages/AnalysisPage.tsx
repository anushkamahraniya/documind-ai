import { AlignLeft, Columns2, FileText, ListChecks, Plus, Table2, X } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { AnswerView } from "../components/AnswerView";
import { FileIcon } from "../components/FileIcon";
import { Button, Card, EmptyState, Input, Label, PageHeader, Select, Spinner, cn } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { useApi } from "../lib/hooks";
import type { AnalysisResult, DocumentItem } from "../lib/types";

type Tab = "summary" | "key_points" | "compare" | "extract";

const TABS: { value: Tab; label: string; icon: typeof AlignLeft; description: string }[] = [
  { value: "summary", label: "Summary", icon: AlignLeft, description: "A structured summary of one document, with citations to its sections." },
  { value: "key_points", label: "Key points", icon: ListChecks, description: "The most important facts, decisions and numbers, one cited bullet each." },
  { value: "compare", label: "Compare", icon: Columns2, description: "Similarities and differences between 2–4 documents, optionally on one topic." },
  { value: "extract", label: "Extract", icon: Table2, description: "Pull named fields (dates, amounts, owners…) into a table, each linked to its source." },
];

const FIELD_PRESETS = ["Effective date", "Total amount", "Parties involved", "Deadlines", "Owner", "Key metric"];

function DocChecklist({ docs, selected, onChange, max }: { docs: DocumentItem[]; selected: string[]; onChange: (ids: string[]) => void; max: number }) {
  return (
    <div className="max-h-64 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200 scrollbar-thin">
      {docs.map((d) => {
        const checked = selected.includes(d.id);
        const disabled = !checked && selected.length >= max;
        return (
          <label key={d.id} className={cn("flex items-center gap-3 px-3 py-2", disabled ? "opacity-50" : "cursor-pointer hover:bg-slate-50")}>
            <input
              type="checkbox"
              className="size-4 accent-brand-600"
              checked={checked}
              disabled={disabled}
              onChange={() => onChange(checked ? selected.filter((x) => x !== d.id) : [...selected, d.id])}
            />
            <FileIcon type={d.file_type} size="sm" />
            <span className="min-w-0 flex-1 truncate text-sm text-ink-800">{d.filename}</span>
          </label>
        );
      })}
    </div>
  );
}

function ExtractTable({ result }: { result: AnalysisResult }) {
  if (!result.fields?.length) return null;
  return (
    <div className="mb-4 overflow-hidden rounded-lg border border-slate-200">
      <table className="w-full text-sm">
        <thead className="bg-slate-50 text-left text-xs text-ink-500">
          <tr>
            <th className="px-3 py-2 font-medium">Field</th>
            <th className="px-3 py-2 font-medium">Value</th>
            <th className="w-20 px-3 py-2 font-medium">Source</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {result.fields.map((row) => {
            const src = row.source ? result.citations.find((c) => c.n === row.source) : null;
            return (
              <tr key={row.field}>
                <td className="px-3 py-2.5 font-medium text-ink-800">{row.field}</td>
                <td className="px-3 py-2.5 text-ink-700">{row.value ?? <span className="text-ink-400 italic">Not found in the documents</span>}</td>
                <td className="px-3 py-2.5 text-xs text-ink-500" title={src ? `${src.filename} ${src.page_label ?? ""}` : undefined}>
                  {row.source ? `[S${row.source}]` : "–"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function AnalysisPage() {
  const [params] = useSearchParams();
  const { data: allDocs, loading } = useApi(() => api.documents({ status: "indexed" }), []);
  const docs = allDocs ?? [];
  const [tab, setTab] = useState<Tab>((params.get("tab") as Tab) || "summary");
  const [docId, setDocId] = useState<string>(params.get("doc") ?? "");
  const [selected, setSelected] = useState<string[]>([]);
  const [focus, setFocus] = useState("");
  const [fields, setFields] = useState<string[]>(["Effective date", "Total amount"]);
  const [fieldInput, setFieldInput] = useState("");
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const single = tab === "summary" || tab === "key_points";
  const chosenDoc = docId || docs[0]?.id || "";
  const canRun = single ? !!chosenDoc : tab === "compare" ? selected.length >= 2 : selected.length >= 1 && fields.length >= 1;

  const switchTab = (t: Tab) => {
    setTab(t);
    setResult(null);
    setError(null);
    if (t === "compare") setSelected((s) => s.slice(0, 4));
  };

  const run = async () => {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      if (tab === "summary" || tab === "key_points") setResult(await api.summarize(chosenDoc, tab));
      else if (tab === "compare") setResult(await api.compare(selected, focus.trim()));
      else setResult(await api.extract(selected, fields));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const addField = (f: string) => {
    const v = f.trim();
    if (v && !fields.includes(v) && fields.length < 12) setFields([...fields, v]);
    setFieldInput("");
  };

  const current = TABS.find((t) => t.value === tab)!;

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Analysis"
        description="Summaries, key points, comparisons and field extraction, all written from your documents with citations."
      />

      <div className="mb-5 flex gap-1 overflow-x-auto rounded-xl border border-slate-200 bg-white p-1 shadow-card">
        {TABS.map(({ value, label, icon: Icon }) => (
          <button
            key={value}
            onClick={() => switchTab(value)}
            className={cn(
              "flex flex-1 items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium whitespace-nowrap transition",
              tab === value ? "bg-brand-50 text-brand-700" : "text-ink-600 hover:bg-slate-50",
            )}
          >
            <Icon className="size-4" /> {label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="flex justify-center py-16"><Spinner /></div>
      ) : docs.length === 0 ? (
        <Card>
          <EmptyState
            icon={<FileText className="size-5" />}
            title="No ready documents"
            description="Upload documents and wait for them to finish indexing before running an analysis."
            action={<Link to="/app/documents?upload=1" className="text-sm font-semibold text-brand-600">Upload documents →</Link>}
          />
        </Card>
      ) : (
        <div className="grid gap-5 lg:grid-cols-[340px_minmax(0,1fr)]">
          <Card className="h-fit p-5">
            <p className="mb-4 text-sm text-ink-500">{current.description}</p>

            {single ? (
              <div>
                <Label htmlFor="doc">Document</Label>
                <Select id="doc" value={chosenDoc} onChange={(e) => setDocId(e.target.value)}>
                  {docs.map((d) => <option key={d.id} value={d.id}>{d.filename}</option>)}
                </Select>
              </div>
            ) : (
              <div>
                <Label>Documents <span className="font-normal text-ink-400">({selected.length}/{tab === "compare" ? 4 : 20})</span></Label>
                <DocChecklist docs={docs} selected={selected} onChange={setSelected} max={tab === "compare" ? 4 : 20} />
              </div>
            )}

            {tab === "compare" && (
              <div className="mt-4">
                <Label htmlFor="focus">Focus <span className="font-normal text-ink-400">(optional)</span></Label>
                <Input id="focus" maxLength={300} value={focus} onChange={(e) => setFocus(e.target.value)} placeholder="e.g. pricing, timelines, risks" />
              </div>
            )}

            {tab === "extract" && (
              <div className="mt-4">
                <Label htmlFor="field">Fields to extract</Label>
                <div className="mb-2 flex flex-wrap gap-1.5">
                  {fields.map((f) => (
                    <span key={f} className="inline-flex items-center gap-1 rounded-md bg-brand-50 py-0.5 pr-1 pl-2 text-xs font-medium text-brand-700 ring-1 ring-brand-100 ring-inset">
                      {f}
                      <button onClick={() => setFields(fields.filter((x) => x !== f))} className="rounded p-0.5 hover:bg-brand-100" aria-label={`Remove ${f}`}>
                        <X className="size-3" />
                      </button>
                    </span>
                  ))}
                </div>
                <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); addField(fieldInput); }}>
                  <Input id="field" maxLength={80} value={fieldInput} onChange={(e) => setFieldInput(e.target.value)} placeholder="Add a field…" />
                  <Button type="submit" variant="secondary" icon={<Plus className="size-4" />} disabled={!fieldInput.trim()} aria-label="Add field" />
                </form>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {FIELD_PRESETS.filter((p) => !fields.includes(p)).map((p) => (
                    <button key={p} onClick={() => addField(p)} className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] text-ink-600 hover:bg-slate-50">
                      + {p}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <Button className="mt-5 w-full" onClick={run} loading={busy} disabled={!canRun}>
              {busy ? "Analysing…" : `Run ${current.label.toLowerCase()}`}
            </Button>
            {tab === "compare" && selected.length < 2 && <p className="mt-2 text-center text-xs text-ink-400">Select at least 2 documents.</p>}
            <p className="mt-3 text-center text-xs text-ink-400">
              Have a specific question? <Link to="/app/chat" className="font-medium text-brand-600">Ask it in Chat</Link>.
            </p>
          </Card>

          <Card className="min-h-80 min-w-0 p-5">
            {busy ? (
              <div className="flex h-full min-h-70 flex-col items-center justify-center gap-3 text-sm text-ink-500">
                <Spinner />
                Reading the documents and writing the {current.label.toLowerCase()}… this can take up to a minute.
              </div>
            ) : error ? (
              <div className="rounded-lg border border-rose-100 bg-rose-50/60 p-4 text-sm text-rose-700">{error}</div>
            ) : result ? (
              <div className="animate-fade-in">
                {tab === "extract" && <ExtractTable result={result} />}
                {tab === "extract" && result.fields?.length ? (
                  <AnswerView content="" mode={result.mode} citations={result.citations} warnings={result.warnings} />
                ) : (
                  <AnswerView content={result.content} mode={result.mode} citations={result.citations} warnings={result.warnings} />
                )}
                {result.meta.coverage && (
                  result.meta.coverage.used_chunks < result.meta.coverage.total_chunks && (
                    <p className="mt-2 text-[11px] text-ink-400">This is a long document, so the summary covers its main parts rather than every page.</p>
                  )
                )}
              </div>
            ) : (
              <div className="flex h-full min-h-70 flex-col items-center justify-center text-center">
                <current.icon className="mb-3 size-8 text-ink-300" />
                <p className="text-sm font-medium text-ink-700">Results appear here</p>
                <p className="mt-1 max-w-xs text-xs text-ink-500">Every statement is linked to the passage it came from, so you can check it.</p>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
