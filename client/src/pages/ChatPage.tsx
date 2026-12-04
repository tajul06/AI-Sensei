import { useState, useEffect, useCallback, useRef } from 'react'
import Sidebar from '../components/Sidebar'
import ChatWindow from '../components/ChatWindow'
import MessageInput from '../components/MessageInput'
import NewSessionModal from '../components/NewSessionModal'
import UploadModal from '../components/UploadModal'
import ToastContainer from '../components/ToastContainer'
import type { Message } from '../components/ChatWindow'
import type { Toast } from '../components/ToastContainer'
import { listSessions, createSession, fetchHistory, askQuestion } from '../lib/api'
import type { ChatSession } from '../lib/api'
import { useAuth } from '../contexts/AuthContext'
import { SUBJECT_ICONS, SUBJECT_COLORS } from '../lib/constants'
import type { Subject } from '../lib/constants'

export default function ChatPage() {
  const { isGuest } = useAuth()
  const [sessions, setSessions] = useState<ChatSession[]>([])
  const [activeSession, setActiveSession] = useState<ChatSession | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [loadingSessions, setLoadingSessions] = useState(true)
  const [loadingHistory, setLoadingHistory] = useState(false)
  const [asking, setAsking] = useState(false)
  const [showNewSession, setShowNewSession] = useState(false)
  const [showUpload, setShowUpload] = useState(false)
  const [toasts, setToasts] = useState<Toast[]>([])
  const historyAbortRef = useRef<AbortController | null>(null)
  const askAbortRef = useRef<AbortController | null>(null)
  const demoInitRef = useRef(false)

  const addToast = useCallback((type: Toast['type'], message: string) => {
    const id = `toast-${crypto.randomUUID()}`
    setToasts(prev => [...prev, { id, type, message }])
  }, [])

  const removeToast = useCallback((id: string) => {
    setToasts(prev => prev.filter(t => t.id !== id))
  }, [])

  const selectSession = useCallback(async (session: ChatSession) => {
    historyAbortRef.current?.abort()
    askAbortRef.current?.abort()

    const controller = new AbortController()
    historyAbortRef.current = controller

    setActiveSession(session)
    setMessages([])
    setAsking(false)
    setLoadingHistory(true)
    try {
      const res = await fetchHistory(session.id, controller.signal)
      if (controller.signal.aborted) return
      const mapped: Message[] = res.messages.map((m, i) => ({
        id: `${m.created_at ?? i}-${m.role}`,
        role: m.role as 'user' | 'assistant',
        content: m.content,
      }))
      setMessages(mapped)
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      if (controller.signal.aborted) return
      addToast('error', 'Failed to load chat history')
    } finally {
      if (historyAbortRef.current === controller) {
        setLoadingHistory(false)
      }
    }
  }, [addToast])

  const loadSessions = useCallback(async () => {
    setLoadingSessions(true)
    try {
      const res = await listSessions()
      if (res.sessions.length === 0 && isGuest && !demoInitRef.current) {
        demoInitRef.current = true
        const created = await createSession('Math')
        const refreshed = await listSessions()
        const target =
          refreshed.sessions.find(s => s.id === created.session_id) ??
          refreshed.sessions[0] ?? {
            id: created.session_id,
            subject: 'Math',
            created_at: new Date().toISOString(),
          }
        setSessions(refreshed.sessions.length > 0 ? refreshed.sessions : [target])
        await selectSession(target)
      } else {
        setSessions(res.sessions)
      }
    } catch {
      addToast('error', 'Failed to load sessions')
    } finally {
      setLoadingSessions(false)
    }
  }, [addToast, isGuest, selectSession])

  // Load sessions on mount and abort in-flight requests on unmount
  useEffect(() => {
    loadSessions()
    return () => {
      historyAbortRef.current?.abort()
      askAbortRef.current?.abort()
    }
  }, [loadSessions])

  async function handleSend(text: string) {
    if (!activeSession) return

    askAbortRef.current?.abort()
    const controller = new AbortController()
    askAbortRef.current = controller

    const userMsg: Message = {
      id: `user-${crypto.randomUUID()}`,
      role: 'user',
      content: text,
    }

    // Setup placeholder for AI message
    const aiMsgId = `ai-${crypto.randomUUID()}`
    const initialAiMsg: Message = {
      id: aiMsgId,
      role: 'assistant',
      content: '', // Will stream into this
      sources: [], // Sources aren't currently returned by the text stream
    }

    setMessages(prev => [...prev, userMsg, initialAiMsg])
    setAsking(true)

    try {
      await askQuestion(
        text,
        activeSession.subject,
        activeSession.id,
        (chunk) => {
          if (controller.signal.aborted) return
          setMessages(prev =>
            prev.map(m =>
              m.id === aiMsgId
                ? { ...m, content: m.content + chunk }
                : m
            )
          )
        },
        controller.signal,
        (sources) => {
          if (controller.signal.aborted) return
          setMessages(prev =>
            prev.map(m => (m.id === aiMsgId ? { ...m, sources } : m))
          )
        }
      )
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      if (controller.signal.aborted) return
      addToast('error', err instanceof Error ? err.message : 'Failed to get response')
      // Remove the optimistic messages on failure
      setMessages(prev => prev.filter(m => m.id !== userMsg.id && m.id !== aiMsgId))
    } finally {
      if (askAbortRef.current === controller) {
        setAsking(false)
      }
    }
  }

  function handleSessionCreated(session: ChatSession) {
    setSessions(prev => [session, ...prev])
    selectSession(session)
  }

  const subj = activeSession?.subject as Subject | undefined

  return (
    <div className="app-layout">
      <Sidebar
        sessions={sessions}
        activeSessionId={activeSession?.id ?? null}
        onSelectSession={selectSession}
        onNewSession={() => setShowNewSession(true)}
        onUpload={() => setShowUpload(true)}
        loading={loadingSessions}
      />

      <main className="chat-area">
        {!activeSession ? (
          <div className="no-session-screen">
            <div className="no-session-icon">🎓</div>
            <h2>Welcome to AI Sensei</h2>
            <p>Select a session from the sidebar or start a new chat to begin studying.</p>
            <button
              id="welcome-new-chat-btn"
              className="btn-primary"
              style={{ marginTop: 8 }}
              onClick={() => setShowNewSession(true)}
            >
              Start New Chat
            </button>
          </div>
        ) : (
          <>
            {/* Chat header */}
            <div className="chat-header">
              <div className="chat-header-info">
                <div
                  className="chat-subject-badge"
                  style={{
                    color: (subj && SUBJECT_COLORS[subj]) ?? 'var(--accent-primary)',
                    borderColor: (subj && SUBJECT_COLORS[subj]) ? `${SUBJECT_COLORS[subj]}44` : 'var(--border-moderate)',
                    background: (subj && SUBJECT_COLORS[subj]) ? `${SUBJECT_COLORS[subj]}11` : 'transparent',
                  }}
                >
                  <span>{(subj && SUBJECT_ICONS[subj]) ?? '📚'}</span>
                  <span>{activeSession.subject}</span>
                </div>
                {loadingHistory && (
                  <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Loading history…</span>
                )}
              </div>

            </div>

            {/* Messages */}
            <ChatWindow
              messages={messages}
              loading={asking || loadingHistory}
              subject={(activeSession.subject as Subject) ?? 'Physics'}
              onSuggestion={text => handleSend(text)}
            />

            {/* Input */}
            <MessageInput
              onSend={handleSend}
              disabled={asking || loadingHistory}
              placeholder={`Ask about ${activeSession.subject}…`}
            />
          </>
        )}
      </main>

      {/* Modals */}
      {showNewSession && (
        <NewSessionModal
          onClose={() => setShowNewSession(false)}
          onCreated={handleSessionCreated}
          onError={msg => addToast('error', msg)}
        />
      )}

      {showUpload && (
        <UploadModal
          onClose={() => setShowUpload(false)}
          onSuccess={msg => addToast('success', msg)}
          onError={msg => addToast('error', msg)}
          defaultSubject={(activeSession?.subject as Subject) ?? undefined}
        />
      )}

      <ToastContainer toasts={toasts} onRemove={removeToast} />
    </div>
  )
}
