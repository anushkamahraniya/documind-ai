import { Search } from "lucide-react";
import { useState } from "react";
import { EvidenceCard } from "../components/EvidenceList";
import { ScopePicker } from "../components/ScopePicker";
import { Button, Card, EmptyState, Input, PageHeader } from "../components/ui";
import { useToast } from "../context/ToastContext";
import { api, errorMessage } from "../lib/api";
import { pluralize } from "../lib/format";
import { useApi } from "../lib/hooks";
import type { Scope, SearchResponse } from "../lib/types";

/** Find the exact passages in your documents that match what you type. No answer is written. */
export function SearchPage() {
  const toast = useToast();
  const { data: documents } = useApi(() => api.documents(), []);
  const { data: collections } = useApi(() => api.collections(), []);
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState<Scope>({ document_ids: [], collection_ids: [] });
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [searched, setSearched] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async () => {
    const q = query.trim();
    if (!q) return;
    setBusy(true);
    try {
      setResult(await api.search(q, scope, "hybrid", true, 10));
      setSearched(q);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="animate-fade-in">
      <PageHeader title="Search" description="Find the exact parts of your documents that mention something." />

      <Card className="p-4">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            run();
          }}
          className="flex flex-col gap-3 sm:flex-row"
        >
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-400" />
            <Input autoFocus value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. remote work policy, Q3 revenue" className="pl-9" maxLength={1000} />
          </div>
          <div className="flex gap-2">
            <ScopePicker scope={scope} onChange={setScope} collections={collections ?? []} documents={documents ?? []} align="right" />
            <Button type="submit" loading={busy} disabled={!query.trim()}>Search</Button>
          </div>
        </form>
      </Card>

      <div className="mt-4">
        {!result ? (
          <Card>
            <EmptyState
              icon={<Search className="size-5" />}
              title="Search across your documents"
              description="Type a word, a name or a question. You'll see the matching passages, best matches first, with the page they're on."
            />
          </Card>
        ) : result.results.length === 0 ? (
          <Card>
            <EmptyState icon={<Search className="size-5" />} title="Nothing matched" description="Try different words, or search all of your documents." />
          </Card>
        ) : (
          <div className="space-y-2">
            <p className="text-sm text-ink-500">
              {pluralize(result.results.length, "passage")} for <span className="font-medium text-ink-900">“{searched}”</span>, best matches first
            </p>
            {result.results.map((c) => (
              <EvidenceCard key={c.chunk_id} c={c} defaultOpen={c.n <= 3} standalone />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
