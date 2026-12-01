import { useRef, useState } from "react";
import { Link } from "@tanstack/react-router";
import {
  ArrowUp,
  ArrowRight,
  Paperclip,
  Files,
  FileText,
  Sparkles,
  ScanText,
  Layers,
  ShieldCheck,
  X,
  Plus,
  AlertCircle,
  Copy,
  Check,
  BookOpen,
  Download,
  Loader2,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { BrandMark } from "./brand";
import { useWorkspace } from "./workspace-context";
import { DocumentPicker, DocumentRows } from "./document-library";
import { getApiErrorMessage, type ApiSourceCitation } from "@/lib/api";

function normalizeMarkdown(text: string): string {
  return text
    .replace(/<svg[\s\S]*?<\/svg>/gi, "")
    .replace(/\\\|/g, "|")
    .replace(/<br\s*\/?>/gi, "  \n");
}

function groupSourcesByDocument(sources: ApiSourceCitation[]) {
  const map = new Map<string, { name: string; pages: number[]; items: ApiSourceCitation[] }>();
  for (const s of sources) {
    const key = s.document_id || s.document_name;
    if (!map.has(key)) {
      map.set(key, { name: s.document_name, pages: [], items: [] });
    }
    const g = map.get(key)!;
    if (!g.items.some((i) => i.page_number === s.page_number && i.chunk_id === s.chunk_id)) {
      g.items.push(s);
    }
    if (!g.pages.includes(s.page_number)) {
      g.pages.push(s.page_number);
    }
  }
  return Array.from(map.values()).map((g) => ({
    ...g,
    pages: g.pages.sort((a, b) => a - b),
    items: g.items.sort((a, b) => a.page_number - b.page_number),
  }));
}
const suggestions = [
  {
    icon: ScanText,
    title: "Find the big picture",
    description: "Summarize the key ideas in your documents.",
    prompt: "Summarize the key ideas and main takeaways across my selected documents.",
  },
  {
    icon: Layers,
    title: "Connect the dots",
    description: "Compare insights across multiple sources.",
    prompt: "Compare the main themes across my selected documents. Where do they agree or differ?",
  },
  {
    icon: BookOpen,
    title: "Go a little deeper",
    description: "Explore a topic, backed by your sources.",
    prompt: "Explain the most important concepts in my selected documents, with source citations.",
  },
];
export function ChatPage() {
  const {
    documents,
    selectedIds,
    toggleDocument,
    addFiles,
    conversations,
    activeId,
    isGenerating,
    sendQuestion,
    exportChat,
  } = useWorkspace();
  const [prompt, setPrompt] = useState("");
  const [pickerOpen, setPickerOpen] = useState(false);
  const [error, setError] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const active = conversations.find((chat) => chat.id === activeId);
  const selected = documents.filter((doc) => selectedIds.includes(doc.id));

  async function send() {
    if (!prompt.trim() || isGenerating) return;
    if (!documents.length) {
      setError("Add a PDF before asking a question.");
      return;
    }
    const q = prompt.trim();
    setPrompt("");
    setError("");
    try {
      await sendQuestion(q);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to generate answer."));
    }
  }
  const composer = (
    <div>
      <div className="composer">
        {selected.length > 0 && (
          <div className="flex flex-wrap gap-2 mb-3">
            {selected.map((doc) => (
              <span key={doc.id} className="file-chip">
                <FileText size={12} />
                <span className="truncate max-w-48">{doc.name}</span>
                <Button
                  size="icon"
                  variant="ghost"
                  className="size-4 text-primary"
                  title={`Remove ${doc.name} from selection`}
                  aria-label={`Deselect ${doc.name}`}
                  onClick={() => toggleDocument(doc.id)}
                >
                  <X className="size-3" />
                </Button>
              </span>
            ))}
          </div>
        )}
        <textarea
          ref={textarea}
          value={prompt}
          onChange={(event) => {
            setPrompt(event.target.value);
            if (error) setError("");
          }}
          placeholder="Ask anything about your documents…"
          aria-label="Ask about your documents"
          rows={2}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              send();
            }
          }}
        />
        <div className="composer-tools">
          <div className="flex gap-1 items-center min-w-0">
            <Button
              variant="ghost"
              size="icon"
              className="text-muted-foreground size-8"
              title="Attach PDF"
              aria-label="Attach PDF"
              onClick={() => input.current?.click()}
            >
              <Paperclip />
            </Button>
            <span className="h-4 w-px bg-border mx-1" />
            <Button
              variant="ghost"
              size="sm"
              className="text-muted-foreground font-normal text-xs px-2"
              onClick={() => setPickerOpen(true)}
            >
              <Files />
              Select documents
              {selectedIds.length > 0 && <span className="text-primary">{selectedIds.length}</span>}
              <span className="text-subtle ml-1 hidden sm:inline">⌄</span>
            </Button>
          </div>
          <Button
            size="icon"
            className="size-8 rounded-md"
            title="Send question"
            aria-label="Send question"
            disabled={!prompt.trim() || isGenerating}
            onClick={() => void send()}
          >
            {isGenerating ? <Loader2 className="animate-spin" /> : <ArrowUp />}
          </Button>
        </div>
      </div>
      <div className="composer-note">
        <ShieldCheck size={12} />
        <span>Answers grounded in your documents. Not guesswork.</span>
      </div>
      {error && (
        <div role="alert" className="flex items-start gap-2 mt-4 text-xs text-warning leading-6">
          <AlertCircle size={15} className="shrink-0 mt-1" />
          <span>{error}</span>
          <Button
            size="icon"
            variant="ghost"
            className="size-6 shrink-0 ml-auto"
            aria-label="Dismiss message"
            onClick={() => setError("")}
          >
            <X />
          </Button>
        </div>
      )}
    </div>
  );
  return (
    <div className="chat-page">
      <input
        ref={input}
        type="file"
        multiple
        accept=".pdf,application/pdf"
        hidden
        onChange={(event) => {
          void addFiles(Array.from(event.target.files ?? []));
          event.target.value = "";
        }}
      />
      {active?.messages.length ? (
        <div className="w-full max-w-3xl mx-auto px-5 sm:px-8 py-10 flex-1">
          <div className="mb-8 flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0">
              <p className="text-xs text-subtle mb-2">CONVERSATION</p>
              <h1 className="text-xl font-medium break-words">{active.title}</h1>
            </div>
            {!active.id.startsWith("temp-") && (
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  className="text-xs h-7"
                  onClick={() => void exportChat(active.id, "markdown")}
                >
                  <Download className="size-3" />
                  Export MD
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  className="text-xs h-7"
                  onClick={() => void exportChat(active.id, "json")}
                >
                  <Download className="size-3" />
                  JSON
                </Button>
              </div>
            )}
          </div>
          <div className="space-y-7 mb-10">
            {active.messages.map((message) => {
              const grouped =
                message.sources?.length ? groupSourcesByDocument(message.sources) : [];
              return (
                <div key={message.id} className="flex gap-4">
                  <div
                    className={`size-8 rounded-md shrink-0 grid place-items-center text-xs ${message.role === "user" ? "bg-secondary" : "bg-primary-soft text-primary"}`}
                  >
                    {message.role === "user" ? "You" : <Sparkles size={15} />}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex justify-between mb-2">
                      <span className="text-xs font-medium">
                        {message.role === "user" ? "You" : "Cognify"}
                      </span>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="size-6 text-subtle"
                        title="Copy message"
                        aria-label="Copy message"
                        onClick={() => {
                          void navigator.clipboard
                            .writeText(message.content)
                            .then(() => {
                              setCopiedId(message.id);
                              toast.success("Copied to clipboard.");
                            })
                            .catch(() => toast.error("Clipboard is unavailable."));
                        }}
                      >
                        {copiedId === message.id ? <Check size={12} /> : <Copy size={12} />}
                      </Button>
                    </div>
                    <div className="markdown text-sm break-words">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>
                        {normalizeMarkdown(message.content)}
                      </ReactMarkdown>
                    </div>
                    {grouped.length > 0 && (
                      <div className="mt-4 pt-3 border-t border-border space-y-2">
                        <p className="text-[11px] uppercase tracking-wider text-subtle">
                          Sources
                        </p>
                        {grouped.map((group) => {
                          const pageSummary =
                            group.pages.length <= 6
                              ? `p. ${group.pages.join(", ")}`
                              : `p. ${group.pages.slice(0, 4).join(", ")} (+${group.pages.length - 4} more)`;
                          return (
                            <details
                              key={group.name}
                              className="border border-border rounded-md px-3 py-2 bg-card/50"
                            >
                              <summary className="cursor-pointer text-xs text-primary flex items-center justify-between gap-2">
                                <span className="truncate font-medium">{group.name}</span>
                                <span className="text-[11px] text-muted-foreground shrink-0">
                                  {pageSummary}
                                </span>
                              </summary>
                              <div className="mt-2 pt-2 border-t border-border space-y-2">
                                {group.items.map((src, idx) => (
                                  <div key={`${src.chunk_id}-${idx}`} className="text-xs">
                                    <span className="font-medium text-foreground">
                                      Page {src.page_number}:
                                    </span>{" "}
                                    <span className="text-muted-foreground">{src.excerpt}</span>
                                  </div>
                                ))}
                              </div>
                            </details>
                          );
                        })}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
            {isGenerating && (
              <div className="flex gap-4">
                <div className="size-8 rounded-md shrink-0 grid place-items-center bg-primary-soft text-primary">
                  <Loader2 size={15} className="animate-spin" />
                </div>
                <div className="flex items-center text-xs text-muted-foreground">
                  Searching documents and generating grounded answer...
                </div>
              </div>
            )}
          </div>
          {composer}
        </div>
      ) : (
        <div className="chat-welcome">
          <div className="text-center">
            <div className="welcome-logo">
              <BrandMark />
            </div>
            <div className="welcome-eyebrow">TURN DOCUMENTS INTO KNOWLEDGE</div>
            <h1 className="welcome-title">What would you like to understand?</h1>
            <p className="welcome-subtitle">Ask questions across your documents.</p>
          </div>
          <div className="mt-9">{composer}</div>
          <div className="mt-10">
            <div className="flex items-center gap-2 text-[11px] text-subtle mb-3">
              <Sparkles size={13} />
              <span>A little inspiration to get started</span>
            </div>
            <div className="suggestion-grid">
              {suggestions.map((suggestion) => (
                <Button
                  key={suggestion.title}
                  variant="suggestion"
                  onClick={() => {
                    setPrompt(suggestion.prompt);
                    setError("");
                    textarea.current?.focus();
                  }}
                >
                  <suggestion.icon size={18} />
                  <span className="suggestion-title">{suggestion.title}</span>
                  <span className="suggestion-text">{suggestion.description}</span>
                </Button>
              ))}
            </div>
          </div>
          <section className="library-strip">
            <div className="flex justify-between items-center">
              <div className="flex items-center gap-2">
                <Files size={15} className="text-muted-foreground" />
                <h2 className="text-xs font-medium">Your documents</h2>
                {documents.length > 0 && (
                  <span className="text-[10px] text-subtle">{documents.length}</span>
                )}
              </div>
              <Button
                asChild
                variant="ghost"
                size="sm"
                className="text-xs text-muted-foreground h-6 px-0"
              >
                <Link to="/documents">
                  View library
                  <ArrowRight className="size-3" />
                </Link>
              </Button>
            </div>
            {documents.length ? (
              <DocumentRows compact documents={documents.slice(0, 3)} />
            ) : (
              <div className="flex items-center justify-between gap-4 mt-5">
                <div className="flex gap-3 items-center min-w-0">
                  <div className="size-9 bg-secondary/60 rounded-md grid place-items-center text-subtle shrink-0">
                    <FileText size={17} />
                  </div>
                  <div>
                    <p className="text-xs text-muted-foreground">
                      Your next insight starts with a document.
                    </p>
                    <p className="text-[11px] text-subtle mt-1">
                      Add a PDF to make it part of the conversation.
                    </p>
                  </div>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  className="text-xs shrink-0"
                  onClick={() => input.current?.click()}
                >
                  <Plus />
                  Add PDF
                </Button>
              </div>
            )}
          </section>
        </div>
      )}
      <footer className="chat-footer">
        A clearer picture starts with the right questions.
        <span className="mx-2 text-border">·</span>Cognify
      </footer>
      <DocumentPicker open={pickerOpen} onOpenChange={setPickerOpen} />
    </div>
  );
}
