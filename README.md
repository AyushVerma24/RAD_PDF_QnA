# PDF Q&A

A web app that lets you upload PDF documents and ask questions about them. Answers are grounded in the document content using **Google Gemini** (embeddings + chat) with page citations and conversation memory.

![PDF Q&A](https://img.shields.io/badge/PDF-Q%26A-22d3ee?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.10+-3776ab?style=flat-square&logo=python)
![React](https://img.shields.io/badge/React-18-61dafb?style=flat-square&logo=react)
![FastAPI](https://img.shields.io/badge/FastAPI-0.109+-009688?style=flat-square)

---

## Features

- **Upload PDFs** — Drag & drop or click to upload
- **Ask questions** — Get answers grounded in the document
- **Page citations** — See which pages the answer came from
- **Conversation memory** — Follow-up questions with context
- **Google Gemini** — Free-tier embeddings and chat (no OpenAI required)

---

## Tech Stack

| Layer    | Technology                          |
| -------- | ----------------------------------- |
| Backend  | FastAPI, Python 3.10+               |
| AI       | Google Gemini (embeddings + chat)   |
| Frontend | React 18, Vite 5                     |
| PDF      | PyPDF                               |

---

## Project Structure

```
PDF_QnA/
├── server.py          # FastAPI app (API + serves frontend)
├── pdf_qa.py          # PDF processing, embeddings, retrieval, Q&A logic
├── requirements.txt   # Python dependencies
├── frontend/
│   ├── src/
│   │   ├── App.jsx    # Main React component
│   │   ├── App.css    # Styles
│   │   ├── main.jsx   # Entry point
│   │   └── index.css  # Global styles
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
├── .github/
│   └── workflows/
│       └── deploy.yml # GitHub Pages deployment
└── README.md
```

---

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/PDF_QnA.git
cd PDF_QnA
```

### 2. Backend (Python)

```bash
pip install -r requirements.txt
```

### 3. Frontend (React)

```bash
cd frontend
npm install
npm run build
cd ..
```

### 4. API key

Get a free API key from [Google AI Studio](https://aistudio.google.com/apikey), then set it:

```bash
# Windows (PowerShell)
$env:GEMINI_API_KEY = "your-api-key"

# Mac/Linux
export GEMINI_API_KEY="your-api-key"
```

---

## Run Locally

From the project root:

```bash
uvicorn server:app --reload --host 0.0.0.0 --port 8000
```

Open **http://localhost:8000** in your browser.

**Development (frontend hot reload):**

- Terminal 1: `uvicorn server:app --reload --port 8000`
- Terminal 2: `cd frontend && npm run dev`
- Open **http://localhost:5173** (Vite proxies `/api` to port 8000)

---

## Deploy to GitHub Pages

### Prerequisites

1. **Deploy the backend** to a service like [Render](https://render.com), [Railway](https://railway.app), or [Fly.io](https://fly.io). Set `GEMINI_API_KEY` in the environment.

2. **Add repository secret** in GitHub:
   - Settings → Secrets and variables → Actions
   - Create `VITE_API_URL` with your backend URL (e.g. `https://your-app.onrender.com`)

3. **Enable GitHub Pages**:
   - Settings → Pages → Source: **GitHub Actions**

### Deployment

Push to `main` or `master` — the workflow builds the frontend and deploys to GitHub Pages. The app will be available at:

```
https://YOUR_USERNAME.github.io/PDF_QnA/
```

---

## API

| Endpoint | Method | Description |
| -------- | ------ | ----------- |
| `/api/upload` | POST | Upload a PDF (multipart/form-data, field: `file`) |
| `/api/ask` | POST | Ask a question (JSON: `{ "question": "..." }`) |
| `/health` | GET | Health check |

---

## Environment Variables

| Variable | Required | Description |
| -------- | -------- | ----------- |
| `GEMINI_API_KEY` | Yes | Google Gemini API key |
| `VITE_API_URL` | No | Backend URL for frontend (e.g. when deploying to GH Pages) |
| `VITE_BASE` | No | Base path for frontend (e.g. `/PDF_QnA/` for GH Pages) |

---

## License

MIT
