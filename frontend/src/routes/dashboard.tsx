import { createFileRoute } from "@tanstack/react-router";
import { DashboardPage } from "@/components/cognify/dashboard-page";
export const Route = createFileRoute("/dashboard")({
  head: () => ({
    meta: [
      { title: "Workspace Dashboard · Cognify" },
      {
        name: "description",
        content: "See your document library and recent conversation drafts at a glance in Cognify.",
      },
      { property: "og:title", content: "Workspace Dashboard · Cognify" },
      {
        property: "og:description",
        content:
          "Keep your knowledge workspace organized with documents and conversations in one place.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: DashboardPage,
});
