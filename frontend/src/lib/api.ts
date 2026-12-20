// Typed client for the backend. Everything goes to /api on the same origin
// (Vite proxies it in dev, FastAPI serves it in production).

import type {
  AnalysisResult,
  ChatResponse,
  ChunkItem,
  Collection,
  CollectionDetail,
  Conversation,
  ConversationDetail,
  Dashboard,
  DemoInfo,
  DocumentItem,
  Scope,
  SearchResponse,
  SystemStatus,
  TokenResponse,
  UploadResult,
  User,
} from "./types";

const BASE = `${import.meta.env.VITE_API_URL ?? ""}/api`;
const TOKEN_KEY = "documind.token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

function detailMessage(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail[0]?.msg) {
      // Pydantic validation errors: "Value error, Name is required." -> "Name is required."
      return detail.map((d: { msg: string }) => d.msg.replace(/^Value error, /, "")).join(" ");
    }
  }
  return fallback;
}

function onUnauthorized() {
  tokenStore.clear();
  window.dispatchEvent(new Event("documind:unauthorized"));
}

async function request<T>(path: string, options: { method?: string; body?: unknown; signal?: AbortSignal } = {}): Promise<T> {
  const token = tokenStore.get();
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";

  let res: Response;
  try {
    res = await fetch(BASE + path, {
      method: options.method ?? "GET",
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: options.signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError(0, "Cannot reach the server. Check that the backend is running.");
  }

  if (res.status === 401 && token) onUnauthorized();
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(res.status, detailMessage(body, `Request failed (${res.status}).`));
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

/** Upload with progress events (fetch has no upload progress, XHR does). */
function uploadFile(file: File, collectionId: number | null, onProgress: (fraction: number) => void): Promise<UploadResult> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const form = new FormData();
    form.append("file", file);
    if (collectionId !== null) form.append("collection_id", String(collectionId));

    xhr.open("POST", `${BASE}/documents`);
    const token = tokenStore.get();
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onerror = () => reject(new ApiError(0, "Upload failed: cannot reach the server."));
    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* non-JSON error page */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as UploadResult);
      else {
        if (xhr.status === 401) onUnauthorized();
        reject(new ApiError(xhr.status, detailMessage(body, `Upload failed (${xhr.status}).`)));
      }
    };
    xhr.send(form);
  });
}

/** Fetch a protected file as a blob URL, since a plain link can't send the token. */
async function fileUrl(docId: string): Promise<string> {
  const res = await fetch(`${BASE}/documents/${docId}/file`, {
    headers: { Authorization: `Bearer ${tokenStore.get() ?? ""}` },
  });
  if (!res.ok) throw new ApiError(res.status, "Could not open the original file.");
  return URL.createObjectURL(await res.blob());
}

const qs = (params: Record<string, string | number | undefined | null>) => {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "");
  return entries.length ? "?" + new URLSearchParams(entries.map(([k, v]) => [k, String(v)])).toString() : "";
};

export const api = {
  // auth
  register: (email: string, name: string, password: string) =>
    request<TokenResponse>("/auth/register", { method: "POST", body: { email, name, password } }),
  login: (email: string, password: string) => request<TokenResponse>("/auth/login", { method: "POST", body: { email, password } }),
  demo: () => request<TokenResponse>("/auth/demo", { method: "POST" }),
  demoInfo: () => request<DemoInfo>("/auth/demo/info"),
  me: () => request<User>("/auth/me"),
  deleteAccount: () => request<void>("/auth/me", { method: "DELETE" }),

  // dashboard & system
  dashboard: () => request<Dashboard>("/dashboard"),
  systemStatus: () => request<SystemStatus>("/system/status"),

  // documents
  documents: (filters: { q?: string; status?: string; file_type?: string; collection_id?: number | null } = {}) =>
    request<DocumentItem[]>(`/documents${qs(filters)}`),
  document: (id: string) => request<DocumentItem>(`/documents/${id}`),
  chunks: (id: string) => request<ChunkItem[]>(`/documents/${id}/chunks`),
  upload: uploadFile,
  fileUrl,
  reindex: (id: string) => request<DocumentItem>(`/documents/${id}/reindex`, { method: "POST" }),
  deleteDocument: (id: string) => request<void>(`/documents/${id}`, { method: "DELETE" }),

  // collections
  collections: () => request<Collection[]>("/collections"),
  collection: (id: number) => request<CollectionDetail>(`/collections/${id}`),
  createCollection: (name: string, description = "") =>
    request<Collection>("/collections", { method: "POST", body: { name, description } }),
  updateCollection: (id: number, body: { name?: string; description?: string }) =>
    request<Collection>(`/collections/${id}`, { method: "PATCH", body }),
  deleteCollection: (id: number) => request<void>(`/collections/${id}`, { method: "DELETE" }),
  addToCollection: (id: number, documentIds: string[]) =>
    request<Collection>(`/collections/${id}/documents`, { method: "POST", body: { document_ids: documentIds } }),
  removeFromCollection: (id: number, docId: string) =>
    request<Collection>(`/collections/${id}/documents/${docId}`, { method: "DELETE" }),

  // search & chat
  search: (query: string, scope: Partial<Scope>, mode: "hybrid" | "dense" | "bm25" = "hybrid", rerank = true, limit = 10) =>
    request<SearchResponse>("/search", { method: "POST", body: { query, mode, rerank, limit, ...scope } }),
  conversations: () => request<Conversation[]>("/conversations"),
  conversation: (id: string) => request<ConversationDetail>(`/conversations/${id}`),
  renameConversation: (id: string, title: string) =>
    request<Conversation>(`/conversations/${id}`, { method: "PATCH", body: { title } }),
  deleteConversation: (id: string) => request<void>(`/conversations/${id}`, { method: "DELETE" }),
  chat: (content: string, scope: Scope, conversationId: string | null) =>
    request<ChatResponse>("/chat", {
      method: "POST",
      body: { content, conversation_id: conversationId, document_ids: scope.document_ids, collection_ids: scope.collection_ids },
    }),

  // analysis
  summarize: (documentId: string, kind: "summary" | "key_points") =>
    request<AnalysisResult>("/analysis/summarize", { method: "POST", body: { document_id: documentId, kind } }),
  compare: (documentIds: string[], focus: string) =>
    request<AnalysisResult>("/analysis/compare", { method: "POST", body: { document_ids: documentIds, focus: focus || null } }),
  extract: (documentIds: string[], fields: string[]) =>
    request<AnalysisResult>("/analysis/extract", { method: "POST", body: { document_ids: documentIds, fields } }),
};

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Something went wrong.";
}
