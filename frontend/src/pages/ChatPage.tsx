import { ArrowUp, Loader2, MessageSquarePlus, MoreHorizontal, PanelLeft, Pencil, Sparkles, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { AnswerView } from "../components/AnswerView";
import { ScopePicker } from "../components/ScopePicker";
import { Button, Input, Modal, Spinner, cn } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { api, errorMessage } from "../lib/api";
import { timeAgo } from "../lib/format";
import { useApi } from "../lib/hooks";
import type { Collection, Conversation, DocumentItem, Message, Scope } from "../lib/types";

const GENERIC_QUESTIONS = [
  "Summarize the key findings in my uploaded documents.",
  "What are the most important dates and deadlines mentioned?",
  "List the main risks or open issues described in these documents.",
  "What numbers or metrics are reported, and where?",
];

const STAGES = ["Thinking…", "Reading your documents…", "Writing an answer…"];

const EMPTY_SCOPE: Scope = { document_ids: [], collection_ids: [] };

function ThinkingIndicator() {
  const [stage, setStage] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setStage((s) => Math.min(s + 1, STAGES.length - 1)), 1400);
    return () => clearInterval(id);
  }, []);
  return (
    <div className="flex items-center gap-2.5 text-sm text-ink-500">
      <Loader2 className="size-4 animate-spin text-brand-600" />
      {STAGES[stage]}
    </div>
  );
}

function ConversationList({ conversations, activeId, onSelect, onNew, onRename, onDelete }: {
  conversations: Conversation[] | null;
  activeId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
  onRename: (c: Conversation) => void;
  onDelete: (c: Conversation) => void;
}) {
  const [menu, setMenu] = useState<string | null>(null);
  return (
    <div className="flex h-full flex-col">
      <div className="p-3">
        <Button variant="secondary" className="w-full" icon={<MessageSquarePlus className="size-4" />} onClick={onNew}>
          New chat
        </Button>
      </div>
      <div className="flex-1 overflow-y-auto px-2 pb-3 scrollbar-thin">
        {conversations === null ? (
          <div className="flex justify-center py-6"><Spinner className="size-4" /></div>
        ) : conversations.length === 0 ? (
          <p className="px-3 py-6 text-center text-xs text-ink-400">No conversations yet.</p>
        ) : (
          <>
            <p className="px-3 pt-1 pb-1.5 text-[11px] font-medium tracking-wide text-ink-400 uppercase">History</p>
            {conversations.map((c) => (
              <div key={c.id} className="group relative">
                <button
                  onClick={() => onSelect(c.id)}
                  className={cn(
                    "flex w-full flex-col rounded-lg px-3 py-2 pr-8 text-left transition",
                    c.id === activeId ? "bg-brand-50 text-brand-800" : "text-ink-700 hover:bg-slate-100",
                  )}
                >
                  <span className="truncate text-[13px] font-medium">{c.title}</span>
                  <span className="text-[11px] text-ink-400">{timeAgo(c.updated_at)}</span>
                </button>
                <button
                  onClick={() => setMenu(menu === c.id ? null : c.id)}
                  className="absolute top-2 right-1.5 rounded p-1 text-ink-400 opacity-0 group-hover:opacity-100 hover:bg-white hover:text-ink-700 focus:opacity-100"
                  aria-label="Conversation actions"
                >
                  <MoreHorizontal className="size-3.5" />
                </button>
                {menu === c.id && (
                  <div className="absolute right-1 z-20 mt-0.5 w-32 animate-fade-in rounded-lg border border-slate-200 bg-white py-1 shadow-pop" onMouseLeave={() => setMenu(null)}>
                    <button className="flex w-full items-center gap-2 px-3 py-1.5 text-xs text-ink-700 hover:bg-slate-50" onClick={() => { setMenu(null); onRename(c); }}>
                      <Pencil className="size-3" /> Rename
                    </button>
                    <button className="flex w-full items-center gap-2 px-3 py-1.5 text-xs text-rose-600 hover:bg-slate-50" onClick={() => { setMenu(null); onDelete(c); }}>
                      <Trash2 className="size-3" /> Delete
                    </button>
                  </div>
                )}
              </div>
            ))}
          </>
        )}
      </div>
    </div>
  );
}

function UserBubble({ content }: { content: string }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[85%] rounded-2xl rounded-br-md bg-brand-600 px-4 py-2.5 text-sm leading-6 whitespace-pre-wrap text-white">{content}</div>
    </div>
  );
}

function AssistantBubble({ message }: { message: Message }) {
  return (
    <div className="flex gap-3">
      <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-brand-500 to-violet-accent text-white">
        <Sparkles className="size-3.5" />
      </div>
      <div className="min-w-0 flex-1">
        <AnswerView
          content={message.content}
          mode={message.mode}
          citations={message.citations}
          warnings={message.meta.warnings}
        />
      </div>
    </div>
  );
}

export function ChatPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const activeId = params.get("c");

  const { data: conversations, reload: reloadConversations } = useApi(() => api.conversations(), []);
  const { data: documents } = useApi(() => api.documents(), []);
  const { data: collections } = useApi(() => api.collections(), []);
  const { data: demoInfo } = useApi(() => (user?.is_demo ? api.demoInfo() : Promise.resolve(null)), [user?.is_demo]);

  const [messages, setMessages] = useState<Message[]>([]);
  const [loadingConversation, setLoadingConversation] = useState(false);
  const [scope, setScope] = useState<Scope>(EMPTY_SCOPE);
  const [input, setInput] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [renaming, setRenaming] = useState<Conversation | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [deleting, setDeleting] = useState<Conversation | null>(null);

  const scrollRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  // We just created this conversation, so don't re-fetch it when ?c= changes.
  const skipLoad = useRef<string | null>(null);

  // Pre-select the scope from ?doc= or ?collection= links.
  useEffect(() => {
    const doc = params.get("doc");
    const coll = params.get("collection");
    if (doc || coll) {
      setScope({ document_ids: doc ? [doc] : [], collection_ids: coll ? [Number(coll)] : [] });
      const next = new URLSearchParams(params);
      next.delete("doc");
      next.delete("collection");
      setParams(next, { replace: true });
      textareaRef.current?.focus();
    }
  }, [params, setParams]);

  // Load the selected conversation.
  useEffect(() => {
    if (!activeId) {
      setMessages([]);
      return;
    }
    if (skipLoad.current === activeId) {
      skipLoad.current = null;
      return;
    }
    let cancelled = false;
    setLoadingConversation(true);
    api
      .conversation(activeId)
      .then((c) => {
        if (cancelled) return;
        setMessages(c.messages);
        const last = [...c.messages].reverse().find((m) => m.meta?.scope);
        setScope(last?.meta.scope ?? EMPTY_SCOPE);
      })
      .catch((err) => {
        if (cancelled) return;
        toast(errorMessage(err), "error");
        setParams({}, { replace: true });
      })
      .finally(() => !cancelled && setLoadingConversation(false));
    return () => {
      cancelled = true;
    };
  }, [activeId, toast, setParams]);

  // Scroll only the message list. scrollIntoView would scroll the whole page too
  // and push the header and input box out of view.
  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [messages, pending]);

  const newChat = useCallback(() => {
    setParams({});
    setMessages([]);
    setScope(EMPTY_SCOPE);
    setSidebarOpen(false);
    setTimeout(() => textareaRef.current?.focus(), 0);
  }, [setParams]);

  const send = async (text?: string) => {
    const content = (text ?? input).trim();
    if (!content || pending) return;
    setInput("");
    setPending(content);
    try {
      const res = await api.chat(content, scope, activeId);
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      if (res.conversation.id !== activeId) {
        skipLoad.current = res.conversation.id;
        setParams({ c: res.conversation.id });
      }
      reloadConversations(true);
    } catch (err) {
      toast(errorMessage(err), "error");
      setInput(content);
    } finally {
      setPending(null);
    }
  };

  const rename = async () => {
    if (!renaming || !renameValue.trim()) return;
    try {
      await api.renameConversation(renaming.id, renameValue.trim());
      setRenaming(null);
      reloadConversations(true);
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  const remove = async () => {
    if (!deleting) return;
    try {
      await api.deleteConversation(deleting.id);
      toast("Conversation deleted");
      if (deleting.id === activeId) newChat();
      setDeleting(null);
      reloadConversations(true);
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  const indexedCount = (documents ?? []).filter((d) => d.status === "indexed").length;
  const suggestions = demoInfo?.questions?.length ? demoInfo.questions.slice(0, 4) : GENERIC_QUESTIONS;
  const activeTitle = conversations?.find((c) => c.id === activeId)?.title;
  const empty = !activeId && messages.length === 0 && !pending;

  const composer = (
    <form
      className="mx-auto w-full max-w-3xl"
      onSubmit={(e) => {
        e.preventDefault();
        send();
      }}
    >
      <div className="flex items-end gap-2 rounded-3xl border border-slate-200 bg-white p-2 pl-3 shadow-card focus-within:border-brand-300">
        <textarea
          ref={textareaRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send();
            }
          }}
          rows={1}
          maxLength={2000}
          autoFocus
          placeholder="Ask anything"
          className="max-h-40 min-h-9 flex-1 resize-none bg-transparent px-2 py-1.5 text-[15px] text-ink-900 placeholder:text-ink-400 focus:outline-none field-sizing-content"
        />
        <button
          type="submit"
          disabled={!input.trim() || pending !== null}
          className="flex size-9 shrink-0 items-center justify-center rounded-full bg-brand-600 text-white transition hover:bg-brand-700 disabled:bg-slate-200 disabled:text-ink-400"
          aria-label="Send"
        >
          {pending ? <Loader2 className="size-4 animate-spin" /> : <ArrowUp className="size-4" />}
        </button>
      </div>
      <p className="mt-1.5 text-center text-[11px] text-ink-400">Answers from your documents show their sources. DocuMind can make mistakes, so check anything important.</p>
    </form>
  );

  const list = (
    <ConversationList
      conversations={conversations}
      activeId={activeId}
      onSelect={(id) => {
        setParams({ c: id });
        setSidebarOpen(false);
      }}
      onNew={newChat}
      onRename={(c) => {
        setRenaming(c);
        setRenameValue(c.title);
      }}
      onDelete={setDeleting}
    />
  );

  return (
    <div className="flex h-full">
      {/* history (desktop) */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-200/80 bg-white md:block">{list}</aside>

      {/* history (mobile drawer) */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-40 md:hidden">
          <div className="absolute inset-0 bg-ink-950/30" onClick={() => setSidebarOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 animate-slide-up bg-white shadow-pop">
            <button className="absolute top-3.5 right-3 z-10 rounded-md p-1 text-ink-500" onClick={() => setSidebarOpen(false)} aria-label="Close history">
              <X className="size-4" />
            </button>
            <div className="pt-8 h-full">{list}</div>
          </aside>
        </div>
      )}

      <section className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex h-14 shrink-0 items-center gap-2 border-b border-slate-200/80 bg-white px-4">
          <button className="rounded-md p-1.5 text-ink-500 hover:bg-slate-100 md:hidden" onClick={() => setSidebarOpen(true)} aria-label="Show history">
            <PanelLeft className="size-4" />
          </button>
          <h1 className="min-w-0 flex-1 truncate text-sm font-semibold text-ink-900">{activeTitle ?? "New conversation"}</h1>
          <ScopePicker scope={scope} onChange={setScope} collections={collections ?? ([] as Collection[])} documents={documents ?? ([] as DocumentItem[])} align="right" />
        </header>

        {empty && !loadingConversation ? (
          // New chat: greeting, input and suggestions centred on the screen.
          <div className="flex min-h-0 flex-1 flex-col overflow-y-auto px-4 scrollbar-thin">
            <div className="m-auto w-full max-w-3xl animate-fade-in py-8">
              <h2 className="mb-6 text-center text-2xl font-semibold text-ink-900">What would you like to know?</h2>
              {composer}
              {documents !== null && indexedCount === 0 ? (
                <p className="mx-auto mt-5 max-w-md text-center text-sm text-ink-500">
                  <Link to="/app/documents?upload=1" className="font-semibold text-ink-900 underline underline-offset-2">Add a document</Link> to
                  get answers from your own files, with sources. You can also just ask a general question.
                </p>
              ) : (
                <div className="mt-5 grid gap-2 sm:grid-cols-2">
                  {suggestions.map((q) => (
                    <button
                      key={q}
                      onClick={() => send(q)}
                      className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-left text-sm text-ink-700 transition hover:bg-slate-50"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        ) : (
        <>
        <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto scrollbar-thin">
          <div className="mx-auto max-w-3xl px-4 py-6 sm:px-6">
            {loadingConversation ? (
              <div className="flex justify-center py-16"><Spinner /></div>
            ) : (
              <div className="space-y-6">
                {messages.map((m) => (m.role === "user" ? <UserBubble key={m.id} content={m.content} /> : <AssistantBubble key={m.id} message={m} />))}
                {pending && (
                  <>
                    <UserBubble content={pending} />
                    <div className="flex gap-3">
                      <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-brand-500 to-violet-accent text-white">
                        <Sparkles className="size-3.5" />
                      </div>
                      <ThinkingIndicator />
                    </div>
                  </>
                )}
              </div>
            )}
          </div>
        </div>

        <div className="shrink-0 bg-white px-4 pt-2 pb-3">{composer}</div>
        </>
        )}
      </section>

      <Modal
        open={renaming !== null}
        onClose={() => setRenaming(null)}
        title="Rename conversation"
        footer={
          <>
            <Button variant="secondary" onClick={() => setRenaming(null)}>Cancel</Button>
            <Button onClick={rename}>Save</Button>
          </>
        }
      >
        <form onSubmit={(e) => { e.preventDefault(); rename(); }}>
          <Input autoFocus maxLength={200} value={renameValue} onChange={(e) => setRenameValue(e.target.value)} />
        </form>
      </Modal>
      <Modal
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        title="Delete conversation?"
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeleting(null)}>Cancel</Button>
            <Button variant="danger" onClick={remove}>Delete</Button>
          </>
        }
      >
        <p className="text-sm text-ink-600">"{deleting?.title}" and all its messages will be permanently deleted.</p>
      </Modal>
    </div>
  );
}
