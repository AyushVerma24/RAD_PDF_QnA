"""
PDF Q&A backend logic: extract, chunk, embed, retrieve, answer.
Uses PyPDF + Google Gemini. Supports page citations, multiple docs, chat history.
"""
import os
import re
import io
import numpy as np
from pypdf import PdfReader
import google.generativeai as genai

CHUNK_SIZE = 800
CHUNK_OVERLAP = 150
TOP_K_CHUNKS = 5
EMBEDDING_MODEL = "models/gemini-embedding-001"
CHAT_MODEL = "gemini-2.5-flash"


def configure_gemini(api_key: str | None = None) -> bool:
    key = api_key or os.environ.get("GEMINI_API_KEY")
    if not key:
        return False
    genai.configure(api_key=key)
    return True


def extract_text_per_page(bytes_data: bytes) -> list[tuple[int, str]]:
    """Extract text from each page. Returns [(page_num, text), ...] (1-based page numbers)."""
    reader = PdfReader(io.BytesIO(bytes_data))
    result = []
    for i, page in enumerate(reader.pages):
        try:
            text = (page.extract_text() or "").strip()
            if text:
                result.append((i + 1, text))
        except Exception:
            pass
    return result


def split_page_into_chunks(
    page_num: int,
    text: str,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[tuple[str, int]]:
    """Split page text into chunks, each tagged with page number. Returns [(chunk_text, page_num), ...]."""
    if not text or not text.strip():
        return []
    text = re.sub(r"\s+", " ", text).strip()
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end].strip()
        if chunk:
            chunks.append((chunk, page_num))
        start = end - overlap if end < len(text) else len(text)
    return chunks


def get_embedding(text: str, task_type: str = "RETRIEVAL_DOCUMENT") -> list[float]:
    result = genai.embed_content(
        model=EMBEDDING_MODEL,
        content=text,
        task_type=task_type,
    )
    return result["embedding"]


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    n = np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-10)
    return float(n)


def retrieve_chunks_with_meta(
    query: str,
    chunk_texts: list[str],
    chunk_embeddings: list[list[float]],
    chunk_pages: list[int],
    chunk_sources: list[str],
    top_k: int = TOP_K_CHUNKS,
) -> list[tuple[str, int, str]]:
    """Retrieve top-k chunks. Returns [(text, page, source), ...]."""
    if not chunk_texts or not chunk_embeddings:
        return []
    q_emb = get_embedding(query, task_type="RETRIEVAL_QUERY")
    q_arr = np.array(q_emb)
    scores = [cosine_similarity(q_arr, np.array(emb)) for emb in chunk_embeddings]
    idx = np.argsort(scores)[::-1][:top_k]
    return [
        (chunk_texts[i], chunk_pages[i], chunk_sources[i])
        for i in idx
    ]


def answer_with_context(
    question: str,
    context_chunks: list[tuple[str, int, str]],
    chat_history: list[dict],
) -> str:
    """Generate answer using context chunks and conversation history."""
    context_parts = []
    for i, (text, page, source) in enumerate(context_chunks, 1):
        context_parts.append(f"[Excerpt {i} — {source}, page {page}]\n{text}")
    context = "\n\n---\n\n".join(context_parts)

    history_text = ""
    if chat_history:
        history_text = "\n\nPrevious conversation:\n"
        for msg in chat_history[-10:]:  # last 10 exchanges
            role = "User" if msg["role"] == "user" else "Assistant"
            history_text += f"{role}: {msg['content']}\n"

    prompt = f"""You answer questions based only on the provided document excerpts below.
If the answer is not in the excerpts, say so.
When you use information from the excerpts, reference the source (e.g. "according to [filename], page [N]").
{history_text}

Document excerpts:

{context}

Question: {question}

Answer:"""
    model = genai.GenerativeModel(CHAT_MODEL)
    response = model.generate_content(prompt)
    return response.text if response.text else ""


def process_pdf(
    pdf_bytes: bytes,
    filename: str = "document.pdf",
) -> tuple[list[str], list[list[float]], list[int], list[str]]:
    """
    Extract text per page, chunk, embed.
    Returns (chunk_texts, chunk_embeddings, chunk_pages, chunk_sources).
    """
    pages = extract_text_per_page(pdf_bytes)
    if not pages:
        raise ValueError("No text could be extracted from this PDF.")

    chunk_texts = []
    chunk_pages = []
    chunk_sources = []

    for page_num, text in pages:
        for chunk, pn in split_page_into_chunks(page_num, text):
            chunk_texts.append(chunk)
            chunk_pages.append(pn)
            chunk_sources.append(filename)

    if not chunk_texts:
        raise ValueError("No content chunks from this PDF.")

    embeddings = [
        get_embedding(c, task_type="RETRIEVAL_DOCUMENT")
        for c in chunk_texts
    ]
    return chunk_texts, embeddings, chunk_pages, chunk_sources


def merge_chunks(
    *results: tuple[list[str], list[list[float]], list[int], list[str]],
) -> tuple[list[str], list[list[float]], list[int], list[str]]:
    """Merge chunks from multiple PDFs."""
    all_texts, all_embs, all_pages, all_sources = [], [], [], []
    for texts, embs, pages, sources in results:
        all_texts.extend(texts)
        all_embs.extend(embs)
        all_pages.extend(pages)
        all_sources.extend(sources)
    return all_texts, all_embs, all_pages, all_sources


def ask(
    question: str,
    chunk_texts: list[str],
    chunk_embeddings: list[list[float]],
    chunk_pages: list[int],
    chunk_sources: list[str],
    chat_history: list[dict] | None = None,
) -> tuple[str, list[dict]]:
    """
    Retrieve relevant chunks and generate answer.
    Returns (answer, citations) where citations = [{"page": int, "source": str}, ...].
    """
    relevant = retrieve_chunks_with_meta(
        question,
        chunk_texts,
        chunk_embeddings,
        chunk_pages,
        chunk_sources,
        top_k=TOP_K_CHUNKS,
    )
    history = chat_history or []
    answer = answer_with_context(question, relevant, history)

    # Build citations from retrieved chunks (unique by page+source)
    seen = set()
    citations = []
    for _, page, source in relevant:
        key = (page, source)
        if key not in seen:
            seen.add(key)
            citations.append({"page": page, "source": source})

    return answer, citations
