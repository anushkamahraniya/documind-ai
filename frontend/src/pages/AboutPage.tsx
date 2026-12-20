import {
  ArrowRight,
  FileCheck2,
  FileUp,
  Layers,
  Lock,
  MessageSquareText,
  SearchCheck,
  ShieldCheck,
  Trash2,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { MarketingLayout } from "../components/MarketingLayout";
import { ButtonLink, CONTAINER, cn } from "../components/ui";

const STEPS: { icon: LucideIcon; title: string; text: string }[] = [
  { icon: FileUp, title: "Upload", text: "Add PDFs, Word, text or Markdown files. Each one is checked, parsed and indexed in seconds." },
  { icon: MessageSquareText, title: "Ask", text: "Ask in plain language, across everything or within a chosen collection." },
  { icon: FileCheck2, title: "Verify", text: "Every sentence links to the exact page and passage it came from." },
];

const PILLARS: { icon: LucideIcon; title: string; text: string }[] = [
  { icon: SearchCheck, title: "Hybrid retrieval", text: "Meaning-based and keyword search combined, then reranked for precision." },
  { icon: ShieldCheck, title: "Grounded answers", text: "The model answers only from retrieved passages, and every citation is verified." },
  { icon: TriangleAlert, title: "Honest when unsure", text: "If the evidence isn't there, it says so instead of guessing." },
  { icon: Lock, title: "Private by design", text: "Each user's data is isolated on the server, and nothing leaves your machine." },
  { icon: Trash2, title: "Delete means delete", text: "Removing a document removes its passages and vectors. Models are never trained on it." },
  { icon: Layers, title: "Organised workspace", text: "Group documents into collections and scope questions to exactly the sources you choose." },
];

function SectionHeader({ eyebrow, title, text }: { eyebrow: string; title: string; text?: string }) {
  return (
    <div className="max-w-2xl">
      <p className="text-sm font-semibold text-brand-600">{eyebrow}</p>
      <h2 className="mt-2 text-2xl font-semibold tracking-tight text-balance text-ink-950 sm:text-3xl">{title}</h2>
      {text && <p className="mt-3 text-[15px] leading-7 text-ink-500">{text}</p>}
    </div>
  );
}

function Band({ children, muted }: { children: ReactNode; muted?: boolean }) {
  return (
    <section className={cn("border-t border-slate-100 py-16 sm:py-20", muted && "bg-slate-50/70")}>
      <div className={CONTAINER}>{children}</div>
    </section>
  );
}

export function AboutPage() {
  return (
    <MarketingLayout>
      {/* Intro */}
      <section className={cn(CONTAINER, "py-16 sm:py-20 lg:py-24")}>
        <p className="text-sm font-semibold text-brand-600">About DocuMind AI</p>
        <h1 className="mt-3 max-w-3xl text-4xl leading-[1.1] font-semibold tracking-tight text-balance text-ink-950 sm:text-5xl">
          Answers you can trace back to the source.
        </h1>
        <p className="mt-5 max-w-2xl text-base leading-7 text-pretty text-ink-600 sm:text-lg sm:leading-8">
          DocuMind AI turns your documents into a private knowledge base. Ask a question and get a clear answer, backed by
          citations to the exact page.
        </p>
      </section>

      {/* How it works */}
      <Band muted>
        <SectionHeader eyebrow="How it works" title="Three steps from file to answer" />
        <ol className="mt-10 grid gap-4 md:grid-cols-3 lg:gap-5">
          {STEPS.map(({ icon: Icon, title, text }, i) => (
            <li key={title} className="relative rounded-xl border border-slate-200 bg-white p-6">
              <div className="flex items-center justify-between">
                <div className="flex size-10 items-center justify-center rounded-lg bg-ink-950 text-white">
                  <Icon className="size-5" />
                </div>
                <span className="text-sm font-medium text-ink-300 tabular-nums">0{i + 1}</span>
              </div>
              <h3 className="mt-5 text-base font-semibold text-ink-900">{title}</h3>
              <p className="mt-1.5 text-sm leading-6 text-ink-500">{text}</p>
            </li>
          ))}
        </ol>
      </Band>

      {/* Principles */}
      <Band muted>
        <SectionHeader eyebrow="Why trust it" title="Built around evidence, not guesswork" />
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 lg:gap-5">
          {PILLARS.map(({ icon: Icon, title, text }) => (
            <div key={title} className="rounded-xl border border-slate-200 bg-white p-6">
              <Icon className="size-5 text-ink-900" />
              <h3 className="mt-4 text-[15px] font-semibold text-ink-900">{title}</h3>
              <p className="mt-1.5 text-sm leading-6 text-ink-500">{text}</p>
            </div>
          ))}
        </div>
      </Band>

      {/* CTA */}
      <section className={cn(CONTAINER, "py-16 sm:py-20")}>
        <div className="flex flex-col items-center rounded-2xl bg-ink-950 px-6 py-12 text-center sm:px-10 lg:py-16">
          <h2 className="text-2xl font-semibold tracking-tight text-white sm:text-3xl">See it on real documents</h2>
          <p className="mt-2 max-w-md text-sm leading-6 text-ink-400">Open a private demo workspace with sample files, or create your own.</p>
          <div className="mt-6 flex flex-col gap-3 sm:flex-row">
            <ButtonLink to="/demo" size="lg" variant="secondary" icon={<ArrowRight className="size-4" />}>
              Try the live demo
            </ButtonLink>
            <ButtonLink to="/register" size="lg" className="border border-white/15 bg-white/5 hover:bg-white/10">
              Create an account
            </ButtonLink>
          </div>
        </div>
      </section>
    </MarketingLayout>
  );
}
