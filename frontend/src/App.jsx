import { useState, useCallback, useRef } from 'react'
import './App.css'

const API_BASE = import.meta.env.VITE_API_URL || ''

const getSessionId = () => {
  let id = localStorage.getItem('pdfqa_session')
  if (!id) {
    id = crypto.randomUUID()
    localStorage.setItem('pdfqa_session', id)
  }
  return id
}

export default function App() {
  const [sessionId, setSessionId] = useState(getSessionId)
  const [uploadStatus, setUploadStatus] = useState(null)
  const [ready, setReady] = useState(false)
  const [documents, setDocuments] = useState([])
  const [messages, setMessages] = useState([])
  const [answer, setAnswer] = useState('')
  const [question, setQuestion] = useState('')
  const [answerStatus, setAnswerStatus] = useState(null)
  const [dragging, setDragging] = useState(false)
  const messagesEndRef = useRef(null)

  const headers = useCallback(() => ({ 'X-Session-Id': sessionId }), [sessionId])

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  const uploadFiles = useCallback(async (fileList) => {
    const files = Array.from(fileList || []).filter(f => f.type === 'application/pdf')
    if (files.length === 0) return

    setUploadStatus({ type: 'loading', message: `Indexing ${files.length} PDF(s)…` })
    setMessages([])
    setReady(false)

    const form = new FormData()
    form.append('file', files[0])

    try {
      const res = await fetch(`${API_BASE}/api/upload`, { method: 'POST', headers: headers(), body: form })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setUploadStatus({ type: 'error', message: data.detail || res.statusText || 'Upload failed' })
        return
      }
      setSessionId(data.session_id)
      localStorage.setItem('pdfqa_session', data.session_id)
      setDocuments(data.files || [])
      setUploadStatus({
        type: 'success',
        message: data.message || `✓ Indexed ${data.total_chunks} chunks from ${data.files?.length || 1} document(s).`,
      })
      setReady(true)
    } catch (err) {
      setUploadStatus({ type: 'error', message: 'Network error: ' + (err?.message || 'Could not reach server') })
    }
  }, [headers])

  const onDrop = useCallback((e) => {
    e.preventDefault()
    setDragging(false)
    const files = e.dataTransfer?.files
    if (files?.length) uploadFiles(files)
  }, [uploadFiles])

  const onFileSelect = useCallback((e) => {
    const files = e.target.files
    if (files?.length) uploadFiles(files)
    e.target.value = ''
  }, [uploadFiles])

  const onAsk = useCallback(async () => {
    const q = question.trim()
    if (!q) return

    setAnswerStatus({ type: 'loading', message: 'Searching and answering…' })
    setMessages(prev => [...prev, { role: 'user', content: q }])
    setQuestion('')

    try {
      const res = await fetch(`${API_BASE}/api/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...headers() },
        body: JSON.stringify({ question: q }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setAnswerStatus({ type: 'error', message: data.detail || res.statusText || 'Request failed' })
        setMessages(prev => prev.slice(0, -1))
        return
      }
      setAnswerStatus(null)
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: data.answer || '',
        citations: data.citations || [],
      }])
      setTimeout(scrollToBottom, 100)
    } catch (err) {
      setAnswerStatus({ type: 'error', message: 'Network error: ' + (err?.message || 'Could not reach server') })
      setMessages(prev => prev.slice(0, -1))
    }
  }, [question, headers])

  return (
    <>
      <div className="bg-grid" aria-hidden="true" />
      <div className="bg-glow" aria-hidden="true" />

      <div className="container">
        <header>
          <h1>PDF Q&A</h1>
          <p className="subtitle">Upload one or more PDFs, then ask anything. Compare documents.</p>
        </header>

        <div className="card">
          <div
            className={`upload-zone ${dragging ? 'dragover' : ''}`}
            onClick={() => document.getElementById('fileInput').click()}
            onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => e.key === 'Enter' && document.getElementById('fileInput').click()}
          >
            <input
              id="fileInput"
              type="file"
              accept=".pdf"
              multiple
              onChange={onFileSelect}
              style={{ display: 'none' }}
            />
            <div className="icon">📄</div>
            <p><strong>Drop PDF(s) here</strong> or click to browse</p>
            <p className="hint">Multiple files supported • Compare documents</p>
          </div>
          {uploadStatus && (
            <div className={`status ${uploadStatus.type}`}>
              {uploadStatus.type === 'loading' && <div className="spinner" />}
              <span>{uploadStatus.message}</span>
            </div>
          )}
          {documents.length > 0 && (
            <div className="doc-list">
              <span className="answer-label">Loaded documents</span>
              <ul>
                {documents.map((d, i) => (
                  <li key={i}>📄 {d.filename} ({d.chunks} chunks)</li>
                ))}
              </ul>
            </div>
          )}
        </div>

        {ready && (
          <div className="card qa-section">
            <label className="answer-label" htmlFor="questionInput">Ask a question</label>
            <div className="input-wrap">
              <input
                id="questionInput"
                type="text"
                placeholder="e.g. What is the main conclusion? Compare the two documents."
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && onAsk()}
                autoComplete="off"
              />
              <button type="button" className="btn btn-primary" onClick={onAsk}>
                Ask
              </button>
            </div>
            {answerStatus && (
              <div className={`status ${answerStatus.type}`}>
                {answerStatus.type === 'loading' && <div className="spinner" />}
                <span>{answerStatus.message}</span>
              </div>
            )}

            {messages.length > 0 && (
              <div className="chat-history">
                <span className="answer-label">Conversation</span>
                <div className="messages">
                  {messages.map((msg, i) => (
                    <div key={i} className={`message ${msg.role}`}>
                      <div className="message-content">{msg.content}</div>
                      {msg.citations?.length > 0 && (
                        <div className="citations">
                          <span className="cite-label">Sources:</span>
                          {msg.citations.map((c, j) => (
                            <span key={j} className="cite-badge">
                              {c.source} p.{c.page}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                  <div ref={messagesEndRef} />
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </>
  )
}
