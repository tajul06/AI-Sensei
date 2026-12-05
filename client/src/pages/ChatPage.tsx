import { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import {
  ArrowClockwise,
  BookOpen,
  GraduationCap,
  List,
  StopCircle,
} from '@phosphor-icons/react'
import Sidebar from '../components/Sidebar'
import ChatWindow, { normalizeSources } from '../components/ChatWindow'
import MessageInput from '../components/MessageInput'
import SourcesDrawer from '../components/SourcesDrawer'
import NewSessionModal from '../components/NewSessionModal'
import UploadModal from '../components/UploadModal'
import ToastContainer from '../components/ToastContainer'
import type { Message } from '../components/ChatWindow'
import type { Toast } from '../components/ToastContainer'
import {
  askQuestion,
  createSession,
  fetchHistory,
  getQuota,
  listSessions,
} from '../lib/api'
import type {
  ChatSession,
  LeanSource,
  QuotaStatus,
  RetrievalStage,
  UploadedFile,
} from '../lib/api'
import { useAuth } from '../contexts/AuthContext'
import { SUBJECT_COLORS } from '../lib/constants'
import type { Subject } from '../lib/constants'
import '../styles/workspace.css'

const STAGE_LABELS: Record<RetrievalStage, string> = {
  searching: 'Searching study materials…',
  reranking: 'Selecting best passages…',
  answering: 'Writing answer…',
}

export default function ChatPage() {
  const { isGuest } = useAuth()
  const { sessionId } = useParams<{ sessionId?: string }>()
  const navigate = useNavigate()

  const [sessions, setSessions] = useState<ChatSession[]>([])
  const [activeSession, setActiveSession] = useState<ChatSession | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [loadingSessions, setLoadingSessions] = useState(true)
  const [loadingHistory, setLoadingHistory] = useState(false)
  const [asking, setAsking] = useState(false)
  const [retrievalStage, setRetrievalStage] = useState<RetrievalStage | null>(null)
  const [lastFailedPrompt, setLastFailedPrompt] = useState<string | null>(null)

  const [activeFiles, setActiveFiles] = useState<string[]>([])
  const [subjectHasFiles, setSubjectHasFiles] = useState(false)
  const [filesRefreshKey, setFilesRefreshKey] = useState(0)
  const [quota, setQuota] = useState<QuotaStatus | null>(null)

  const [drawerOpen, setDrawerOpen] = useState(false)
  const [drawerSources, setDrawerSources] = useState<LeanSource[] | null>(null)
  const [selectedCitationIndex, setSelectedCitationIndex] = useState<number | null>(null)
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false)

  const [showNewSession, setShowNewSession] = useState(false)
  const [showUpload, setShowUpload] = useState(false)
  const [toasts, setToasts] = useState<Toast[]>([])

  const historyAbortRef = useRef<AbortController | null>(null)
  const askAbortRef = useRef<AbortController | null>(null)
  const demoInitRef = useRef(false)
  const activeSessionIdRef = useRef<string | null>(null)
  const activeFilesSubjectRef = useRef<string | null>(null)
  const knownFilenamesRef = useRef<Set<string>>(new Set())
  const navigateRef = useRef(navigate)

  useEffect(() => {
    navigateRef.current = navigate
  }, [navigate])

  const addToast = useCallback((type: Toast['type'], message: string) => {
    const id = `toast-${crypto.randomUUID()}`
    setToasts(prev => [...prev, { id, type, message }])
  }, [])

  const removeToast = useCallback((id: string) => {
    setToasts(prev => prev.filter(t => t.id !== id))
  }, [])

  const refreshQuota = useCallback(() => {
    getQuota()
      .then(setQuota)
      .catch(() => {
        // Quota display is non-critical; ignore transient errors
      })
  }, [])

  const selectSession = useCallback(async (session: ChatSession) => {
    historyAbortRef.current?.abort()
    askAbortRef.current?.abort()

    const controller = new AbortController()
    historyAbortRef.current = controller
    activeSessionIdRef.current = session.id

    setActiveSession(session)
    if (activeFilesSubjectRef.current !== session.subject) {
      activeFilesSubjectRef.current = null
      knownFilenamesRef.current = new Set()
      setActiveFiles([])
      setSubjectHasFiles(false)
    }
    setMessages([])
    setAsking(false)
    setRetrievalStage(null)
    setLastFailedPrompt(null)
    setDrawerSources(null)
    setSelectedCitationIndex(null)
    setLoadingHistory(true)

    try {
      const res = await fetchHistory(session.id, controller.signal)
      if (controller.signal.aborted) return
      const mapped: Message[] = res.messages.map((m, i) => ({
        id: `${m.created_at ?? i}-${m.role}`,
        role: m.role as 'user' | 'assistant',
        content: m.content,
        sources: m.sources,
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
        const nextSessions = refreshed.sessions.length > 0 ? refreshed.sessions : [target]
        setSessions(nextSessions)
        navigateRef.current(`/chat/${target.id}`, { replace: true })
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

  // Load sessions and quota on mount, abort in-flight requests on unmount
  useEffect(() => {
    loadSessions()
    refreshQuota()
    return () => {
      historyAbortRef.current?.abort()
      askAbortRef.current?.abort()
    }
  }, [loadSessions, refreshQuota])

  // Sync URL :sessionId with activeSession
  useEffect(() => {
    if (loadingSessions || sessions.length === 0) return

    if (sessionId) {
      const match = sessions.find(s => s.id === sessionId)
      if (match && activeSessionIdRef.current !== match.id) {
        selectSession(match)
      }
      return
    }

    if (!activeSessionIdRef.current) {
      const first = sessions[0]
      navigate(`/chat/${first.id}`, { replace: true })
      selectSession(first)
    }
  }, [loadingSessions, navigate, selectSession, sessionId, sessions])

  const handleFilesLoaded = useCallback((files: UploadedFile[]) => {
    const filenames = files.map(f => f.filename)
    const subject = activeSession?.subject ?? null
    setSubjectHasFiles(files.length > 0)

    if (activeFilesSubjectRef.current !== subject) {
      activeFilesSubjectRef.current = subject
      knownFilenamesRef.current = new Set(filenames)
      setActiveFiles(filenames)
      return
    }

    const previousKnown = knownFilenamesRef.current
    knownFilenamesRef.current = new Set(filenames)

    setActiveFiles(prev => {
      const kept = prev.filter(name => filenames.includes(name))
      const newlyAdded = filenames.filter(name => !previousKnown.has(name))
      return [...kept, ...newlyAdded]
    })
  }, [activeSession?.subject])

  const handleToggleFile = useCallback((filename: string) => {
    setActiveFiles(prev =>
      prev.includes(filename) ? prev.filter(f => f !== filename) : [...prev, filename]
    )
  }, [])

  const handleSend = useCallback(async (text: string) => {
    if (!activeSession) return

    askAbortRef.current?.abort()
    const controller = new AbortController()
    askAbortRef.current = controller

    const userMsg: Message = {
      id: `user-${crypto.randomUUID()}`,
      role: 'user',
      content: text,
    }

    const aiMsgId = `ai-${crypto.randomUUID()}`
    const initialAiMsg: Message = {
      id: aiMsgId,
      role: 'assistant',
      content: '',
      sources: [],
    }

    setMessages(prev => [...prev, userMsg, initialAiMsg])
    setAsking(true)
    setRetrievalStage('searching')
    setLastFailedPrompt(null)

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
        },
        (stage) => {
          if (controller.signal.aborted) return
          setRetrievalStage(stage)
        },
        activeFilesSubjectRef.current === activeSession.subject ? activeFiles : undefined
      )
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      if (controller.signal.aborted) return
      addToast('error', err instanceof Error ? err.message : 'Failed to get response')
      setLastFailedPrompt(text)
      setMessages(prev => prev.filter(m => m.id !== userMsg.id && m.id !== aiMsgId))
    } finally {
      if (askAbortRef.current === controller) {
        setAsking(false)
        setRetrievalStage(null)
        refreshQuota()
      }
    }
  }, [activeFiles, activeSession, addToast, refreshQuota])

  function handleStop() {
    askAbortRef.current?.abort()
    setAsking(false)
    setRetrievalStage(null)
    setMessages(prev => {
      if (prev.length === 0) return prev
      const last = prev[prev.length - 1]
      if (last.role !== 'assistant') return prev
      if (last.content === '') {
        return prev.slice(0, -1)
      }
      return [...prev.slice(0, -1), { ...last, aborted: true }]
    })
  }

  function handleRetry(messageIndex?: number) {
    if (typeof messageIndex === 'number') {
      for (let i = messageIndex - 1; i >= 0; i--) {
        if (messages[i].role === 'user') {
          handleSend(messages[i].content)
          return
        }
      }
      return
    }
    if (!lastFailedPrompt) return
    const prompt = lastFailedPrompt
    setLastFailedPrompt(null)
    handleSend(prompt)
  }

  const handleOpenCitation = useCallback((index: number, sources?: LeanSource[]) => {
    setDrawerSources(sources ?? null)
    setSelectedCitationIndex(index)
    setDrawerOpen(true)
  }, [])

  const handleHighlightSources = useCallback(() => {
    setMobileSidebarOpen(true)
    const materialsEl = document.querySelector('.sidebar-materials')
    if (materialsEl && typeof materialsEl.scrollIntoView === 'function') {
      materialsEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    }
    const firstToggle = document.querySelector<HTMLButtonElement>('.sidebar-materials .file-toggle-btn')
    firstToggle?.focus()
  }, [])

  function handleSessionCreated(session: ChatSession) {
    setSessions(prev => [session, ...prev])
    navigate(`/chat/${session.id}`)
    selectSession(session)
  }

  const latestSources = useMemo<LeanSource[]>(() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      const msg = messages[i]
      if (msg.role === 'assistant' && msg.sources && msg.sources.length > 0) {
        return normalizeSources(msg.sources)
      }
    }
    return []
  }, [messages])

  const subj = activeSession?.subject as Subject | undefined
  const subjectColor = (subj && SUBJECT_COLORS[subj]) ?? 'var(--accent-primary)'

  return (
    <div className={`workspace-shell ${drawerOpen ? 'drawer-open' : ''}`}>
      {mobileSidebarOpen && (
        <div
          className="workspace-backdrop"
          onClick={() => setMobileSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      <Sidebar
        sessions={sessions}
        activeSession={activeSession}
        onSelectSession={selectSession}
        onNewSession={() => setShowNewSession(true)}
        onUpload={() => setShowUpload(true)}
        loading={loadingSessions}
        activeFiles={activeFiles}
        onToggleFile={handleToggleFile}
        onFilesLoaded={handleFilesLoaded}
        filesRefreshKey={filesRefreshKey}
        quota={quota}
        onError={msg => addToast('error', msg)}
        mobileOpen={mobileSidebarOpen}
        onCloseMobile={() => setMobileSidebarOpen(false)}
      />

      <main className="workspace-main">
        {!activeSession ? (
          <div className="no-session-screen">
            <div className="no-session-icon">
              <GraduationCap size={32} />
            </div>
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
            <header className="workspace-header">
              <div className="workspace-header-left">
                <button
                  type="button"
                  className="icon-btn workspace-mobile-menu-btn"
                  onClick={() => setMobileSidebarOpen(true)}
                  aria-label="Open sidebar"
                >
                  <List size={18} />
                </button>

                <div className="workspace-subject-pill">
                  <span
                    className="workspace-subject-dot"
                    style={{ backgroundColor: subjectColor }}
                    aria-hidden="true"
                  />
                  <span>{activeSession.subject}</span>
                </div>

                {loadingHistory && (
                  <span className="workspace-status-text">Loading history…</span>
                )}
                {asking && retrievalStage && (
                  <span className="workspace-status-text" role="status">
                    {STAGE_LABELS[retrievalStage] ?? retrievalStage}
                  </span>
                )}
              </div>

              <div className="workspace-header-actions">
                {asking && (
                  <button
                    type="button"
                    className="workspace-action-btn stop"
                    onClick={handleStop}
                  >
                    <StopCircle size={15} />
                    <span>Stop</span>
                  </button>
                )}

                {!asking && lastFailedPrompt && (
                  <button
                    type="button"
                    className="workspace-action-btn"
                    onClick={() => handleRetry()}
                  >
                    <ArrowClockwise size={15} />
                    <span>Retry</span>
                  </button>
                )}

                <button
                  type="button"
                  className={`workspace-action-btn ${drawerOpen ? 'active' : ''}`}
                  onClick={() => {
                    setDrawerSources(null)
                    setDrawerOpen(o => !o)
                  }}
                  aria-expanded={drawerOpen}
                  aria-label="Toggle sources drawer"
                >
                  <BookOpen size={15} />
                  <span>Sources</span>
                  {latestSources.length > 0 && (
                    <span className="workspace-sources-count">{latestSources.length}</span>
                  )}
                </button>
              </div>
            </header>

            <div className="workspace-stream">
              <ChatWindow
                messages={messages}
                loading={asking || loadingHistory}
                asking={asking}
                retrievalStage={retrievalStage}
                subject={(activeSession.subject as Subject) ?? 'Physics'}
                isGuest={isGuest}
                onSuggestion={text => handleSend(text)}
                onCitationClick={handleOpenCitation}
                onRetry={handleRetry}
                onOpenUpload={() => setShowUpload(true)}
                onHighlightSources={handleHighlightSources}
              />

              <MessageInput
                onSend={handleSend}
                disabled={asking || loadingHistory}
                isStreaming={asking}
                onStop={handleStop}
                placeholder={`Ask about ${activeSession.subject}…`}
                noActiveSources={subjectHasFiles && activeFiles.length === 0}
              />
            </div>
          </>
        )}
      </main>

      <SourcesDrawer
        open={drawerOpen}
        sources={drawerSources ?? latestSources}
        selectedCitationIndex={selectedCitationIndex}
        onClose={() => setDrawerOpen(false)}
      />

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
          onSuccess={msg => {
            addToast('success', msg)
            setFilesRefreshKey(k => k + 1)
          }}
          onError={msg => addToast('error', msg)}
          defaultSubject={(activeSession?.subject as Subject) ?? undefined}
        />
      )}

      <ToastContainer toasts={toasts} onRemove={removeToast} />
    </div>
  )
}
