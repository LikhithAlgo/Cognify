import { describe, it, expect } from "vitest";
import { validatePdf } from "@/lib/documents";
describe("PDF upload validation", () => {
  it("accepts PDF files including an uppercase extension", () => {
    expect(validatePdf({ name: "Research.PDF", type: "application/pdf" })).toBe(true);
  });
  it("rejects non-PDF documents", () => {
    expect(
      validatePdf({
        name: "Research.docx",
        type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      }),
    ).toBe(false);
  });
  it("rejects a non-PDF media type disguised with a PDF filename", () => {
    expect(validatePdf({ name: "Research.pdf", type: "image/png" })).toBe(false);
  });
});
