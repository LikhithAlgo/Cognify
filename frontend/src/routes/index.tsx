import { createFileRoute } from "@tanstack/react-router";
import { ChatPage } from "@/components/cognify/chat-page";
export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "AI Chat · Cognify" },
      {
        name: "description",
        content:
          "Turn documents into knowledge. Ask questions across your PDFs in your Cognify workspace.",
      },
      { property: "og:title", content: "AI Chat · Cognify" },
      {
        property: "og:description",
        content: "Explore your documents, connect ideas, and uncover insights with Cognify.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: ChatPage,
});
