"""
FastAPI server for PDF Q&A: upload PDF(s), ask questions.
Supports multiple documents, citations, and conversation memory.
"""
import os
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Header, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import pdf_qa

app = FastAPI(title="PDF Q&A API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Session: { chunk_texts, chunk_embeddings, chunk_pages, chunk_sources, chat_history, documents }
sessions: dict[str, dict] = {}


def get_session_id(x_session_id: str | None = None) -> str:
    return (x_session_id or "").strip() or str(uuid.uuid4())


@app.on_event("startup")
def startup():
    if not pdf_qa.configure_gemini():
        print("Warning: GEMINI_API_KEY not set. Set it in the environment to use the API.")


class AskRequest(BaseModel):
    question: str


class Citation(BaseModel):
    page: int
    source: str


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]


class UploadedFile(BaseModel):
    filename: str
    chunks: int


class UploadResponse(BaseModel):
    session_id: str
    files: list[UploadedFile]
    total_chunks: int
    message: str


@app.post("/api/upload", response_model=UploadResponse)
async def upload_pdf(
    file: UploadFile = File(..., alias="file"),
    x_session_id: str | None = Header(None),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")
    if not pdf_qa.configure_gemini():
        raise HTTPException(
            status_code=503,
            detail="Server missing GEMINI_API_KEY. Set it in the environment.",
        )

    session_id = get_session_id(x_session_id)
    all_results = []
    uploaded_files = []

    for f in [file]:
        if not f.filename or not f.filename.lower().endswith(".pdf"):
            continue
        raw = await f.read()
        try:
            result = pdf_qa.process_pdf(raw, filename=f.filename or "document.pdf")
            all_results.append(result)
            uploaded_files.append(UploadedFile(filename=f.filename or "document.pdf", chunks=len(result[0])))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Gemini API error: {str(e)}")

    if not all_results:
        raise HTTPException(status_code=400, detail="No valid PDF files uploaded.")

    merged = pdf_qa.merge_chunks(*all_results)
    chunk_texts, chunk_embeddings, chunk_pages, chunk_sources = merged

    total_chunks = len(chunk_texts)
    sessions[session_id] = {
        "chunk_texts": chunk_texts,
        "chunk_embeddings": chunk_embeddings,
        "chunk_pages": chunk_pages,
        "chunk_sources": chunk_sources,
        "chat_history": [],
        "documents": [f.filename for f in uploaded_files],
    }

    doc_list = ", ".join(f.filename for f in uploaded_files)
    return UploadResponse(
        session_id=session_id,
        files=uploaded_files,
        total_chunks=total_chunks,
        message=f"Indexed {total_chunks} chunks from {len(uploaded_files)} document(s): {doc_list}",
    )


@app.post("/api/ask", response_model=AskResponse)
async def ask_question(
    body: AskRequest,
    x_session_id: str | None = Header(None),
):
    session_id = get_session_id(x_session_id)
    if session_id not in sessions:
        raise HTTPException(
            status_code=400,
            detail="No PDF loaded. Upload a PDF first.",
        )
    data = sessions[session_id]
    question = (body.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question is required.")

    try:
        answer, citations = pdf_qa.ask(
            question,
            data["chunk_texts"],
            data["chunk_embeddings"],
            data["chunk_pages"],
            data["chunk_sources"],
            chat_history=data["chat_history"],
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Gemini API error: {str(e)}")

    # Append to conversation memory
    data["chat_history"].append({"role": "user", "content": question})
    data["chat_history"].append({"role": "assistant", "content": answer})

    return AskResponse(
        answer=answer,
        citations=[Citation(page=c["page"], source=c["source"]) for c in citations],
    )


# Serve React frontend (build output)
frontend_dist = Path(__file__).parent / "frontend" / "dist"


@app.get("/")
def index():
    index_path = frontend_dist / "index.html"
    if not index_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Frontend not built. Run: cd frontend && npm install && npm run build",
        )
    return FileResponse(index_path)


if frontend_dist.exists():
    app.mount("/assets", StaticFiles(directory=frontend_dist / "assets"), name="assets")

    @app.get("/{rest:path}")
    def serve_spa(rest: str):
        if rest.startswith("assets/"):
            raise HTTPException(status_code=404, detail="Not found")
        return FileResponse(frontend_dist / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}
