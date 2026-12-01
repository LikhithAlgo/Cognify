import { useState, type ReactNode } from "react";
import { Link, useRouterState, useNavigate } from "@tanstack/react-router";
import {
  LayoutDashboard,
  Files,
  MessageSquare,
  Plus,
  PanelLeftClose,
  PanelLeftOpen,
  ChevronDown,
  Settings,
  Menu,
  MoreHorizontal,
  Pencil,
  Trash2,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { BrandMark } from "./brand";
import { useWorkspace } from "./workspace-context";
const nav = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/documents", label: "Documents", icon: Files },
  { to: "/", label: "AI Chat", icon: MessageSquare },
] as const;
export function WorkspaceShell({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [manageId, setManageId] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const pathname = useRouterState({ select: (state) => state.location.pathname });
  const navigate = useNavigate();
  const {
    conversations,
    activeId,
    newChat,
    openChat,
    renameChat,
    deleteChat,
    documents,
    backendStatus,
    backendVersion,
    refreshBackend,
  } = useWorkspace();
  const pageTitle = nav.find((item) => item.to === pathname)?.label ?? "Settings";
  function startNew() {
    newChat();
    setMobileOpen(false);
    void navigate({ to: "/" });
  }
  return (
    <div className="workspace">
      {mobileOpen && (
        <div className="mobile-backdrop" onClick={() => setMobileOpen(false)} aria-hidden="true" />
      )}
      <aside
        className={`workspace-sidebar ${collapsed && !mobileOpen ? "collapsed" : ""} ${mobileOpen ? "mobile-open" : ""}`}
        aria-label="Main navigation"
      >
        <Link
          to="/"
          className="brand"
          onClick={() => setMobileOpen(false)}
          aria-label="Cognify home"
        >
          <BrandMark />
          {(!collapsed || mobileOpen) && (
            <span>
              Cognify<span className="text-primary">.</span>
            </span>
          )}
        </Link>
        <Button
          variant="outline"
          className="mt-8 w-full justify-center gap-2 border-border bg-secondary/40"
          onClick={startNew}
          title="New chat"
        >
          <Plus />
          {(!collapsed || mobileOpen) && <span>New chat</span>}
        </Button>
        <div className="mt-9 mb-3 px-3">
          {(!collapsed || mobileOpen) && <div className="nav-label">Workspace</div>}
        </div>
        <nav className="space-y-1">
          {nav.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              className={`nav-item ${pathname === item.to ? "active" : ""}`}
              title={item.label}
              onClick={() => setMobileOpen(false)}
            >
              <item.icon />
              {(!collapsed || mobileOpen) && (
                <>
                  <span>{item.label}</span>
                  {pathname === item.to && <span className="nav-active-dot" />}
                  {item.to === "/documents" && documents.length > 0 && (
                    <span className="ml-auto text-xs">{documents.length}</span>
                  )}
                </>
              )}
            </Link>
          ))}
        </nav>
        {(!collapsed || mobileOpen) && (
          <div className="mt-9 flex-1 min-h-0 overflow-y-auto">
            <div className="flex items-center justify-between px-3 mb-3">
              <span className="nav-label">Recent chats</span>
              <MessageSquare size={12} className="text-subtle" />
            </div>
            {conversations.length ? (
              conversations.slice(0, 12).map((chat) => (
                <div key={chat.id} className="flex items-center group">
                  <Button
                    variant="ghost"
                    className={`justify-start min-w-0 flex-1 px-3 text-xs font-normal ${activeId === chat.id && pathname === "/" ? "text-primary" : "text-muted-foreground"}`}
                    onClick={() => {
                      void openChat(chat.id);
                      setMobileOpen(false);
                      void navigate({ to: "/" });
                    }}
                  >
                    <MessageSquare className="size-3.5" />
                    <span className="truncate">{chat.title}</span>
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-7 text-subtle"
                    aria-label={`Manage ${chat.title}`}
                    title="Manage conversation"
                    onClick={() => {
                      setManageId(chat.id);
                      setTitle(chat.title);
                      setConfirmDelete(false);
                    }}
                  >
                    <MoreHorizontal />
                  </Button>
                </div>
              ))
            ) : (
              <p className="text-xs text-subtle px-3 leading-6">
                A little curiosity goes a long way.
                <br />
                Your conversations will live here.
              </p>
            )}
          </div>
        )}
        <div className="mt-auto pt-8">
          {(!collapsed || mobileOpen) && (
            <div className="border border-border rounded-md px-3 py-3 mb-4">
              <div className="flex justify-between items-center text-xs">
                <span className="flex items-center gap-1.5 text-muted-foreground">
                  <span
                    className={`size-2 rounded-full ${
                      backendStatus === "connected"
                        ? "bg-success"
                        : backendStatus === "checking"
                          ? "bg-primary animate-pulse"
                          : "bg-destructive"
                    }`}
                  />
                  {backendStatus === "connected"
                    ? `API Connected${backendVersion ? ` v${backendVersion}` : ""}`
                    : backendStatus === "checking"
                      ? "Connecting..."
                      : "API Disconnected"}
                </span>
                <span className="text-subtle">{documents.length} PDFs</span>
              </div>
              {backendStatus === "disconnected" && (
                <button
                  type="button"
                  onClick={() => void refreshBackend()}
                  className="text-[11px] text-primary hover:underline mt-2"
                >
                  Retry connection
                </button>
              )}
              {backendStatus !== "disconnected" && (
                <p className="text-[10px] text-subtle mt-2">Your knowledge, all in one place.</p>
              )}
            </div>
          )}
          <Link
            to="/settings"
            className={`nav-item ${pathname === "/settings" ? "active" : ""}`}
            title="Settings"
            onClick={() => setMobileOpen(false)}
          >
            <Settings />
            {(!collapsed || mobileOpen) && <span>Settings</span>}
          </Link>
          <div className="border-t border-border mt-4 pt-4">
            <Link
              to="/settings"
              className="flex items-center gap-3 px-2"
              onClick={() => setMobileOpen(false)}
              title="Workspace profile"
            >
              <div className="size-8 rounded-full bg-secondary grid place-items-center text-xs font-medium shrink-0">
                P
              </div>
              {(!collapsed || mobileOpen) && (
                <>
                  <div className="flex-1">
                    <p className="text-xs font-medium">Personal workspace</p>
                    <p className="text-[10px] text-subtle mt-0.5">Local session</p>
                  </div>
                  <ChevronDown size={13} className="text-subtle" />
                </>
              )}
            </Link>
          </div>
        </div>
        {mobileOpen && (
          <Button
            variant="ghost"
            size="icon"
            className="absolute top-7 right-3 md:hidden"
            aria-label="Close navigation"
            onClick={() => setMobileOpen(false)}
          >
            <X />
          </Button>
        )}
      </aside>
      <main className={`workspace-main ${collapsed ? "collapsed" : ""}`}>
        <header className="workspace-header">
          <div className="header-title">
            <Button
              variant="ghost"
              size="icon"
              className="text-muted-foreground hidden md:inline-flex -ml-2"
              title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              onClick={() => setCollapsed((previous) => !previous)}
            >
              {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="md:hidden text-muted-foreground -ml-2"
              aria-label="Open navigation"
              onClick={() => setMobileOpen(true)}
            >
              <Menu />
            </Button>
            <span className="header-path">Workspace</span>
            <span className="header-path">/</span>
            <span className="text-[13px] font-medium">{pageTitle}</span>
            {pathname === "/" && (
              <span className="status-badge hidden sm:inline-flex ml-1">
                <span className="size-1 rounded-full bg-primary" />
                Document intelligence
              </span>
            )}
          </div>
          <Button
            variant="ghost"
            size="sm"
            className="text-muted-foreground text-xs"
            onClick={startNew}
          >
            <Plus />
            New conversation
          </Button>
        </header>
        {children}
      </main>
      <Dialog
        open={manageId !== null}
        onOpenChange={(open) => {
          if (!open) setManageId(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {confirmDelete ? "Delete conversation?" : "Manage conversation"}
            </DialogTitle>
            <DialogDescription>
              {confirmDelete
                ? "This conversation will be permanently removed from this session."
                : "Give this conversation a name that is easy to find."}
            </DialogDescription>
          </DialogHeader>
          {!confirmDelete && (
            <input
              aria-label="Conversation name"
              className="border border-border rounded-md px-3 py-2 bg-card"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              maxLength={100}
            />
          )}
          <DialogFooter>
            {confirmDelete ? (
              <>
                <Button variant="outline" onClick={() => setConfirmDelete(false)}>
                  Cancel
                </Button>
                <Button
                  variant="destructive"
                  onClick={() => {
                    if (manageId) void deleteChat(manageId);
                    setManageId(null);
                  }}
                >
                  Delete conversation
                </Button>
              </>
            ) : (
              <>
                <Button
                  variant="ghost"
                  className="text-destructive mr-auto"
                  onClick={() => setConfirmDelete(true)}
                >
                  <Trash2 />
                  Delete
                </Button>
                <Button
                  disabled={!title.trim()}
                  onClick={() => {
                    if (manageId) void renameChat(manageId, title);
                    setManageId(null);
                  }}
                >
                  <Pencil />
                  Save name
                </Button>
              </>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
