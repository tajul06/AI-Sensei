import { supabase } from './supabase'

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export const GUEST_SESSION_KEY = 'ai_sensei_guest_session'

export interface GuestSessionData {
  access_token: string
  user_id: string
  expires_at: string
}

export function getStoredGuestSession(): GuestSessionData | null {
  const raw = localStorage.getItem(GUEST_SESSION_KEY)
  if (!raw) return null
  try {
    const parsed = JSON.parse(raw) as Partial<GuestSessionData>
    if (
      !parsed ||
      typeof parsed.access_token !== 'string' ||
      !parsed.access_token ||
      typeof parsed.user_id !== 'string' ||
      !parsed.user_id ||
      typeof parsed.expires_at !== 'string' ||
      !parsed.expires_at
    ) {
      localStorage.removeItem(GUEST_SESSION_KEY)
      return null
    }
    const expiresAtMs = Date.parse(parsed.expires_at)
    if (Number.isNaN(expiresAtMs) || expiresAtMs <= Date.now()) {
      localStorage.removeItem(GUEST_SESSION_KEY)
      return null
    }
    return {
      access_token: parsed.access_token,
      user_id: parsed.user_id,
      expires_at: parsed.expires_at,
    }
  } catch {
    localStorage.removeItem(GUEST_SESSION_KEY)
    return null
  }
}

export async function requestGuestSession(): Promise<GuestSessionData> {
  const res = await fetch(`${BASE_URL}/auth/guest`, { method: 'POST' })
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, `Failed to start demo session: ${res.status}`))
  }
  return res.json()
}

async function getToken(): Promise<string> {
  const { data } = await supabase.auth.getSession()
  const token = data.session?.access_token ?? getStoredGuestSession()?.access_token
  if (!token) throw new Error('Not authenticated')
  return token
}

async function authHeaders(): Promise<HeadersInit> {
  const token = await getToken()
  return { Authorization: `Bearer ${token}` }
}

async function parseErrorMessage(res: Response, fallback: string): Promise<string> {
  const err = await res.json().catch(() => ({}))
  if (err && typeof err === 'object') {
    const record = err as Record<string, unknown>
    const msg = record.detail ?? record.message ?? record.error
    if (typeof msg === 'string' && msg.trim()) return msg
  }
  return fallback
}

// ─── Types ────────────────────────────────────────────────────────────────────

export interface SourceDocument {
  page_content: string
  metadata: Record<string, unknown>
}

export interface AskResponse {
  result: string
  source_documents: SourceDocument[]
}

export interface ChatSession {
  id: string
  subject: string
  created_at: string
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  created_at?: string
}

export interface UploadedFile {
  id: string
  filename: string
  uploaded_at: string
  readonly?: boolean
}

// ─── Endpoints ────────────────────────────────────────────────────────────────

const SOURCES_MARKER = '\n__SOURCES__:'

/** POST /ask/ — ask a question in a session */
export async function askQuestion(
  userQuery: string,
  subject: string,
  sessionId: string,
  onChunk: (text: string) => void,
  signal?: AbortSignal,
  onSources?: (sources: SourceDocument[]) => void
): Promise<void> {
  const headers = await authHeaders()
  const body = new FormData()
  body.append('user_query', userQuery)
  body.append('subject', subject)
  body.append('session_id', sessionId)

  const res = await fetch(`${BASE_URL}/ask/`, { method: 'POST', headers, body, signal })
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, `Request failed: ${res.status}`))
  }
  if (!res.body) throw new Error('No response body')
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let pending = ''
  let collectingSources = false
  let sourcesBuffer = ''

  const processText = (text: string) => {
    if (!text) return
    if (collectingSources) {
      sourcesBuffer += text
      return
    }
    pending += text
    const markerIdx = pending.indexOf(SOURCES_MARKER)
    if (markerIdx !== -1) {
      const answerPart = pending.slice(0, markerIdx)
      if (answerPart) onChunk(answerPart)
      sourcesBuffer = pending.slice(markerIdx + SOURCES_MARKER.length)
      pending = ''
      collectingSources = true
      return
    }
    // Keep at most SOURCES_MARKER.length - 1 chars in case marker spans chunks
    const safeLen = pending.length - (SOURCES_MARKER.length - 1)
    if (safeLen > 0) {
      onChunk(pending.slice(0, safeLen))
      pending = pending.slice(safeLen)
    }
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    processText(decoder.decode(value, { stream: true }))
  }
  processText(decoder.decode())

  if (collectingSources) {
    if (sourcesBuffer && onSources) {
      try {
        const parsed = JSON.parse(sourcesBuffer)
        if (Array.isArray(parsed)) onSources(parsed)
      } catch {
        // Ignore malformed sources payload
      }
    }
  } else if (pending) {
    onChunk(pending)
  }
}

/** POST /upload_pdf/ — upload one or more PDFs for a subject */
export async function uploadPdfs(files: File[], subject: string): Promise<{ message: string }> {
  const headers = await authHeaders()
  const body = new FormData()
  files.forEach((f) => body.append('files', f))
  body.append('subject', subject)

  const res = await fetch(`${BASE_URL}/upload_pdf/`, { method: 'POST', headers, body })
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, `Upload failed: ${res.status}`))
  }
  return res.json()
}

/** GET /uploaded_files/ — list all uploaded files for a subject */
export async function listUploadedFiles(subject: string): Promise<{ files: UploadedFile[] }> {
  const headers = await authHeaders()
  const res = await fetch(`${BASE_URL}/uploaded_files/?subject=${encodeURIComponent(subject)}`, {
    method: 'GET',
    headers,
  })
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, `Failed to list files: ${res.status}`))
  }
  return res.json()
}

/** DELETE /uploaded_files/{file_id} — delete an uploaded PDF and its vectors */
export async function deleteUploadedFile(fileId: string): Promise<{ message: string }> {
  const headers = await authHeaders()
  const res = await fetch(`${BASE_URL}/uploaded_files/${encodeURIComponent(fileId)}`, {
    method: 'DELETE',
    headers,
  })
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, `Failed to delete file: ${res.status}`))
  }
  return res.json()
}

/** POST /chat_sessions/ — create a new session */
export async function createSession(subject: string): Promise<{ session_id: string }> {
  const headers = await authHeaders()
  const body = new FormData()
  body.append('subject', subject)

  const res = await fetch(`${BASE_URL}/chat_sessions/`, { method: 'POST', headers, body })
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, `Session creation failed: ${res.status}`))
  }
  return res.json()
}

/** GET /chat_sessions/ — list all sessions for the current user */
export async function listSessions(): Promise<{ sessions: ChatSession[] }> {
  const headers = await authHeaders()
  const res = await fetch(`${BASE_URL}/chat_sessions/`, { method: 'GET', headers })
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, `Failed to list sessions: ${res.status}`))
  }
  return res.json()
}

/** GET /chat_sessions/{session_id}/history — full message history */
export async function fetchHistory(
  sessionId: string,
  signal?: AbortSignal
): Promise<{ messages: ChatMessage[] }> {
  const headers = await authHeaders()
  const res = await fetch(`${BASE_URL}/chat_sessions/${encodeURIComponent(sessionId)}/history`, {
    method: 'GET',
    headers,
    signal,
  })
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, `Failed to fetch history: ${res.status}`))
  }
  return res.json()
}
