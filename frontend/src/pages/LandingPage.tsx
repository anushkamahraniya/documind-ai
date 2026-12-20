import {
  ArrowRight,
  BookOpenCheck,
  CheckCircle2,
  Boxes,
  FileSearch,
  FolderTree,
  GitCompare,
  MessageSquareText,
  PlayCircle,
  ScrollText,
} from "lucide-react";
import { ProductPreview } from "../components/ProductPreview";
import { MarketingLayout } from "../components/MarketingLayout";
import { ButtonLink, CONTAINER, cn } from "../components/ui";

const HIGHLIGHTS = ["No paid APIs", "Your files stay on your machine", "Citations on every answer"];

const FEATURES = [
  { icon: FileSearch, title: "Intelligent document search" },
  { icon: MessageSquareText, title: "AI question answering" },
  { icon: BookOpenCheck, title: "Source-based citations" },
  { icon: FolderTree, title: "Knowledge collections" },
  { icon: ScrollText, title: "Document summarisation" },
  { icon: GitCompare, title: "Multi-document analysis" },
];

export function LandingPage() {
  return (
    <MarketingLayout>
      {/* Hero: side by side on laptops, stacked on phones and tablets. */}
      <section className="relative overflow-hidden">
        <div className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_70%_60%_at_70%_0%,rgb(236_236_236/0.9),transparent)]" />
        <div className={cn(CONTAINER, "grid items-center gap-12 pt-12 pb-16 sm:pt-16 sm:pb-20 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] lg:gap-12 lg:pt-20 lg:pb-24 xl:gap-16")}>
          <div className="mx-auto max-w-2xl text-center lg:mx-0 lg:max-w-none lg:text-left">
            <h1 className="text-4xl leading-[1.1] font-semibold tracking-tight text-balance text-ink-950 sm:text-5xl xl:text-6xl">
              Your Documents. <span className="text-brand-600">One Intelligent Workspace.</span>
            </h1>
            <p className="mx-auto mt-5 max-w-xl text-base leading-7 text-pretty text-ink-600 sm:text-lg sm:leading-8 lg:mx-0">
              Transform your documents into searchable knowledge. Upload files, ask questions, and get reliable AI answers with source
              citations.
            </p>
            <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row lg:justify-start">
              <ButtonLink to="/register" size="lg" icon={<ArrowRight className="size-4" />}>
                Start Exploring
              </ButtonLink>
              <ButtonLink to="/demo" size="lg" variant="secondary" icon={<PlayCircle className="size-4" />}>
                Try Live Demo
              </ButtonLink>
            </div>
            <ul className="mt-8 flex flex-wrap justify-center gap-x-6 gap-y-2 border-t border-slate-200/80 pt-6 text-sm text-ink-600 lg:justify-start">
              {HIGHLIGHTS.map((h) => (
                <li key={h} className="flex items-center gap-2">
                  <CheckCircle2 className="size-4 text-ink-900" /> {h}
                </li>
              ))}
            </ul>
          </div>
          <ProductPreview />
        </div>
      </section>

      {/* Features */}
      <section id="features" className="scroll-mt-20 border-t border-slate-100 bg-white py-16 sm:py-20 lg:py-24">
        <div className={CONTAINER}>
          <SectionHeading eyebrow="Features" title="Everything you need to work with your documents" text="Built around one principle: every answer must be traceable to your own sources." />
          <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 lg:gap-5">
            {FEATURES.map(({ icon: Icon, title }) => (
              <div key={title} className="group flex items-center gap-4 rounded-xl border border-slate-200 bg-white p-5 transition duration-200 hover:-translate-y-0.5 hover:border-slate-300 hover:shadow-lift">
                <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600 ring-1 ring-brand-100 ring-inset">
                  <Icon className="size-5" />
                </div>
                <h3 className="text-[15px] font-semibold text-ink-900">{title}</h3>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className={cn(CONTAINER, "pb-16 sm:pb-20 lg:pb-24")}>
        <div className="flex flex-col items-center gap-6 rounded-2xl bg-ink-950 px-6 py-14 text-center sm:px-10 lg:py-20">
          <Boxes className="size-8 text-brand-300" />
          <h2 className="max-w-xl text-2xl font-semibold tracking-tight text-balance text-white sm:text-3xl lg:text-4xl">Turn your documents into knowledge.</h2>
          <p className="max-w-lg text-sm leading-6 text-ink-400">
            Create a workspace in seconds, or explore the live demo with sample handbooks, business reviews and research notes.
          </p>
          <div className="flex flex-col gap-3 sm:flex-row">
            <ButtonLink to="/register" size="lg">Get Started</ButtonLink>
            <ButtonLink to="/demo" size="lg" variant="secondary" className="border-white/10 bg-white/5 text-white hover:bg-white/10 hover:border-white/20">
              Try Live Demo
            </ButtonLink>
          </div>
        </div>
      </section>
    </MarketingLayout>
  );
}

function SectionHeading({ eyebrow, title, text }: { eyebrow: string; title: string; text: string }) {
  return (
    <div className="mx-auto max-w-2xl text-center">
      <p className="text-sm font-semibold text-brand-600">{eyebrow}</p>
      <h2 className="mt-2 text-2xl font-semibold tracking-tight text-balance text-ink-950 sm:text-3xl lg:text-4xl">{title}</h2>
      <p className="mt-3 text-[15px] leading-7 text-ink-500">{text}</p>
    </div>
  );
}
