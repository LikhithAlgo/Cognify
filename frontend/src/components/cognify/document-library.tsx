import { useRef, useState } from "react";
import {
  Upload,
  FileText,
  Search,
  ArrowUpRight,
  Trash2,
  MessageSquare,
  Check,
  CloudUpload,
  FolderOpen,
  AlignLeft,
  Loader2,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { toast } from "sonner";
import { useNavigate } from "@tanstack/react-router";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { formatFileSize } from "@/lib/documents";
import { useWorkspace, type WorkspaceDocument } from "./workspace-context";

export function DocumentPicker({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { documents, selectedIds, toggleDocument, addFiles } = useWorkspace();
  const [search, setSearch] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const filtered = documents.filter((doc) => doc.name.toLowerCase().includes(search.toLowerCase()));
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Select documents</DialogTitle>
          <DialogDescription>
            Choose the PDFs you want to include in this conversation.
          </DialogDescription>
        </DialogHeader>
        <div className="relative">
          <Search className="absolute left-3 top-3 text-subtle size-4" />
          <input
            aria-label="Search documents to select"
            placeholder="Search your documents…"
            className="w-full bg-card border border-border rounded-md pl-9 pr-3 py-2.5"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        <div className="max-h-72 overflow-y-auto">
          {filtered.map((doc) => (
            <label
              key={doc.id}
              className="flex items-center gap-3 py-3 border-b border-border cursor-pointer"
            >
              <input
                type="checkbox"
                checked={selectedIds.includes(doc.id)}
                onChange={() => toggleDocument(doc.id)}
                className="accent-primary size-4"
              />
              <FileText className="text-primary size-5 shrink-0" />
              <span className="flex-1 min-w-0 truncate">{doc.name}</span>
              <span className="text-xs text-subtle">{formatFileSize(doc.size)}</span>
            </label>
          ))}
          {!filtered.length && (
            <div className="py-9 text-center">
              <FolderOpen className="text-subtle mx-auto mb-3" />
              <p className="text-muted-foreground text-sm">
                {documents.length
                  ? "No matching documents"
                  : "Your library is ready for its first PDF."}
              </p>
            </div>
          )}
        </div>
        <input
          ref={fileRef}
          type="file"
          accept=".pdf,application/pdf"
          multiple
          hidden
          onChange={(event) => {
            void addFiles(Array.from(event.target.files ?? []));
            event.target.value = "";
          }}
        />
        <DialogFooter>
          <Button variant="outline" onClick={() => fileRef.current?.click()}>
            <Upload />
            Add PDFs
          </Button>
          <Button onClick={() => onOpenChange(false)}>
            <Check />
            Done{selectedIds.length > 0 ? ` · ${selectedIds.length} selected` : ""}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
export function DocumentRows({
  documents,
  compact = false,
}: {
  documents: WorkspaceDocument[];
  compact?: boolean;
}) {
  const { selectedIds, toggleDocument, removeDocument, summarizeDocument } = useWorkspace();
  const [preview, setPreview] = useState<WorkspaceDocument | null>(null);
  const [deleteId, setDeleteId] = useState<string | null>(null);
  const [summaryDoc, setSummaryDoc] = useState<{ name: string; text: string } | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);

  async function openSummary(doc: WorkspaceDocument) {
    setSummaryDoc({ name: doc.name, text: doc.summary || "" });
    if (doc.summary) return;
    setSummaryLoading(true);
    try {
      const text = await summarizeDocument(doc.id);
      setSummaryDoc({ name: doc.name, text });
    } catch {
      toast.error("Failed to generate summary.");
      setSummaryDoc(null);
    } finally {
      setSummaryLoading(false);
    }
  }

  return (
    <>
      <div>
        {documents.map((doc) => (
          <div key={doc.id} className="document-row">
            {!compact && (
              <input
                type="checkbox"
                aria-label={`Select ${doc.name}`}
                checked={selectedIds.includes(doc.id)}
                onChange={() => toggleDocument(doc.id)}
                className="size-4 accent-primary shrink-0"
              />
            )}
            <div className="pdf-icon">
              <FileText size={19} />
            </div>
            <div className="flex-1 min-w-0">
              <Button
                variant="link"
                className="h-auto p-0 text-foreground max-w-full font-medium justify-start"
                onClick={() => setPreview(doc)}
              >
                <span className="truncate">{doc.name}</span>
              </Button>
              <p className="text-[11px] text-subtle mt-1">
                {formatFileSize(doc.size)}
                <span className="mx-2">·</span>
                {doc.totalPages} pages · {doc.chunkCount} chunks
                <span className="mx-2">·</span>
                {new Date(doc.addedAt).toLocaleDateString("en-US", {
                  month: "short",
                  day: "numeric",
                })}
              </p>
            </div>
            <span className="status-badge hidden sm:inline-flex capitalize">
              {doc.status}
            </span>
            {!compact && doc.status === "ready" && (
              <Button
                variant="ghost"
                size="icon"
                className="text-muted-foreground size-8"
                title="AI Summary"
                aria-label={`Summarize ${doc.name}`}
                onClick={() => void openSummary(doc)}
              >
                <AlignLeft />
              </Button>
            )}
            <Button
              variant="ghost"
              size="icon"
              className="text-muted-foreground size-8"
              title="Preview PDF"
              aria-label={`Preview ${doc.name}`}
              onClick={() => setPreview(doc)}
            >
              <ArrowUpRight />
            </Button>
            {!compact && (
              <Button
                variant="ghost"
                size="icon"
                className="text-subtle size-8"
                title="Delete PDF"
                aria-label={`Delete ${doc.name}`}
                onClick={() => setDeleteId(doc.id)}
              >
                <Trash2 />
              </Button>
            )}
          </div>
        ))}
      </div>
      <Dialog
        open={preview !== null}
        onOpenChange={(open) => {
          if (!open) setPreview(null);
        }}
      >
        <DialogContent className="max-w-4xl">
          <DialogHeader>
            <DialogTitle className="pr-6 break-words">{preview?.name}</DialogTitle>
            <DialogDescription>Local PDF preview · available for this session</DialogDescription>
          </DialogHeader>
          {preview && (
            <>
              <object
                data={preview.url}
                type="application/pdf"
                className="w-full h-[65dvh] rounded-md bg-secondary"
              >
                <div className="h-full grid place-items-center text-center p-5">
                  <div>
                    <FileText className="mx-auto mb-3 text-primary" />
                    <p className="text-muted-foreground mb-4">
                      Open your PDF in a new tab to view it.
                    </p>
                    <Button asChild variant="outline">
                      <a href={preview.url} target="_blank" rel="noreferrer">
                        Open PDF
                        <ArrowUpRight />
                      </a>
                    </Button>
                  </div>
                </div>
              </object>
              <Button asChild variant="outline" className="justify-self-end">
                <a href={preview.url} target="_blank" rel="noreferrer">
                  Open in new tab
                  <ArrowUpRight />
                </a>
              </Button>
            </>
          )}
        </DialogContent>
      </Dialog>
      <Dialog
        open={deleteId !== null}
        onOpenChange={(open) => {
          if (!open) setDeleteId(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Remove this document?</DialogTitle>
            <DialogDescription>
              This removes the PDF from your local library and any document selections. Your
              original file is not affected.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteId(null)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              onClick={() => {
                if (deleteId) void removeDocument(deleteId);
                setDeleteId(null);
              }}
            >
              Remove document
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog
        open={summaryDoc !== null}
        onOpenChange={(open) => {
          if (!open) setSummaryDoc(null);
        }}
      >
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle className="pr-6 break-words">
              Summary · {summaryDoc?.name}
            </DialogTitle>
            <DialogDescription>
              Full-document summary generated from indexed chunks
            </DialogDescription>
          </DialogHeader>
          <div className="max-h-[60dvh] overflow-y-auto pr-1">
            {summaryLoading ? (
              <div className="flex items-center justify-center gap-2 py-10 text-xs text-muted-foreground">
                <Loader2 className="size-4 animate-spin text-primary" />
                <span>Generating comprehensive summary...</span>
              </div>
            ) : (
              <div className="markdown text-sm">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {summaryDoc?.text || ""}
                </ReactMarkdown>
              </div>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
export function DocumentsPage() {
  const { documents, selectedIds, addFiles } = useWorkspace();
  const [search, setSearch] = useState("");
  const [dragging, setDragging] = useState(false);
  const [adding, setAdding] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  async function upload(files: File[]) {
    setAdding(true);
    try {
      await addFiles(files);
    } finally {
      setAdding(false);
    }
  }
  const filtered = documents.filter((doc) => doc.name.toLowerCase().includes(search.toLowerCase()));
  return (
    <div className="page-content">
      <div className="flex items-start justify-between gap-4 mb-8">
        <div>
          <h1 className="section-heading">Documents</h1>
          <p className="section-description">Manage and explore your uploaded documents.</p>
        </div>
        <Button onClick={() => input.current?.click()} size="sm">
          <PlusUpload />
          Add PDFs
        </Button>
      </div>
      <input
        ref={input}
        aria-label="Upload PDFs"
        type="file"
        accept=".pdf,application/pdf"
        multiple
        hidden
        onChange={(event) => {
          void upload(Array.from(event.target.files ?? []));
          event.target.value = "";
        }}
      />
      <div
        className={`upload-zone ${dragging ? "dragging" : ""}`}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          void upload(Array.from(event.dataTransfer.files));
        }}
      >
        <div className="upload-icon">
          <CloudUpload size={22} />
        </div>
        <h2 className="font-medium mb-2">
          {adding ? "Reading your PDFs…" : "Drop your PDFs here"}
        </h2>
        <p className="text-xs text-muted-foreground mb-5">
          Bring your research, reports, and ideas together.
        </p>
        <Button
          variant="outline"
          size="sm"
          disabled={adding}
          onClick={() => input.current?.click()}
        >
          <Upload />
          Browse files
        </Button>
        <p className="text-[11px] text-subtle mt-4">PDF files only · Multiple files supported</p>
      </div>
      <div className="flex flex-wrap justify-between items-center gap-4 mt-9 mb-4">
        <h2 className="font-medium">
          Your library{" "}
          <span className="text-xs text-subtle ml-2">
            {documents.length} document{documents.length === 1 ? "" : "s"}
          </span>
        </h2>
        <div className="relative w-full sm:w-60">
          <Search size={15} className="text-subtle absolute left-3 top-3" />
          <input
            aria-label="Search library"
            className="w-full pl-9 pr-3 py-2.5 bg-card rounded-md border border-border text-xs"
            placeholder="Search documents…"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
      </div>
      {filtered.length > 0 ? (
        <DocumentRows documents={filtered} />
      ) : (
        <div className="empty-library">
          <FilesEmpty />
          <h3 className="text-sm font-medium mt-5 mb-2">
            {search ? "No documents found" : "A fresh start for your knowledge"}
          </h3>
          <p className="text-xs text-muted-foreground max-w-xs leading-6">
            {search
              ? "Try a different filename."
              : "Add your first PDF to start building your document library."}
          </p>
        </div>
      )}
      {selectedIds.length > 0 && (
        <div className="flex items-center justify-between border-t border-border pt-5 mt-6">
          <span className="text-xs text-muted-foreground">
            {selectedIds.length} document{selectedIds.length === 1 ? "" : "s"} selected
          </span>
          <Button size="sm" onClick={() => void navigate({ to: "/" })}>
            <MessageSquare />
            Chat with documents
          </Button>
        </div>
      )}
      <p className="text-[11px] text-subtle mt-6 leading-5">
        Files are kept in this browser session. Document processing and permanent storage will be
        available when your service is connected.
      </p>
    </div>
  );
}
function PlusUpload() {
  return <Upload size={16} />;
}
function FilesEmpty() {
  return (
    <div className="relative text-subtle">
      <FileText size={35} strokeWidth={1.25} />
      <span className="absolute -bottom-1 -right-2 bg-background rounded-full p-1">
        <Search size={15} />
      </span>
    </div>
  );
}
