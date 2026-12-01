import { createFileRoute } from "@tanstack/react-router";
import { DocumentsPage } from "@/components/cognify/document-library";
export const Route = createFileRoute("/documents")({
  head: () => ({
    meta: [
      { title: "Document Library · Cognify" },
      {
        name: "description",
        content: "Organize, preview, and select PDFs in your Cognify document library.",
      },
      { property: "og:title", content: "Document Library · Cognify" },
      {
        property: "og:description",
        content: "Your research, reports, and ideas, together in one document library.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: DocumentsPage,
});
