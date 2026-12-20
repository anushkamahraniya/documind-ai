import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import type { DocumentStatus } from "../lib/types";
import { Badge } from "./ui";

const LABELS: Record<DocumentStatus, string> = {
  pending: "Waiting",
  parsing: "Preparing",
  chunking: "Preparing",
  embedding: "Preparing",
  indexed: "Ready",
  failed: "Failed",
};

export function StatusBadge({ status, error }: { status: DocumentStatus; error?: string | null }) {
  if (status === "indexed")
    return (
      <Badge tone="green">
        <CheckCircle2 className="size-3" /> {LABELS[status]}
      </Badge>
    );
  if (status === "failed")
    return (
      <span title={error ?? undefined}>
        <Badge tone="red">
          <AlertCircle className="size-3" /> {LABELS[status]}
        </Badge>
      </span>
    );
  return (
    <Badge tone="brand">
      <Loader2 className="size-3 animate-spin" /> {LABELS[status]}
    </Badge>
  );
}
