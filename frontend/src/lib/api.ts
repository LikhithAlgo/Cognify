import axios from "axios";

export const API_BASE_URL =
  (import.meta.env["VITE_API_BASE_URL"] as string | undefined) || "/api/v1";

let discoveredClientBaseUrl: string | null = null;

/**
 * Resolve the API base URL at runtime:
 * - Browser: discovered fallback or relative `/api/v1` (routed via Vercel rewrites or Vite dev proxy)
 * - Server/SSR: Vercel service binding `process.env.BACKEND_URL` if available
 */
export function resolveApiBaseUrl(): string {
  if (typeof window === "undefined" && typeof process !== "undefined") {
    const boundUrl = process.env["BACKEND_URL"];
    if (boundUrl) {
      return new URL("/api/v1", boundUrl).toString().replace(/\/$/, "");
    }
  }
  return discoveredClientBaseUrl || API_BASE_URL;
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
  headers: {
    "Content-Type": "application/json",
  },
});

apiClient.interceptors.request.use((config) => {
  config.baseURL = resolveApiBaseUrl();
  return config;
});

export function getApiErrorMessage(
  error: unknown,
  fallback = "An unexpected error occurred.",
): string {
  if (axios.isAxiosError(error)) {
    const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail;
    if (typeof detail === "string" && detail.trim()) return detail;
    if (
      detail &&
      typeof detail === "object" &&
      "message" in detail &&
      typeof (detail as { message?: unknown }).message === "string"
    ) {
      return (detail as { message: string }).message;
    }
    if (error.message) return error.message;
  }
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

export interface ApiDocument {
  id: string;
  filename: string;
  file_size: number;
  total_pages: number;
  chunk_count: number;
  summary: string | null;
  status: string;
  created_at: string;
}

export interface ApiUploadItemResult {
  filename: string;
  status: "uploaded" | "duplicate" | "failed";
  document: ApiDocument | null;
  error: string | null;
}

export interface ApiUploadResponse {
  uploaded_count: number;
  failed_count: number;
  results: ApiUploadItemResult[];
}

export interface ApiSourceCitation {
  document_id: string;
  document_name: string;
  page_number: number;
  chunk_id: string;
  similarity_score: number | null;
  excerpt: string;
}

export interface ApiMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  sources: ApiSourceCitation[] | null;
  created_at: string;
}

export interface ApiConversation {
  id: string;
  title: string;
  document_ids: string[];
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface ApiConversationDetail extends ApiConversation {
  messages: ApiMessage[];
}

export interface ApiChatResponse {
  conversation_id: string;
  conversation_title: string;
  message_id: string | null;
  answer: string;
  sources: ApiSourceCitation[];
}

export async function checkHealth(): Promise<{ status: string; version: string }> {
  try {
    const res = await apiClient.get<{ status: string; version: string }>("/health", {
      timeout: 8000,
    });
    return res.data;
  } catch (primaryErr) {
    // Fallback for local preview/non-proxied runs on localhost/127.0.0.1
    if (
      typeof window !== "undefined" &&
      ["localhost", "127.0.0.1"].includes(window.location.hostname) &&
      resolveApiBaseUrl() !== "http://127.0.0.1:8000/api/v1"
    ) {
      const fallbackBase = "http://127.0.0.1:8000/api/v1";
      const res = await axios.get<{ status: string; version: string }>(
        `${fallbackBase}/health`,
        { timeout: 5000 },
      );
      if (res.data?.status === "ok") {
        discoveredClientBaseUrl = fallbackBase;
        return res.data;
      }
    }
    throw primaryErr;
  }
}

export async function fetchDocuments(skip = 0, limit = 100) {
  const res = await apiClient.get<{
    total: number;
    skip: number;
    limit: number;
    documents: ApiDocument[];
  }>("/documents", { params: { skip, limit } });
  return res.data;
}

export async function uploadDocuments(files: File[]): Promise<ApiUploadResponse> {
  const formData = new FormData();
  for (const file of files) {
    formData.append("files", file);
  }
  const res = await apiClient.post<ApiUploadResponse>("/documents/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 120000,
    validateStatus: (s) => s === 200 || s === 201 || s === 207,
  });
  return res.data;
}

export async function deleteDocument(documentId: string): Promise<void> {
  await apiClient.delete(`/documents/${documentId}`);
}

export function getDocumentPreviewUrl(documentId: string): string {
  return `${API_BASE_URL}/documents/${documentId}/preview`;
}

export async function generateDocumentSummary(documentId: string) {
  const res = await apiClient.post<{
    document_id: string;
    filename: string;
    summary: string;
    cached: boolean;
  }>(`/documents/${documentId}/summary`, null, { timeout: 120000 });
  return res.data;
}

export async function fetchConversations(limit = 50): Promise<ApiConversation[]> {
  const res = await apiClient.get<ApiConversation[]>("/conversations", {
    params: { limit },
  });
  return res.data;
}

export async function fetchConversationDetail(
  conversationId: string,
): Promise<ApiConversationDetail> {
  const res = await apiClient.get<ApiConversationDetail>(
    `/conversations/${conversationId}`,
  );
  return res.data;
}

export async function renameConversation(
  conversationId: string,
  title: string,
): Promise<ApiConversation> {
  const res = await apiClient.patch<ApiConversation>(
    `/conversations/${conversationId}`,
    { title },
  );
  return res.data;
}

export async function deleteConversation(conversationId: string): Promise<void> {
  await apiClient.delete(`/conversations/${conversationId}`);
}

export async function exportConversation(
  conversationId: string,
  format: "markdown" | "json" = "markdown",
): Promise<void> {
  const res = await apiClient.get(`/conversations/${conversationId}/export`, {
    params: { format },
    responseType: "blob",
  });
  const ext = format === "json" ? "json" : "md";
  const disposition = (res.headers["content-disposition"] as string | undefined) || "";
  const match = disposition.match(/filename="([^"]+)"/);
  const filename = match?.[1] || `cognify-chat.${ext}`;

  const blobUrl = window.URL.createObjectURL(new Blob([res.data]));
  const link = document.createElement("a");
  link.href = blobUrl;
  link.setAttribute("download", filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(blobUrl);
}

export async function sendChatMessage(params: {
  conversationId?: string | null;
  query: string;
  documentIds?: string[] | null;
}): Promise<ApiChatResponse> {
  const res = await apiClient.post<ApiChatResponse>(
    "/chat/message",
    {
      conversation_id: params.conversationId || null,
      query: params.query,
      document_ids:
        params.documentIds && params.documentIds.length > 0 ? params.documentIds : null,
    },
    { timeout: 120000 },
  );
  return res.data;
}
