import { useState } from "react";
import { UserRound, Sun, Moon, Server, Trash2, Info, Check } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { useWorkspace } from "./workspace-context";
export function SettingsPage() {
  const { theme, setTheme, conversations, clearChats } = useWorkspace();
  const [clearOpen, setClearOpen] = useState(false);
  return (
    <div className="page-content max-w-4xl">
      <h1 className="section-heading">Settings</h1>
      <p className="section-description mb-9">A workspace that feels like yours.</p>
      <section>
        <h2 className="text-xs font-semibold text-subtle uppercase mb-2">Workspace</h2>
        <div className="setting-row">
          <div className="flex items-center gap-4">
            <div className="size-11 bg-secondary rounded-full grid place-items-center">
              <UserRound size={20} className="text-muted-foreground" />
            </div>
            <div>
              <h3 className="text-sm font-medium">Personal workspace</h3>
              <p className="text-xs text-muted-foreground mt-1">
                Local session · No account connected
              </p>
            </div>
          </div>
          <span className="status-badge">Frontend workspace</span>
        </div>
      </section>
      <section className="mt-8">
        <h2 className="text-xs font-semibold text-subtle uppercase">Preferences</h2>
        <div className="setting-row">
          <div>
            <h3 className="text-sm font-medium">Appearance</h3>
            <p className="text-xs text-muted-foreground mt-1.5">Choose your workspace theme.</p>
          </div>
          <div className="flex gap-1 p-1 border border-border rounded-md bg-card">
            <Button
              variant={theme === "dark" ? "secondary" : "ghost"}
              size="sm"
              aria-pressed={theme === "dark"}
              onClick={() => setTheme("dark")}
            >
              <Moon />
              Dark{theme === "dark" && <Check className="size-3 text-primary" />}
            </Button>
            <Button
              variant={theme === "light" ? "secondary" : "ghost"}
              size="sm"
              aria-pressed={theme === "light"}
              onClick={() => setTheme("light")}
            >
              <Sun />
              Light{theme === "light" && <Check className="size-3 text-primary" />}
            </Button>
          </div>
        </div>
        <div className="setting-row">
          <div>
            <h3 className="text-sm font-medium">Conversation history</h3>
            <p className="text-xs text-muted-foreground mt-1.5">
              {conversations.length} conversation{conversations.length === 1 ? "" : "s"} in this
              session.
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            disabled={!conversations.length}
            onClick={() => setClearOpen(true)}
          >
            <Trash2 />
            Clear history
          </Button>
        </div>
      </section>
      <section className="mt-8">
        <h2 className="text-xs font-semibold text-subtle uppercase">Document service</h2>
        <div className="setting-row">
          <div className="flex items-center gap-4">
            <Server size={21} className="text-muted-foreground" />
            <div>
              <h3 className="text-sm font-medium">FastAPI connection</h3>
              <p className="text-xs text-muted-foreground mt-1.5">
                Document processing, grounded answers, and permanent storage.
              </p>
            </div>
          </div>
          <span className="status-badge">Not connected</span>
        </div>
        <div className="flex items-start gap-3 mt-5 text-xs text-muted-foreground leading-6">
          <Info size={16} className="mt-1 shrink-0 text-subtle" />
          <p>
            Your document service can be connected later. Until then, PDFs are available for local
            preview and questions are saved as drafts. Files and drafts are cleared when you refresh
            this browser session.
          </p>
        </div>
      </section>
      <div className="mt-12 pt-6 border-t border-border flex items-center justify-between text-[11px] text-subtle">
        <span>Cognify</span>
        <span>Turn Documents Into Knowledge.</span>
      </div>
      <Dialog open={clearOpen} onOpenChange={setClearOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Clear all conversations?</DialogTitle>
            <DialogDescription>
              All {conversations.length} conversation drafts will be permanently removed from this
              session. Your PDFs will stay in your library.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setClearOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              onClick={() => {
                clearChats();
                setClearOpen(false);
                toast.success("Conversation history cleared.");
              }}
            >
              Clear history
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
