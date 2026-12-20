import { Activity, FileText, Lock, Trash2, User as UserIcon } from "lucide-react";
import { useState, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { Button, Card, Input, Modal, PageHeader, Spinner } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { api, errorMessage } from "../lib/api";
import { formatDate } from "../lib/format";
import { useSystemStatus } from "../lib/hooks";
import type { ModelComponent } from "../lib/types";

function statusText(components: ModelComponent[]): string {
  const state = (name: string) => components.find((c) => c.name === name)?.status;
  if (components.some((c) => c.status === "loading")) return "Starting up. This can take a minute.";
  if (["disabled", "error"].includes(state("Language model") ?? ""))
    return "Chat shows matching quotes from your documents instead of written answers right now, and summaries are unavailable.";
  if (components.some((c) => c.status === "disabled" || c.status === "error")) return "Some features are unavailable right now. Please try again later.";
  return "Everything is working.";
}

function Section({ icon, title, description, children }: { icon: ReactNode; title: string; description: string; children: ReactNode }) {
  return (
    <Card className="p-5">
      <div className="mb-4 flex items-start gap-3">
        <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-slate-50 text-ink-600 ring-1 ring-slate-200 ring-inset">{icon}</div>
        <div>
          <h2 className="text-[15px] font-semibold text-ink-900">{title}</h2>
          <p className="text-sm text-ink-500">{description}</p>
        </div>
      </div>
      {children}
    </Card>
  );
}

export function SettingsPage() {
  const { user, logout } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const status = useSystemStatus();
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);

  const deleteAccount = async () => {
    setBusy(true);
    try {
      await api.deleteAccount();
      logout();
      navigate("/");
      toast("Your account and all its data were deleted");
    } catch (err) {
      toast(errorMessage(err), "error");
      setBusy(false);
    }
  };

  const confirmWord = user?.is_demo ? "delete" : user?.email ?? "";

  return (
    <div className="animate-fade-in">
      <PageHeader title="Settings" description="Your account and privacy." />

      <div className="grid gap-5 lg:grid-cols-2">
        <Section icon={<UserIcon className="size-4" />} title="Account" description="Signed-in user">
          <dl className="space-y-2.5 text-sm">
            <div className="flex justify-between gap-4"><dt className="text-ink-500">Name</dt><dd className="font-medium text-ink-900">{user?.name}</dd></div>
            <div className="flex justify-between gap-4"><dt className="text-ink-500">Email</dt><dd className="truncate font-medium text-ink-900">{user?.is_demo ? "Demo workspace" : user?.email}</dd></div>
            <div className="flex justify-between gap-4"><dt className="text-ink-500">Member since</dt><dd className="font-medium text-ink-900">{user && formatDate(user.created_at)}</dd></div>
            {user?.is_demo && (
              <p className="rounded-lg bg-brand-50/70 px-3 py-2 text-xs text-brand-800">This demo workspace and its data are deleted automatically after 24 hours.</p>
            )}
          </dl>
        </Section>

        <Section icon={<Lock className="size-4" />} title="Privacy" description="How your data is handled">
          <ul className="space-y-2 text-sm text-ink-600">
            <li>• Only you can see your documents and chats.</li>
            <li>• Everything runs on this server. Your files are never sent to an outside service or used for training.</li>
            <li>• Your password is stored securely, never as plain text.</li>
          </ul>
        </Section>

        <Section icon={<Activity className="size-4" />} title="Status" description="Whether everything is working">
          {!status ? (
            <div className="flex justify-center py-6"><Spinner className="size-4" /></div>
          ) : (
            <p className="text-sm text-ink-700">{statusText(status.components)}</p>
          )}
        </Section>

        <Section icon={<FileText className="size-4" />} title="Uploads" description="What you can add">
          <p className="text-sm text-ink-700">
            PDF, Word, text and Markdown files{status ? `, up to ${status.upload.max_upload_mb} MB each` : ""}. Scanned PDFs
            (pictures of pages) can't be read yet.
          </p>
        </Section>
      </div>

      <Card className="mt-5 border-rose-200 p-5">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-[15px] font-semibold text-ink-900">Delete account</h2>
            <p className="text-sm text-ink-500">Permanently delete your account and everything in it: documents, collections and chats.</p>
          </div>
          <Button variant="danger" icon={<Trash2 className="size-4" />} onClick={() => { setConfirm(""); setDeleteOpen(true); }}>Delete account</Button>
        </div>
      </Card>

      <Modal
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title="Delete your account?"
        description="This cannot be undone."
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeleteOpen(false)}>Cancel</Button>
            <Button variant="danger" loading={busy} disabled={confirm !== confirmWord} onClick={deleteAccount}>Delete everything</Button>
          </>
        }
      >
        <p className="mb-3 text-sm text-ink-600">
          Type <span className="font-mono font-semibold text-ink-900">{confirmWord}</span> to confirm.
        </p>
        <Input autoFocus value={confirm} onChange={(e) => setConfirm(e.target.value)} />
      </Modal>
    </div>
  );
}
