// Mirrors the backend's Pydantic schemas (app/api/schemas.py).

export interface User {
  id: number;
  email: string;
  name: string;
  is_demo: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export type DocumentStatus = "pending" | "parsing" | "chunking" | "embedding" | "indexed" | "failed";

export interface CollectionRef {
  id: number;
  name: string;
}

export interface DocumentItem {
  id: string;
  filename: string;
  file_type: "pdf" | "docx" | "txt" | "md";
  size_bytes: number;
  version: number;
  status: DocumentStatus;
  error: string | null;
  title: string | null;
  num_pages: number | null;
  num_chunks: number;
  num_words: number;
  chunk_strategy: string | null;
  created_at: string;
  updated_at: string;
  indexed_at: string | null;
  collections: CollectionRef[];
}

export interface UploadResult {
  document: DocumentItem;
  outcome: "created" | "updated" | "duplicate";
}

export interface ChunkItem {
  id: string;
  chunk_index: number;
  text: string;
  page_start: number | null;
  page_end: number | null;
  section: string | null;
  n_words: number;
}

export interface Collection {
  id: number;
  name: string;
  description: string;
  document_count: number;
  indexed_count: number;
  created_at: string;
  updated_at: string;
}

export interface CollectionDetail extends Collection {
  documents: DocumentItem[];
}

export interface Citation {
  n: number;
  cited: boolean;
  support: number | null;
  chunk_id: string;
  doc_id: string;
  filename: string;
  text: string;
  page_start: number | null;
  page_end: number | null;
  page_label: string | null;
  section: string | null;
  chunk_index: number;
  dense_score: number | null;
  dense_rank: number | null;
  bm25_score: number | null;
  bm25_rank: number | null;
  rrf_score: number | null;
  rerank_score: number | null;
}

export type AnswerMode = "generated" | "extractive" | "insufficient" | "error" | "chat" | "general";

export interface RetrievalDiagnostics {
  query: string;
  mode: string;
  reranked: boolean;
  authorized_documents: number;
  dense_hits: number;
  bm25_hits: number;
  candidates: number;
  timings_ms: Record<string, number>;
}

export interface MessageMeta {
  warnings?: string[];
  latency_ms?: number;
  model?: string | null;
  route?: "retrieval" | "overview";
  retrieval?: RetrievalDiagnostics;
  scope?: { document_ids: string[]; collection_ids: number[] };
}

export interface Message {
  id: number;
  role: "user" | "assistant";
  content: string;
  mode: AnswerMode | null;
  citations: Citation[];
  meta: MessageMeta;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export interface ChatResponse {
  conversation: Conversation;
  user_message: Message;
  assistant_message: Message;
}

export interface SearchResponse {
  results: Citation[];
  diagnostics: RetrievalDiagnostics;
  warnings: string[];
}

export interface AnalysisResult {
  content: string;
  mode: string;
  citations: Citation[];
  warnings: string[];
  meta: { latency_ms?: number; model?: string; coverage?: { used_chunks: number; total_chunks: number } };
  fields: { field: string; value: string | null; source: number | null }[] | null;
}

export interface ActivityItem {
  id: number;
  kind: string;
  message: string;
  created_at: string;
}

export interface Dashboard {
  stats: Record<"documents" | "indexed" | "processing" | "failed" | "collections" | "chunks" | "conversations" | "questions", number>;
  recent_documents: DocumentItem[];
  activity: ActivityItem[];
}

export interface ModelComponent {
  name: string;
  model: string;
  status: "not_loaded" | "loading" | "ready" | "disabled" | "error";
  error: string | null;
  load_seconds: number | null;
}

export interface SystemStatus {
  app_name: string;
  components: ModelComponent[];
  device?: string;
  gpu_memory_used_gb?: number;
  gpu_memory_total_gb?: number;
  upload: { max_upload_mb: number; extensions: string[] };
  retrieval: Record<string, number | string>;
  demo_enabled: boolean;
}

export interface DemoInfo {
  enabled: boolean;
  documents: { file: string; collection: string }[];
  questions: string[];
  ttl_hours: number;
}

export interface Scope {
  document_ids: string[];
  collection_ids: number[];
}
