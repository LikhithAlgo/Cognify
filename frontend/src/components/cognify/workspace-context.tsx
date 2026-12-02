import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { toast } from "sonner";
import {
  checkHealth,
  deleteConversation,
  deleteDocument,
  exportConversation,
  fetchConversationDetail,
  fetchConversations,
  fetchDocuments,
  generateDocumentSummary,
  getApiErrorMessage,
  getDocumentPreviewUrl,
  renameConversation,
  sendChatMessage,
  uploadDocuments,
  type ApiSourceCitation,
} from "@/lib/api";
import { validatePdf } from "@/lib/documents";

export interface WorkspaceDocument {
  id: string;
  name: string;
  size: number;
  totalPages: number;
  chunkCount: number;
  summary: string | null;
  status: string;
  addedAt: string;
  url: string;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: ApiSourceCitation[];
}

export interface Conversation {
  id: string;
  title: string;
  documentIds: string[];
  messageCount: number;
  messages: Message[];
  updatedAt: string;
}

export type BackendStatus = "checking" | "connected" | "disconnected";

interface WorkspaceValue {
  documents: WorkspaceDocument[];
  selectedIds: string[];
  conversations: Conversation[];
  activeId: string | null;
  theme: "dark" | "light";
  backendStatus: BackendStatus;
  backendVersion: string | null;
  loadingDocuments: boolean;
  isGenerating: boolean;
  setTheme: (theme: "dark" | "light") => void;
  refreshBackend: () => Promise<void>;
  refreshDocuments: () => Promise<void>;
  addFiles: (files: File[]) => Promise<void>;
  removeDocument: (id: string) => Promise<void>;
  summarizeDocument: (id: string) => Promise<string>;
  toggleDocument: (id: string) => void;
  newChat: () => void;
  openChat: (id: string) => Promise<void>;
  sendQuestion: (question: string) => Promise<void>;
  renameChat: (id: string, title: string) => Promise<void>;
  deleteChat: (id: string) => Promise<void>;
  exportChat: (id: string, format: "markdown" | "json") => Promise<void>;
  clearChats: () => Promise<void>;
}

const WorkspaceContext = createContext<WorkspaceValue | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [documents, setDocuments] = useState<WorkspaceDocument[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [backendStatus, setBackendStatus] = useState<BackendStatus>("checking");
  const [backendVersion, setBackendVersion] = useState<string | null>(null);
  const [loadingDocuments, setLoadingDocuments] = useState(true);
  const [isGenerating, setIsGenerating] = useState(false);

  useEffect(() => {
    document.documentElement.dataset["theme"] = theme;
  }, [theme]);

  const refreshDocuments = useCallback(async () => {
    setLoadingDocuments(true);
    try {
      const data = await fetchDocuments(0, 100);
      const mapped: WorkspaceDocument[] = (data.documents || []).map((doc) => ({
        id: doc.id,
        name: doc.filename,
        size: doc.file_size,
        totalPages: doc.total_pages,
        chunkCount: doc.chunk_count,
        summary: doc.summary,
        status: doc.status,
        addedAt: doc.created_at,
        url: getDocumentPreviewUrl(doc.id),
      }));
      setDocuments(mapped);
    } catch {
      // Handled by backendStatus
    } finally {
      setLoadingDocuments(false);
    }
  }, []);

  const refreshConversations = useCallback(async () => {
    try {
      const list = await fetchConversations(50);
      setConversations((prev) =>
        list.map((c) => {
          const existing = prev.find((p) => p.id === c.id);
          return {
            id: c.id,
            title: c.title,
            documentIds: c.document_ids || [],
            messageCount: c.message_count ?? existing?.messages.length ?? 0,
            messages: existing?.messages ?? [],
            updatedAt: c.updated_at,
          };
        }),
      );
    } catch {
      // Non-blocking when offline
    }
  }, []);

  const refreshBackend = useCallback(async (silent = false) => {
    if (!silent) setBackendStatus("checking");
    try {
      const health = await checkHealth();
      if (health.status === "ok") {
        setBackendStatus("connected");
        setBackendVersion(health.version || null);
        await Promise.all([refreshDocuments(), refreshConversations()]);
      } else {
        setBackendStatus("disconnected");
        setBackendVersion(null);
      }
    } catch {
      setBackendStatus("disconnected");
      setBackendVersion(null);
      setLoadingDocuments(false);
    }
  }, [refreshConversations, refreshDocuments]);

  useEffect(() => {
    void refreshBackend(false);
  }, [refreshBackend]);

  // Auto-retry connection every 5s if backend is disconnected (silent background probe)
  useEffect(() => {
    if (backendStatus !== "disconnected") return;
    const timer = window.setInterval(() => {
      void refreshBackend(true);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [backendStatus, refreshBackend]);

  async function addFiles(files: File[]) {
    const validFiles: File[] = [];
    for (const file of files) {
      if (!validatePdf(file)) {
        toast.error(`${file.name}: please choose a PDF file.`);
        continue;
      }
      const signature = new TextDecoder().decode(await file.slice(0, 5).arrayBuffer());
      if (signature !== "%PDF-") {
        toast.error(`${file.name}: this file is not a valid PDF.`);
        continue;
      }
      validFiles.push(file);
    }

    if (!validFiles.length) return;

    try {
      const report = await uploadDocuments(validFiles);
      const uploadedIds: string[] = [];

      for (const item of report.results) {
        if (item.status === "uploaded" && item.document) {
          uploadedIds.push(item.document.id);
          toast.success(
            `${item.filename} indexed (${item.document.total_pages} pages, ${item.document.chunk_count} chunks).`,
          );
        } else if (item.status === "duplicate") {
          toast.info(item.error || `${item.filename} is already in your library.`);
        } else {
          toast.error(item.error || `Failed to process ${item.filename}.`);
        }
      }

      await refreshDocuments();
      if (uploadedIds.length > 0) {
        setSelectedIds((prev) => Array.from(new Set([...prev, ...uploadedIds])));
      }
    } catch (err) {
      toast.error(getApiErrorMessage(err, "Failed to upload PDF(s)."));
    }
  }

  async function removeDocument(id: string) {
    try {
      await deleteDocument(id);
      setDocuments((prev) => prev.filter((item) => item.id !== id));
      setSelectedIds((prev) => prev.filter((item) => item !== id));
      toast.success("Document removed.");
    } catch (err) {
      toast.error(getApiErrorMessage(err, "Failed to remove document."));
    }
  }

  async function summarizeDocument(id: string): Promise<string> {
    const res = await generateDocumentSummary(id);
    setDocuments((prev) =>
      prev.map((d) => (d.id === id ? { ...d, summary: res.summary } : d)),
    );
    return res.summary;
  }

  async function openChat(id: string) {
    setActiveId(id);
    try {
      const detail = await fetchConversationDetail(id);
      const mappedMessages: Message[] = (detail.messages || []).map((m) => ({
        id: m.id,
        role: m.role,
        content: m.content,
        sources: m.sources ?? [],
      }));
      setConversations((prev) => {
        const exists = prev.some((c) => c.id === detail.id);
        const updated: Conversation = {
          id: detail.id,
          title: detail.title,
          documentIds: detail.document_ids || [],
          messageCount: mappedMessages.length,
          messages: mappedMessages,
          updatedAt: detail.updated_at,
        };
        return exists
          ? prev.map((c) => (c.id === detail.id ? updated : c))
          : [updated, ...prev];
      });
      if (detail.document_ids?.length) {
        setSelectedIds(detail.document_ids);
      }
    } catch (err) {
      toast.error(getApiErrorMessage(err, "Failed to load conversation."));
    }
  }

  async function sendQuestion(question: string) {
    const trimmed = question.trim();
    if (!trimmed || isGenerating) return;

    const tempUserId = crypto.randomUUID();
    const tempConvId = activeId ?? `temp-${tempUserId}`;
    const now = new Date().toISOString();

    const userMsg: Message = { id: tempUserId, role: "user", content: trimmed };

    if (activeId) {
      setConversations((prev) =>
        prev.map((c) =>
          c.id === activeId
            ? { ...c, messages: [...c.messages, userMsg], updatedAt: now }
            : c,
        ),
      );
    } else {
      setActiveId(tempConvId);
      setConversations((prev) => [
        {
          id: tempConvId,
          title: trimmed.slice(0, 60),
          documentIds: selectedIds,
          messageCount: 1,
          messages: [userMsg],
          updatedAt: now,
        },
        ...prev,
      ]);
    }

    setIsGenerating(true);
    try {
      const data = await sendChatMessage({
        conversationId: activeId && !activeId.startsWith("temp-") ? activeId : null,
        query: trimmed,
        documentIds: selectedIds.length > 0 ? selectedIds : null,
      });

      const assistantMsg: Message = {
        id: data.message_id || crypto.randomUUID(),
        role: "assistant",
        content: data.answer,
        sources: data.sources || [],
      };

      const realConvId = data.conversation_id;
      setActiveId(realConvId);
      setConversations((prev) => {
        const targetId = activeId ?? tempConvId;
        const found = prev.find((c) => c.id === targetId || c.id === realConvId);
        const nextMsgs = [...(found?.messages ?? [userMsg]), assistantMsg];
        const nextConv: Conversation = {
          id: realConvId,
          title: data.conversation_title || found?.title || trimmed.slice(0, 60),
          documentIds: found?.documentIds ?? selectedIds,
          messageCount: nextMsgs.length,
          messages: nextMsgs,
          updatedAt: new Date().toISOString(),
        };
        const withoutOld = prev.filter((c) => c.id !== targetId && c.id !== realConvId);
        return [nextConv, ...withoutOld];
      });
    } catch (err) {
      const errText = getApiErrorMessage(err, "Failed to generate answer.");
      toast.error(errText);
      // Roll back optimistic temp conversation if initial turn failed
      if (!activeId || activeId.startsWith("temp-")) {
        setConversations((prev) => prev.filter((c) => c.id !== tempConvId));
        setActiveId(null);
      }
      throw err;
    } finally {
      setIsGenerating(false);
    }
  }

  async function renameChat(id: string, title: string) {
    try {
      const updated = await renameConversation(id, title);
      setConversations((prev) =>
        prev.map((c) => (c.id === id ? { ...c, title: updated.title } : c)),
      );
      toast.success("Conversation renamed.");
    } catch (err) {
      toast.error(getApiErrorMessage(err, "Failed to rename conversation."));
    }
  }

  async function deleteChat(id: string) {
    try {
      await deleteConversation(id);
      setConversations((prev) => prev.filter((c) => c.id !== id));
      if (activeId === id) setActiveId(null);
      toast.success("Conversation deleted.");
    } catch (err) {
      toast.error(getApiErrorMessage(err, "Failed to delete conversation."));
    }
  }

  async function exportChat(id: string, format: "markdown" | "json") {
    try {
      await exportConversation(id, format);
      toast.success(`Exported as ${format.toUpperCase()}.`);
    } catch (err) {
      toast.error(getApiErrorMessage(err, "Failed to export conversation."));
    }
  }

  async function clearChats() {
    const ids = conversations.map((c) => c.id).filter((id) => !id.startsWith("temp-"));
    for (const id of ids) {
      try {
        await deleteConversation(id);
      } catch {
        // continue
      }
    }
    setConversations([]);
    setActiveId(null);
    toast.success("All conversations cleared.");
  }

  const value: WorkspaceValue = {
    documents,
    selectedIds,
    conversations,
    activeId,
    theme,
    backendStatus,
    backendVersion,
    loadingDocuments,
    isGenerating,
    setTheme,
    refreshBackend,
    refreshDocuments,
    addFiles,
    removeDocument,
    summarizeDocument,
    toggleDocument: (id) =>
      setSelectedIds((prev) =>
        prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
      ),
    newChat: () => setActiveId(null),
    openChat,
    sendQuestion,
    renameChat,
    deleteChat,
    exportChat,
    clearChats,
  };

  return (
    <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("WorkspaceProvider is required");
  return value;
}
