import { FileText, FileType2, FileCode2, File } from "lucide-react";
import { cn } from "./ui";

const STYLES: Record<string, { icon: typeof File; className: string; label: string }> = {
  pdf: { icon: FileText, className: "bg-rose-50 text-rose-600 ring-rose-100", label: "PDF" },
  docx: { icon: FileType2, className: "bg-sky-50 text-sky-600 ring-sky-100", label: "DOCX" },
  md: { icon: FileCode2, className: "bg-violet-50 text-violet-600 ring-violet-100", label: "MD" },
  txt: { icon: File, className: "bg-slate-50 text-ink-500 ring-slate-200", label: "TXT" },
};

export function FileIcon({ type, size = "md" }: { type: string; size?: "sm" | "md" }) {
  const style = STYLES[type] ?? STYLES.txt;
  const Icon = style.icon;
  return (
    <span
      className={cn("flex shrink-0 items-center justify-center rounded-lg ring-1 ring-inset", style.className, size === "sm" ? "size-7" : "size-9")}
      title={style.label}
    >
      <Icon className={size === "sm" ? "size-3.5" : "size-4.5"} />
    </span>
  );
}
