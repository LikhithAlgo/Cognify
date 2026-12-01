export function validatePdf(file: Pick<File, "name" | "type">) {
  return /\.pdf$/i.test(file.name) && (file.type === "application/pdf" || file.type === "");
}
export function formatFileSize(size: number) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}
export const serviceUnavailable =
  "Your document service is not connected yet. Connect your existing FastAPI service to process PDFs and generate grounded answers.";
