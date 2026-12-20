import {
  Activity,
  ArrowRight,
  CheckCircle2,
  FileText,
  FolderOpen,
  MessageSquare,
  MessageSquarePlus,
  Upload,
} from "lucide-react";
import { Link, useSearchParams } from "react-router";
import { FileIcon } from "../components/FileIcon";
import { StatusBadge } from "../components/StatusBadge";
import { ButtonLink, Card, EmptyState, ErrorState, Skeleton } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import { formatBytes, pluralize, timeAgo } from "../lib/format";
import { useApi, useInterval } from "../lib/hooks";

function Stat({ icon: Icon, label, value, hint }: { icon: typeof FileText; label: string; value: number | string; hint?: string }) {
  return (
    <Card className="p-5">
      <div className="flex items-center justify-between">
        <p className="text-sm text-ink-500">{label}</p>
        <Icon className="size-4 text-ink-400" />
      </div>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-ink-900 tabular-nums">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-ink-400">{hint}</p>}
    </Card>
  );
}

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

export function DashboardPage() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const { data, error, loading, reload } = useApi(() => api.dashboard(), []);
  useInterval(() => reload(true), 2500, (data?.stats.processing ?? 0) > 0);

  const firstName = user?.name.split(" ")[0];

  return (
    <div className="animate-fade-in">
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink-900">
            {user?.is_demo ? "Welcome to the DocuMind demo" : `${greeting()}, ${firstName}`}
          </h1>
          <p className="mt-1 text-sm text-ink-500">
            {user?.is_demo
              ? "Sample documents are being prepared for you. Ask a question as soon as they show as ready."
              : "Here's what's happening with your documents."}
          </p>
        </div>
        <div className="flex gap-2">
          <ButtonLink to="/app/documents?upload=1" variant="secondary" icon={<Upload className="size-4" />}>
            Upload
          </ButtonLink>
          <ButtonLink to="/app/chat" icon={<MessageSquarePlus className="size-4" />}>
            New chat
          </ButtonLink>
        </div>
      </div>

      {params.get("welcome") === "demo" && (
        <Card className="mb-6 border-brand-100 bg-gradient-to-r from-brand-50/80 to-white p-5">
          <p className="text-sm font-semibold text-ink-900">How to explore the demo</p>
          <ol className="mt-2 grid gap-2 text-sm text-ink-600 sm:grid-cols-3">
            <li><span className="font-medium text-ink-900">1. Chat:</span> ask a suggested question and open the cited sources.</li>
            <li><span className="font-medium text-ink-900">2. Search:</span> find the exact passages that mention something.</li>
            <li><span className="font-medium text-ink-900">3. Upload:</span> add your own file and ask about it.</li>
          </ol>
        </Card>
      )}

      {error ? (
        <ErrorState message={error} onRetry={reload} />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            {loading || !data ? (
              Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-[106px] rounded-xl" />)
            ) : (
              <>
                <Stat icon={FileText} label="Documents" value={data.stats.documents} />
                <Stat icon={FolderOpen} label="Collections" value={data.stats.collections} />
                <Stat
                  icon={CheckCircle2}
                  label="Ready to use"
                  value={`${data.stats.indexed}/${data.stats.documents}`}
                  hint={data.stats.processing ? `${data.stats.processing} being prepared…` : data.stats.failed ? `${data.stats.failed} couldn't be read` : "All ready"}
                />
                <Stat icon={MessageSquare} label="Questions asked" value={data.stats.questions} hint={`in ${pluralize(data.stats.conversations, "chat")}`} />
              </>
            )}
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-[1.5fr_1fr]">
            <Card>
              <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
                <h2 className="text-sm font-semibold text-ink-900">Recent documents</h2>
                <Link to="/app/documents" className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:text-brand-700">
                  View all <ArrowRight className="size-3" />
                </Link>
              </div>
              {loading || !data ? (
                <div className="space-y-3 p-5">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-10" />)}</div>
              ) : data.recent_documents.length === 0 ? (
                <EmptyState
                  icon={<Upload className="size-5" />}
                  title="No documents yet"
                  description="Upload PDFs, Word documents, text or Markdown files to build your knowledge base."
                  action={<ButtonLink to="/app/documents?upload=1" size="sm">Upload documents</ButtonLink>}
                />
              ) : (
                <ul className="divide-y divide-slate-100">
                  {data.recent_documents.map((d) => (
                    <li key={d.id} className="flex items-center gap-3 px-5 py-3">
                      <FileIcon type={d.file_type} size="sm" />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium text-ink-900">{d.filename}</p>
                        <p className="text-xs text-ink-500">
                          {formatBytes(d.size_bytes)} · {timeAgo(d.created_at)}
                          {d.collections.length > 0 && ` · ${d.collections.map((c) => c.name).join(", ")}`}
                        </p>
                      </div>
                      <StatusBadge status={d.status} error={d.error} />
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <div className="space-y-6">
              <Card>
                <div className="border-b border-slate-100 px-5 py-3.5">
                  <h2 className="text-sm font-semibold text-ink-900">Recent activity</h2>
                </div>
                {loading || !data ? (
                  <div className="space-y-3 p-5">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-6" />)}</div>
                ) : data.activity.length === 0 ? (
                  <p className="px-5 py-8 text-center text-sm text-ink-500">No activity yet.</p>
                ) : (
                  <ul className="space-y-3 px-5 py-4">
                    {data.activity.map((a) => (
                      <li key={a.id} className="flex gap-3">
                        <Activity className="mt-0.5 size-3.5 shrink-0 text-ink-400" />
                        <div className="min-w-0">
                          <p className="text-[13px] leading-5 text-ink-700">{a.message}</p>
                          <p className="text-[11px] text-ink-400">{timeAgo(a.created_at)}</p>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
