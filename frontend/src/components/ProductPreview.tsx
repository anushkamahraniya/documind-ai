import { FileText, FolderOpen, LayoutDashboard, MessageSquare, Send, ShieldCheck, Sparkles } from "lucide-react";
import { LogoMark } from "./Logo";

/** Static picture of the chat screen for the landing page, using demo content. */
export function ProductPreview() {
  return (
    <div className="relative mx-auto w-full max-w-3xl lg:max-w-none">
      <div className="absolute -inset-x-6 -top-8 -bottom-6 -z-10 sm:-inset-x-10 rounded-[40px] bg-gradient-to-b from-brand-100/60 via-violet-50/40 to-transparent blur-2xl" />
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-pop" aria-hidden="true">
        <div className="flex h-9 items-center gap-1.5 border-b border-slate-100 bg-slate-50 px-4">
          <span className="size-2.5 rounded-full bg-slate-300" />
          <span className="size-2.5 rounded-full bg-slate-300" />
          <span className="size-2.5 rounded-full bg-slate-300" />
          <span className="ml-4 truncate rounded-md bg-white px-3 py-0.5 text-[11px] text-ink-400 ring-1 ring-slate-200">documind.app/chat</span>
        </div>
        <div className="grid min-h-[340px] grid-cols-1 sm:min-h-[380px] md:grid-cols-[170px_minmax(0,1fr)] lg:grid-cols-1 xl:grid-cols-[160px_minmax(0,1fr)]">
          <div className="hidden border-r border-slate-100 p-3 md:block lg:hidden xl:block">
            <div className="mb-4 flex items-center gap-2 px-2">
              <LogoMark className="size-5" />
              <span className="text-xs font-semibold text-ink-900">DocuMind AI</span>
            </div>
            {[
              [LayoutDashboard, "Dashboard"],
              [FileText, "Documents"],
              [FolderOpen, "Collections"],
              [MessageSquare, "Chat"],
              [Sparkles, "Analysis"],
            ].map(([Icon, label], i) => {
              const I = Icon as typeof FileText;
              return (
                <div key={label as string} className={`mb-0.5 flex items-center gap-2 rounded-md px-2 py-1.5 text-xs ${i === 3 ? "bg-brand-50 font-medium text-brand-700" : "text-ink-500"}`}>
                  <I className="size-3.5" /> {label as string}
                </div>
              );
            })}
          </div>
          <div className="flex min-w-0 flex-col bg-slate-50/50 p-4 sm:p-6">
            <div className="ml-auto max-w-[85%] rounded-2xl sm:max-w-sm rounded-br-md bg-brand-600 px-4 py-2.5 text-[13px] text-white">
              How many days of paid leave do employees get, and can unused days be carried over?
            </div>
            <div className="mt-4 max-w-xl rounded-2xl rounded-bl-md border border-slate-200 bg-white p-4 shadow-card">
              <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-1.5 py-0.5 text-[11px] font-medium text-emerald-700 ring-1 ring-emerald-100">
                <ShieldCheck className="size-3" /> Grounded answer
              </span>
              <p className="mt-2 text-[13px] leading-6 text-ink-800">
                Full-time employees accrue 1.5 days per month, up to 18 days per calendar year.
                <Chip n={1} /> Up to 5 unused days can be carried over; the rest expire on 31 March. <Chip n={1} />
              </p>
              <div className="mt-3 space-y-1.5">
                <Source n={1} name="employee_handbook.pdf" page="p. 1" score="99%" />
                <Source n={2} name="engineering_onboarding.docx" page="§ First Week" score="4%" muted />
              </div>
            </div>
            <div className="mt-auto flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 pt-2 text-[13px] text-ink-400 shadow-card max-md:mt-5">
              <span className="truncate">Ask anything about your documents…</span>
              <span className="ml-auto flex size-7 items-center justify-center rounded-lg bg-brand-600 text-white">
                <Send className="size-3.5" />
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function Chip({ n }: { n: number }) {
  return (
    <span className="mx-0.5 inline-flex h-4.5 min-w-4.5 items-center justify-center rounded bg-brand-50 px-1 align-middle text-[10px] font-semibold text-brand-700 ring-1 ring-brand-100">
      {n}
    </span>
  );
}

function Source({ n, name, page, score, muted }: { n: number; name: string; page: string; score: string; muted?: boolean }) {
  return (
    <div className="flex items-center gap-2.5 rounded-lg border border-slate-200 px-2.5 py-1.5">
      <span className={`flex size-4.5 shrink-0 items-center justify-center rounded text-[10px] font-semibold ${muted ? "bg-slate-100 text-ink-500" : "bg-brand-600 text-white"}`}>{n}</span>
      <span className="min-w-0 truncate text-xs font-medium text-ink-800">{name}</span>
      <span className="hidden shrink-0 rounded bg-slate-100 px-1.5 text-[10px] text-ink-500 sm:inline">{page}</span>
      <span className="ml-auto text-[11px] text-ink-500 tabular-nums">{score}</span>
    </div>
  );
}
