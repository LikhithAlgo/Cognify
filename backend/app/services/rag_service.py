import hashlib
import logging
import re
from collections import defaultdict
from enum import Enum
from typing import Dict, List, Optional, Tuple

from fastapi import status
from groq import APIError, AuthenticationError, Groq, RateLimitError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.document import Document
from app.schemas.chat import (
    ChatMessageResponse,
    RelevantDocumentInfo,
    SourceCitation,
)
from app.services.conversation_service import (
    ConversationServiceError,
    add_message_to_conversation,
    create_conversation,
    derive_title_from_query,
    get_conversation,
)
from app.services.embedding_service import EmbeddingServiceError, embed_query
from app.services.vector_service import (
    RetrievedChunk,
    VectorServiceError,
    get_all_document_chunks,
    search_similar_chunks,
)

logger = logging.getLogger("cognify.rag_service")

# In-memory cache for intermediate map-reduce batch summaries: (doc_id, model, hash) -> summary
_INTERMEDIATE_SUMMARY_CACHE: Dict[Tuple[str, str, str], str] = {}

GROUNDED_SYSTEM_PROMPT = """You are Cognify, an intelligent document analysis assistant.

Answer the user's question accurately using ONLY the provided document context excerpts.

Rules:
1. Base your answer strictly on the supplied document evidence and preserve the document's terminology and meaning.
2. Distinguish clearly between facts explicitly stated in the PDF and any reasonable interpretation. Do not add outside general knowledge unless explicitly requested.
3. If the supplied context does not contain enough information to answer part or all of the question, state that clearly instead of guessing or inventing details.
4. Cite factual claims using the exact document filename and page number from the context headers (e.g. [filename.pdf, p. 4]). Never invent filenames or page numbers.
5. Avoid repeating the same point. Use clear, well-structured GitHub-Flavored Markdown (headings, bullet lists, bold terms, and standard Markdown tables when comparing items).
6. Do NOT escape pipe characters in Markdown tables (use `|`, not `\\|`), and do NOT output raw HTML tags like `<br>` or `<svg>`."""

MAP_SUMMARY_PROMPT = """You are summarizing a contiguous section of a PDF document for a comprehensive document-wide overview.

Rules:
1. Extract ALL topics, concepts, definitions, frameworks, examples, and key takeaways from the provided excerpts.
2. Preserve the document's exact terminology and attach `[Page X]` references to every topic and point.
3. Do not omit minor sections or learning goals—completeness is essential.
4. Use clean Markdown bullet points and headings. Do not invent information outside the excerpts."""

REDUCE_SUMMARY_PROMPT = """You are combining section-level summaries of a PDF document into one comprehensive, cohesive final summary.

Rules:
1. Cover every major and minor topic across the entire document without omitting sections.
2. Organize the summary logically (e.g. Overview, Core Topics / Sections, Key Takeaways) using clean GitHub-Flavored Markdown.
3. Preserve exact `[Document: filename, Page X]` or `[Page X–Y]` references from the section summaries.
4. Avoid redundant repetition while maintaining thorough coverage.
5. Do NOT use escaped pipes (`\\|`) or raw HTML tags (`<br>`, `<svg>`)."""


class QueryType(str, Enum):
    SPECIFIC_FACTUAL = "specific_factual"
    DETAILED_EXPLANATION = "detailed_explanation"
    ENTIRE_DOCUMENT_SUMMARY = "entire_document_summary"
    MULTI_TOPIC = "multi_topic"
    COMPARISON = "comparison"
    MULTI_DOCUMENT = "multi_document"


class RAGServiceError(Exception):
    """Raised when RAG retrieval or Groq LLM generation fails."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
    ):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def extract_subtopics(query: str) -> List[str]:
    """
    Extract distinct subtopics from comparison or multi-topic queries
    so retrieval covers each concept evenly.
    """
    cleaned = query.strip().rstrip("?.!")
    # Strip common leading question phrases
    cleaned = re.sub(
        r"^(what are|what is|explain|describe|compare|contrast|difference between|differences between|tell me about)\s+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    # Split on comparison / conjunction delimiters
    parts = re.split(r"\s*(?:,|;|\band\b|\bvs\.?\b|\bversus\b)\s*", cleaned, flags=re.IGNORECASE)
    subtopics = [p.strip() for p in parts if len(p.strip()) >= 3]
    return subtopics[:5]


def classify_query(query: str, target_doc_count: int) -> QueryType:
    """
    Classify the user's question to select the optimal retrieval and synthesis strategy.
    """
    q = query.strip().lower()

    # Check if user is asking about a specific section vs the entire document
    section_specific = bool(
        re.search(r"\b(section|chapter|part|page)\b", q)
        and not re.search(r"\b(entire|whole|all|every)\b", q)
    )

    entire_doc_patterns = [
        r"\bsummarize\s+(this|the|entire|whole)\s+(document|pdf|file|journal|paper|report)\b",
        r"\b(entire|whole)\s+(document|pdf|file|journal|paper)\b",
        r"\bgive\s+(me\s+)?an?\s+overview\b",
        r"\b(all|main)\s+(the\s+)?topics\s+(covered|discussed|in)\b",
        r"\bacross\s+all\s+(\d+\s+)?pages\b",
        r"\bwhat\s+(does|is)\s+(this|the)\s+(document|pdf|journal)\s+(cover|about)\b",
    ]
    if not section_specific and any(re.search(p, q) for p in entire_doc_patterns):
        return QueryType.ENTIRE_DOCUMENT_SUMMARY

    # Bare "summarize" without a specific topic qualifier
    if re.fullmatch(r"(please\s+)?summarize(\s+it)?[.!]?", q):
        return QueryType.ENTIRE_DOCUMENT_SUMMARY

    comparison_patterns = [
        r"\bcompare\b",
        r"\bdifference(s)?\s+between\b",
        r"\bversus\b",
        r"\bvs\.?\b",
        r"\bcontrast\b",
    ]
    if any(re.search(p, q) for p in comparison_patterns):
        return QueryType.COMPARISON

    subtopics = extract_subtopics(query)
    if len(subtopics) >= 2:
        return QueryType.MULTI_TOPIC

    if target_doc_count > 1 and re.search(r"\b(documents|pdfs|files|both|all)\b", q):
        return QueryType.MULTI_DOCUMENT

    explanation_patterns = [
        r"\bexplain\b",
        r"\bdescribe\b",
        r"\belaborate\b",
        r"\bsummarize\b",
        r"\bwhat\s+does\b.*\bsay\s+about\b",
        r"\blearning\s+goals?\b",
        r"\bhow\s+does\b",
    ]
    if any(re.search(p, q) for p in explanation_patterns):
        return QueryType.DETAILED_EXPLANATION

    return QueryType.SPECIFIC_FACTUAL


def _resolve_target_document_ids(
    db: Session, requested_ids: Optional[List[str]]
) -> List[str]:
    """Resolve which 'ready' document IDs should be searched."""
    ready_docs = db.query(Document.id).filter(Document.status == "ready").all()
    ready_id_set = {row[0] for row in ready_docs}

    if requested_ids:
        cleaned_ids = [doc_id.strip() for doc_id in requested_ids if doc_id.strip()]
        return [doc_id for doc_id in cleaned_ids if doc_id in ready_id_set]

    return list(ready_id_set)


def _call_groq(
    settings: Settings,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
) -> str:
    """Execute a Groq chat completion with unified error and rate-limit handling."""
    if not settings.GROQ_API_KEY or settings.GROQ_API_KEY == "your_groq_api_key_here":
        raise RAGServiceError(
            "GROQ_API_KEY is not configured in backend/.env.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    try:
        client = Groq(api_key=settings.GROQ_API_KEY)
        create_kwargs = {
            "model": settings.GROQ_MODEL_NAME,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_completion_tokens": 4096,
        }
        if "gpt-oss" in settings.GROQ_MODEL_NAME.lower():
            create_kwargs["reasoning_effort"] = "low"

        completion = client.chat.completions.create(**create_kwargs)
        answer_text = (completion.choices[0].message.content or "").strip()
        if not answer_text:
            # Retry once with higher completion budget if reasoning exhausted output
            create_kwargs["max_completion_tokens"] = 8192
            completion = client.chat.completions.create(**create_kwargs)
            answer_text = (completion.choices[0].message.content or "").strip()
        return answer_text
    except RateLimitError as exc:
        logger.warning("Groq rate limit reached: %s", exc)
        raise RAGServiceError(
            "Groq API rate limit exceeded. Please wait a moment and try again.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        ) from exc
    except AuthenticationError as exc:
        logger.error("Groq authentication failed: %s", exc)
        raise RAGServiceError(
            "Groq API authentication failed. Please verify GROQ_API_KEY in backend/.env.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        ) from exc
    except APIError as exc:
        logger.error("Groq API error: %s", exc)
        raise RAGServiceError(
            f"Groq API error: {exc}",
            status_code=status.HTTP_502_BAD_GATEWAY,
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error during Groq inference: %s", exc)
        raise RAGServiceError(
            f"Unexpected error generating answer: {exc}",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def _filter_and_cap_chunks(
    chunks: List[RetrievedChunk],
    max_distance: float,
    limit: int,
    max_context_chars: int,
) -> List[RetrievedChunk]:
    """Filter weak semantic matches, deduplicate, cap count & context chars, and sort by page."""
    seen_ids = set()
    filtered: List[RetrievedChunk] = []

    for chunk in chunks:
        if chunk.chunk_id in seen_ids:
            continue
        if chunk.distance > max_distance:
            continue
        seen_ids.add(chunk.chunk_id)
        filtered.append(chunk)
        if len(filtered) >= limit:
            break

    # Sort selected chunks by document and sequential page order for coherent reading
    filtered.sort(key=lambda c: (c.filename, c.page_number, c.chunk_index))

    capped: List[RetrievedChunk] = []
    total_chars = 0
    for chunk in filtered:
        if capped and total_chars + len(chunk.content) > max_context_chars:
            break
        capped.append(chunk)
        total_chars += len(chunk.content)

    return capped


def _retrieve_for_multi_topic(
    query: str,
    subtopics: List[str],
    target_doc_ids: List[str],
    settings: Settings,
) -> List[RetrievedChunk]:
    """
    Retrieve chunks per subtopic and interleave them round-robin so every
    concept receives balanced representation.
    """
    per_topic_lists: List[List[RetrievedChunk]] = []

    # Include full query plus individual subtopics
    search_terms = subtopics if len(subtopics) >= 2 else [query]
    for term in search_terms:
        emb = embed_query(term)
        hits = search_similar_chunks(
            query_embedding=emb,
            top_k=4,
            document_ids=target_doc_ids,
        )
        per_topic_lists.append(
            [h for h in hits if h.distance <= settings.RAG_MAX_DISTANCE]
        )

    # Round-robin interleave across subtopic hit lists
    interleaved: List[RetrievedChunk] = []
    seen_ids = set()
    max_len = max((len(lst) for lst in per_topic_lists), default=0)

    for idx in range(max_len):
        for lst in per_topic_lists:
            if idx < len(lst):
                chunk = lst[idx]
                if chunk.chunk_id not in seen_ids:
                    seen_ids.add(chunk.chunk_id)
                    interleaved.append(chunk)

    return _filter_and_cap_chunks(
        chunks=interleaved,
        max_distance=settings.RAG_MAX_DISTANCE,
        limit=settings.RAG_FINAL_K + 2,
        max_context_chars=settings.RAG_MAX_CONTEXT_CHARS,
    )


def _retrieve_for_multi_document(
    query: str,
    target_doc_ids: List[str],
    settings: Settings,
) -> List[RetrievedChunk]:
    """Ensure balanced retrieval across multiple selected documents."""
    query_emb = embed_query(query)
    per_doc_hits: List[List[RetrievedChunk]] = []

    for doc_id in target_doc_ids:
        hits = search_similar_chunks(
            query_embedding=query_emb,
            top_k=4,
            document_ids=[doc_id],
        )
        per_doc_hits.append(
            [h for h in hits if h.distance <= settings.RAG_MAX_DISTANCE]
        )

    interleaved: List[RetrievedChunk] = []
    seen_ids = set()
    max_len = max((len(lst) for lst in per_doc_hits), default=0)
    for idx in range(max_len):
        for lst in per_doc_hits:
            if idx < len(lst) and lst[idx].chunk_id not in seen_ids:
                seen_ids.add(lst[idx].chunk_id)
                interleaved.append(lst[idx])

    return _filter_and_cap_chunks(
        chunks=interleaved,
        max_distance=settings.RAG_MAX_DISTANCE,
        limit=settings.RAG_FINAL_K + 2,
        max_context_chars=settings.RAG_MAX_CONTEXT_CHARS,
    )


def _batch_chunks_by_chars(
    chunks: List[RetrievedChunk], max_batch_chars: int
) -> List[List[RetrievedChunk]]:
    """Group ordered chunks into batches that fit comfortably within LLM context limits."""
    batches: List[List[RetrievedChunk]] = []
    current_batch: List[RetrievedChunk] = []
    current_chars = 0

    for chunk in chunks:
        chunk_len = len(chunk.content)
        if current_batch and current_chars + chunk_len > max_batch_chars:
            batches.append(current_batch)
            current_batch = [chunk]
            current_chars = chunk_len
        else:
            current_batch.append(chunk)
            current_chars += chunk_len

    if current_batch:
        batches.append(current_batch)

    return batches


def _summarize_single_document(
    doc_id: str,
    doc_chunks: List[RetrievedChunk],
    settings: Settings,
) -> str:
    """
    Map-reduce summarization for one document using all of its indexed chunks
    in sequential page order, caching intermediate batch summaries.
    """
    filename = doc_chunks[0].filename
    batches = _batch_chunks_by_chars(doc_chunks, settings.RAG_SUMMARY_BATCH_CHARS)

    if len(batches) == 1:
        context_block = _build_context_block(batches[0])
        prompt = (
            f"Document: {filename} (Pages {batches[0][0].page_number}–{batches[0][-1].page_number})\n\n"
            f"Excerpts:\n{context_block}\n\n"
            "Provide a comprehensive, well-structured summary covering all topics and key details with page references."
        )
        return _call_groq(settings, REDUCE_SUMMARY_PROMPT, prompt, temperature=0.2)

    intermediate_summaries: List[str] = []
    for batch_idx, batch in enumerate(batches, start=1):
        p_start = batch[0].page_number
        p_end = batch[-1].page_number
        batch_text = _build_context_block(batch)
        batch_hash = hashlib.sha256(batch_text.encode("utf-8")).hexdigest()[:16]
        cache_key = (doc_id, settings.GROQ_MODEL_NAME, batch_hash)

        if cache_key in _INTERMEDIATE_SUMMARY_CACHE:
            batch_summary = _INTERMEDIATE_SUMMARY_CACHE[cache_key]
        else:
            map_prompt = (
                f"Document: {filename} | Part {batch_idx} of {len(batches)} (Pages {p_start}–{p_end})\n\n"
                f"Excerpts:\n{batch_text}\n\n"
                "Summarize all topics, definitions, examples, and learning points in this section with [Page X] citations."
            )
            batch_summary = _call_groq(settings, MAP_SUMMARY_PROMPT, map_prompt, temperature=0.15)
            _INTERMEDIATE_SUMMARY_CACHE[cache_key] = batch_summary

        intermediate_summaries.append(
            f"### Section {batch_idx} (Pages {p_start}–{p_end})\n{batch_summary}"
        )

    combined_sections = "\n\n".join(intermediate_summaries)
    reduce_prompt = (
        f"Document: {filename} (Total Pages Covered: {doc_chunks[0].page_number}–{doc_chunks[-1].page_number})\n\n"
        f"Section Summaries:\n{combined_sections}\n\n"
        "Combine these section summaries into one thorough, structured final summary of the entire document. "
        "Preserve all major topics, subtopics, and page references."
    )
    reduced = _call_groq(settings, REDUCE_SUMMARY_PROMPT, reduce_prompt, temperature=0.2)
    return reduced if reduced else combined_sections


def _summarize_documents(
    target_doc_ids: List[str],
    query: str,
    settings: Settings,
) -> Tuple[str, List[SourceCitation], List[RelevantDocumentInfo]]:
    """Execute document-wide map-reduce summarization across one or multiple documents."""
    all_chunks = get_all_document_chunks(target_doc_ids)
    if not all_chunks:
        return (
            "No indexed content was found for the selected documents.",
            [],
            [],
        )

    chunks_by_doc: Dict[str, List[RetrievedChunk]] = defaultdict(list)
    for chunk in all_chunks:
        chunks_by_doc[chunk.document_id].append(chunk)

    doc_summaries: List[Tuple[str, str]] = []
    for doc_id, doc_chunks in chunks_by_doc.items():
        summary = _summarize_single_document(doc_id, doc_chunks, settings)
        doc_summaries.append((doc_chunks[0].filename, summary))

    if len(doc_summaries) == 1:
        final_answer = doc_summaries[0][1]
    else:
        per_doc_text = "\n\n---\n\n".join(
            f"## {fname}\n{summ}" for fname, summ in doc_summaries
        )
        combine_prompt = (
            f"User Request: {query}\n\n"
            f"Individual Document Summaries:\n{per_doc_text}\n\n"
            "Provide a clear combined overview followed by key takeaways per document, preserving document names and page references."
        )
        final_answer = _call_groq(
            settings, REDUCE_SUMMARY_PROMPT, combine_prompt, temperature=0.2
        )

    # Build representative page-level citations across all covered pages
    page_representatives: List[RetrievedChunk] = []
    seen_doc_pages = set()
    for chunk in all_chunks:
        key = (chunk.document_id, chunk.page_number)
        if key not in seen_doc_pages:
            seen_doc_pages.add(key)
            page_representatives.append(chunk)

    return (
        final_answer,
        _build_citations(page_representatives),
        _build_relevant_documents(all_chunks),
    )


def _build_context_block(chunks: List[RetrievedChunk]) -> str:
    """Format retrieved chunks with verified document name and page metadata."""
    sections = []
    for idx, chunk in enumerate(chunks, start=1):
        sections.append(
            f"[Excerpt {idx} | Document: {chunk.filename} | Page: {chunk.page_number}]\n"
            f"{chunk.content}"
        )
    return "\n\n---\n\n".join(sections)


def _build_citations(chunks: List[RetrievedChunk]) -> List[SourceCitation]:
    """Build SourceCitation objects strictly from retrieved ChromaDB metadata."""
    citations: List[SourceCitation] = []
    for chunk in chunks:
        excerpt = chunk.content[:300].strip()
        if len(chunk.content) > 300:
            excerpt += "..."
        citations.append(
            SourceCitation(
                document_id=chunk.document_id,
                document_name=chunk.filename,
                page_number=chunk.page_number,
                chunk_id=chunk.chunk_id,
                similarity_score=chunk.similarity_score,
                excerpt=excerpt,
            )
        )
    return citations


def _build_relevant_documents(
    chunks: List[RetrievedChunk],
) -> List[RelevantDocumentInfo]:
    """Group matched page numbers by source document."""
    doc_names: Dict[str, str] = {}
    doc_pages: Dict[str, set] = defaultdict(set)

    for chunk in chunks:
        doc_names[chunk.document_id] = chunk.filename
        doc_pages[chunk.document_id].add(chunk.page_number)

    return [
        RelevantDocumentInfo(
            document_id=doc_id,
            document_name=doc_names[doc_id],
            matched_pages=sorted(pages),
        )
        for doc_id, pages in doc_pages.items()
    ]


def _format_history_block(messages: list, max_turns: int = 6) -> str:
    """Format recent conversation messages for multi-turn context awareness."""
    if not messages:
        return ""
    recent = messages[-max_turns:]
    lines = []
    for msg in recent:
        speaker = "User" if msg.role == "user" else "Assistant"
        snippet = msg.content[:800] + ("..." if len(msg.content) > 800 else "")
        lines.append(f"{speaker}: {snippet}")
    return "\n".join(lines)


def generate_document_summary(
    db: Session,
    document_id: str,
    settings: Settings,
) -> Tuple[Document, bool]:
    """
    Return cached Document.summary or generate a full-document map-reduce
    summary and persist it to SQLite.
    """
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None:
        raise RAGServiceError(
            f"Document '{document_id}' not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if doc.status != "ready":
        raise RAGServiceError(
            f"Document '{doc.filename}' is not ready for summarization (status={doc.status}).",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if doc.summary and doc.summary.strip():
        return doc, True

    chunks = get_all_document_chunks([doc.id])
    if not chunks:
        raise RAGServiceError(
            f"No indexed chunks found for '{doc.filename}'.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    summary_text = _summarize_single_document(doc.id, chunks, settings)
    doc.summary = summary_text
    db.commit()
    db.refresh(doc)
    return doc, False


def answer_question(
    db: Session,
    query: str,
    settings: Settings,
    document_ids: Optional[List[str]] = None,
    conversation_id: Optional[str] = None,
) -> ChatMessageResponse:
    """
    Execute query-classified conversational RAG and persist turns to SQLite:
    - Entire-document summaries -> map-reduce over all ordered chunks.
    - Comparison / Multi-topic -> balanced subtopic retrieval.
    - Multi-document -> balanced per-document retrieval.
    - Specific / Detailed -> candidate retrieval, distance filtering, and page-ordered synthesis.
    """
    cleaned_query = query.strip()
    if not cleaned_query:
        raise RAGServiceError(
            "Query cannot be empty.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    # Resolve or create persistent conversation
    try:
        if conversation_id:
            conversation = get_conversation(db, conversation_id)
            effective_doc_ids = (
                document_ids
                if document_ids is not None
                else ([d.id for d in conversation.documents] or None)
            )
        else:
            conversation = create_conversation(
                db=db,
                title=derive_title_from_query(cleaned_query),
                document_ids=document_ids,
            )
            effective_doc_ids = document_ids
    except ConversationServiceError as exc:
        raise RAGServiceError(exc.message, status_code=exc.status_code) from exc

    history_block = _format_history_block(list(conversation.messages or []))

    # Persist user message immediately
    add_message_to_conversation(db, conversation, role="user", content=cleaned_query)

    target_doc_ids = _resolve_target_document_ids(db, effective_doc_ids)
    if not target_doc_ids:
        msg = (
            "None of the selected document IDs are ready or available."
            if effective_doc_ids
            else "No ready documents are available in the library. Please upload a PDF first."
        )
        assistant_msg = add_message_to_conversation(
            db, conversation, role="assistant", content=msg, sources=[], relevant_documents=[]
        )
        return ChatMessageResponse(
            conversation_id=conversation.id,
            conversation_title=conversation.title,
            message_id=assistant_msg.id,
            answer=msg,
            sources=[],
            relevant_documents=[],
        )

    query_type = classify_query(cleaned_query, len(target_doc_ids))
    logger.info("Classified query as '%s' across %d document(s).", query_type.value, len(target_doc_ids))

    try:
        if query_type == QueryType.ENTIRE_DOCUMENT_SUMMARY:
            summary_answer, summary_sources, summary_rel_docs = _summarize_documents(
                target_doc_ids, cleaned_query, settings
            )
            sources_json = [s.model_dump() for s in summary_sources]
            rel_docs_json = [d.model_dump() for d in summary_rel_docs]
            assistant_msg = add_message_to_conversation(
                db,
                conversation,
                role="assistant",
                content=summary_answer,
                sources=sources_json,
                relevant_documents=rel_docs_json,
            )
            return ChatMessageResponse(
                conversation_id=conversation.id,
                conversation_title=conversation.title,
                message_id=assistant_msg.id,
                answer=summary_answer,
                sources=summary_sources,
                relevant_documents=summary_rel_docs,
            )

        if query_type in (QueryType.COMPARISON, QueryType.MULTI_TOPIC):
            subtopics = extract_subtopics(cleaned_query)
            retrieved_chunks = _retrieve_for_multi_topic(
                cleaned_query, subtopics, target_doc_ids, settings
            )
        elif query_type == QueryType.MULTI_DOCUMENT:
            retrieved_chunks = _retrieve_for_multi_document(
                cleaned_query, target_doc_ids, settings
            )
        else:
            query_embedding = embed_query(cleaned_query)
            candidates = search_similar_chunks(
                query_embedding=query_embedding,
                top_k=settings.RAG_CANDIDATE_K,
                document_ids=target_doc_ids,
            )
            final_limit = (
                settings.RAG_FINAL_K
                if query_type == QueryType.DETAILED_EXPLANATION
                else min(5, settings.RAG_FINAL_K)
            )
            retrieved_chunks = _filter_and_cap_chunks(
                chunks=candidates,
                max_distance=settings.RAG_MAX_DISTANCE,
                limit=final_limit,
                max_context_chars=settings.RAG_MAX_CONTEXT_CHARS,
            )
    except (EmbeddingServiceError, VectorServiceError) as exc:
        raise RAGServiceError(exc.message, status_code=exc.status_code) from exc

    if not retrieved_chunks:
        no_info_msg = "The selected documents do not contain enough relevant information to answer this question."
        assistant_msg = add_message_to_conversation(
            db, conversation, role="assistant", content=no_info_msg, sources=[], relevant_documents=[]
        )
        return ChatMessageResponse(
            conversation_id=conversation.id,
            conversation_title=conversation.title,
            message_id=assistant_msg.id,
            answer=no_info_msg,
            sources=[],
            relevant_documents=[],
        )

    context_block = _build_context_block(retrieved_chunks)
    history_section = (
        f"Recent Conversation History:\n{history_block}\n\n" if history_block else ""
    )
    user_prompt = (
        f"Context Excerpts:\n{context_block}\n\n"
        f"{history_section}"
        f"User Question: {cleaned_query}"
    )

    answer_text = _call_groq(
        settings=settings,
        system_prompt=GROUNDED_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        temperature=0.2,
    ) or "The language model returned an empty response."

    citations = _build_citations(retrieved_chunks)
    relevant_docs = _build_relevant_documents(retrieved_chunks)

    assistant_msg = add_message_to_conversation(
        db,
        conversation,
        role="assistant",
        content=answer_text,
        sources=[c.model_dump() for c in citations],
        relevant_documents=[d.model_dump() for d in relevant_docs],
    )

    return ChatMessageResponse(
        conversation_id=conversation.id,
        conversation_title=conversation.title,
        message_id=assistant_msg.id,
        answer=answer_text,
        sources=citations,
        relevant_documents=relevant_docs,
    )
