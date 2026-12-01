import { createFileRoute } from "@tanstack/react-router";
import { SettingsPage } from "@/components/cognify/settings-page";
export const Route = createFileRoute("/settings")({
  head: () => ({
    meta: [
      { title: "Workspace Settings · Cognify" },
      {
        name: "description",
        content: "Manage your Cognify appearance, conversation history, and workspace preferences.",
      },
      { property: "og:title", content: "Workspace Settings · Cognify" },
      {
        property: "og:description",
        content: "A document workspace that feels like yours. Manage your Cognify preferences.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: SettingsPage,
});
