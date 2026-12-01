import { Link, useNavigate } from "@tanstack/react-router";
import {
  Files,
  MessageSquare,
  Clock3,
  Workflow,
  Upload,
  Plus,
  ArrowRight,
  FileText,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { useWorkspace } from "./workspace-context";
import { DocumentRows } from "./document-library";
export function DashboardPage() {
  const { documents, conversations, openChat, newChat, backendStatus, backendVersion } =
    useWorkspace();
  const navigate = useNavigate();
  const totalPages = documents.reduce((sum, d) => sum + (d.totalPages || 0), 0);
  const totalChunks = documents.reduce((sum, d) => sum + (d.chunkCount || 0), 0);
  const stats = [
    {
      icon: Files,
      label: "Total documents",
      value: documents.length,
      note: `${totalPages} total pages`,
    },
    {
      icon: MessageSquare,
      label: "Conversations",
      value: conversations.length,
      note: "Saved in SQLite",
    },
    {
      icon: Clock3,
      label: "Indexed chunks",
      value: totalChunks,
      note: "Stored in ChromaDB",
    },
    {
      icon: Workflow,
      label: "Backend API",
      value: backendStatus === "connected" ? "Online" : backendStatus === "checking" ? "..." : "Offline",
      note:
        backendStatus === "connected"
          ? `FastAPI${backendVersion ? ` v${backendVersion}` : ""} ready`
          : "Check Uvicorn on port 8000",
    },
  ];
  return (
    <div className="page-content">
      <div className="flex justify-between items-start gap-4 mb-9">
        <div>
          <p className="text-xs text-subtle mb-2">YOUR KNOWLEDGE WORKSPACE</p>
          <h1 className="section-heading">A little more clarity.</h1>
          <p className="section-description">Your documents and conversations, in one place.</p>
        </div>
        <Button
          size="sm"
          onClick={() => {
            newChat();
            void navigate({ to: "/" });
          }}
        >
          <Plus />
          New chat
        </Button>
      </div>
      <div className="stat-grid">
        {stats.map((stat) => (
          <div key={stat.label} className="stat-item">
            <div className="flex justify-between text-xs text-muted-foreground items-center">
              <span>{stat.label}</span>
              <stat.icon size={16} className="text-subtle" />
            </div>
            <div className="stat-value">{stat.value}</div>
            <p className="text-[11px] text-subtle">{stat.note}</p>
          </div>
        ))}
      </div>
      <section className="mt-10 pb-8 border-b border-border">
        <h2 className="text-sm font-medium mb-4">Pick up where you left off</h2>
        <div className="flex flex-wrap gap-3">
          <Button asChild variant="outline">
            <Link to="/documents">
              <Upload />
              Upload documents
            </Link>
          </Button>
          <Button
            variant="outline"
            onClick={() => {
              newChat();
              void navigate({ to: "/" });
            }}
          >
            <MessageSquare />
            Start a conversation
          </Button>
          <Button asChild variant="ghost" className="text-muted-foreground">
            <Link to="/documents">
              Browse library
              <ArrowRight />
            </Link>
          </Button>
        </div>
      </section>
      <div className="grid lg:grid-cols-2 gap-10 mt-9">
        <section>
          <div className="flex justify-between items-center mb-5">
            <h2 className="text-sm font-medium">Recent documents</h2>
            <Button asChild variant="ghost" size="sm" className="text-xs text-muted-foreground">
              <Link to="/documents">
                View all
                <ArrowRight />
              </Link>
            </Button>
          </div>
          {documents.length ? (
            <DocumentRows compact documents={documents.slice(0, 5)} />
          ) : (
            <div className="py-14 text-center">
              <FileText size={25} strokeWidth={1.25} className="text-subtle mx-auto mb-4" />
              <h3 className="text-xs text-muted-foreground">No documents just yet</h3>
              <p className="text-[11px] text-subtle mt-2">Make room for your next big idea.</p>
              <Button asChild variant="link" size="sm" className="mt-4 text-xs">
                <Link to="/documents">
                  Add your first PDF
                  <ArrowRight />
                </Link>
              </Button>
            </div>
          )}
        </section>
        <section>
          <h2 className="text-sm font-medium mb-5 h-8 flex items-center">Recent conversations</h2>
          {conversations.length ? (
            conversations.slice(0, 6).map((chat) => (
              <Button
                key={chat.id}
                variant="ghost"
                className="w-full h-auto justify-start py-4 border-b border-border rounded-none"
                onClick={() => {
                  openChat(chat.id);
                  void navigate({ to: "/" });
                }}
              >
                <MessageSquare className="text-subtle" />
                <div className="text-left min-w-0 flex-1">
                  <p className="truncate text-xs">{chat.title}</p>
                  <p className="text-[11px] text-subtle mt-1 font-normal">
                    {chat.messages.length} question{chat.messages.length === 1 ? "" : "s"} · Draft
                  </p>
                </div>
                <ArrowRight className="text-subtle" />
              </Button>
            ))
          ) : (
            <div className="py-14 text-center">
              <MessageSquare size={25} strokeWidth={1.25} className="text-subtle mx-auto mb-4" />
              <h3 className="text-xs text-muted-foreground">
                Good questions lead to great insights
              </h3>
              <p className="text-[11px] text-subtle mt-2">
                Your recent conversations will appear here.
              </p>
              <Button
                variant="link"
                size="sm"
                className="mt-4 text-xs"
                onClick={() => {
                  newChat();
                  void navigate({ to: "/" });
                }}
              >
                Ask your first question
                <ArrowRight />
              </Button>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
