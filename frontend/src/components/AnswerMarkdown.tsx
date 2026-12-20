import "katex/dist/katex.min.css";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

/**
 * The model writes formulas as \[ … \] or \( … \). Turn them into $$ so remark-math
 * can render them. A lone $ isn't math, so amounts like "$5" stay plain text.
 */
function normalizeMath(text: string): string {
  return text
    .replace(/\\\[([\s\S]+?)\\\]/g, (_, body: string) => `\n\n$$\n${body.trim()}\n$$\n\n`)
    .replace(/\\\(([\s\S]+?)\\\)/g, (_, body: string) => `$$${body.trim()}$$`);
}

/**
 * Shows a model answer as Markdown, with [S1] markers as clickable citations.
 *
 * No raw HTML, and links show as plain text: answers come from uploaded files, which
 * could contain planted links, so only our own citation chips are clickable.
 */
export function AnswerMarkdown({ content, onCite, citable }: {
  content: string;
  onCite?: (n: number) => void;
  citable?: Set<number>;
}) {
  const withLinks = normalizeMath(content).replace(/\[S(\d+)\]/g, (_, n) => `[S${n}](#cite-${n})`);
  return (
    <div className="prose-answer">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, [remarkMath, { singleDollarTextMath: false }]]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false, strict: false }]]}
        components={{
          a: ({ href, children }) => {
            const match = href?.match(/^#cite-(\d+)$/);
            if (!match) return <span className="text-ink-700">{children}</span>;
            const n = Number(match[1]);
            const known = !citable || citable.has(n);
            return (
              <button
                type="button"
                onClick={() => known && onCite?.(n)}
                className={
                  known
                    ? "mx-0.5 inline-flex h-5 min-w-5 -translate-y-px items-center justify-center rounded-md bg-brand-50 px-1 align-middle text-[11px] font-semibold text-brand-700 ring-1 ring-brand-100 transition hover:bg-brand-100"
                    : "mx-0.5 text-[11px] text-ink-400"
                }
                aria-label={`Show source ${n}`}
              >
                {n}
              </button>
            );
          },
          img: () => null,
        }}
      >
        {withLinks}
      </ReactMarkdown>
    </div>
  );
}
