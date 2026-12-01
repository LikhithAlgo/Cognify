# Cognify

**Turn Documents Into Knowledge.**

Cognify is an AI-powered document intelligence platform built with React, Vite, Tailwind CSS, FastAPI, LangChain text splitters, HuggingFace `all-mpnet-base-v2`, ChromaDB, Groq, and SQLite.

## Features

- **Multi-PDF Ingestion**: Upload one or multiple PDFs with MIME/magic-byte validation, size limits, and SHA-256 deduplication.
- **Page-Wise Extraction & Chunking**: Extracts text per page using `PyPDF` and splits with `RecursiveCharacterTextSplitter` (`1000` chars, `200` overlap) preserving page metadata.
- **Local Embeddings & Persistent Vectors**: Generates 768-d embeddings locally via `sentence-transformers/all-mpnet-base-v2` and stores them persistently in ChromaDB (`cosine` metric).
- **Query-Classified RAG Pipeline**:
  - Specific/detailed queries use candidate retrieval, distance filtering, and page-ordered synthesis.
  - Multi-topic & comparison queries extract subtopics and interleave results evenly.
  - Entire-document summaries use a cached map-reduce pipeline over all ordered chunks.
- **Persistent Conversational History**: Multi-turn chat sessions, conversation history, rename/delete, and **Markdown / JSON export** stored in SQLite.
- **Document Library & Summaries**: Searchable document table, inline PDF preview, grouped expandable source citations, and on-demand cached AI document summaries.

## Local Development (Windows PowerShell)

### 1. Backend (FastAPI)

```powershell
cd d:\Project\Cognify\backend
.\venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Configure `backend/.env` with your `GROQ_API_KEY` (see `backend/.env.example`).

- Swagger UI: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/api/v1/health`

### 2. Frontend (React + Vite)

```powershell
cd d:\Project\Cognify\frontend
npm install
npm run dev
```

- Web App: `http://localhost:5173`
