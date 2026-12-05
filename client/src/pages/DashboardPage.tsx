import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  CheckCircle,
  MagnifyingGlass,
  Moon,
  SignOut,
  Sun,
  UploadSimple,
} from '@phosphor-icons/react'
import SubjectIcon from '../components/SubjectIcon'
import ToastContainer, { type Toast } from '../components/ToastContainer'
import UploadModal from '../components/UploadModal'
import { useAuth } from '../contexts/AuthContext'
import { useTheme } from '../contexts/ThemeContext'
import {
  createSession,
  getQuota,
  listSessions,
  listUploadedFiles,
  type ChatSession,
  type QuotaStatus,
} from '../lib/api'
import {
  SUBJECTS,
  type Subject,
} from '../lib/constants'
import '../styles/dashboard.css'

const DEMO_SAMPLE_SUBJECTS = new Set<string>(['Math', 'Chemistry', 'History'])

function formatSessionTimestamp(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return 'Recent session'

  const diffMs = Date.now() - date.getTime()
  const diffMins = Math.floor(diffMs / 60_000)
  if (diffMins < 1) return 'Just now'
  if (diffMins < 60) return `${diffMins}m ago`
  const diffHours = Math.floor(diffMins / 60)
  if (diffHours < 24) return `${diffHours}h ago`
  const diffDays = Math.floor(diffHours / 24)
  if (diffDays < 7) return `${diffDays}d ago`

  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

export default function DashboardPage() {
  const navigate = useNavigate()
  const { user, isGuest, signOut } = useAuth()
  const { theme, toggleTheme } = useTheme()

  const [sessions, setSessions] = useState<ChatSession[]>([])
  const [quota, setQuota] = useState<QuotaStatus | null>(null)
  const [fileCounts, setFileCounts] = useState<Partial<Record<Subject, number>>>({})
  const [searchQuery, setSearchQuery] = useState('')
  const [creatingSubject, setCreatingSubject] = useState<Subject | null>(null)
  const [uploadSubject, setUploadSubject] = useState<Subject | null>(null)
  const [toasts, setToasts] = useState<Toast[]>([])

  const addToast = useCallback((type: Toast['type'], message: string) => {
    const id = `toast-${crypto.randomUUID()}`
    setToasts(prev => [...prev, { id, type, message }])
  }, [])

  const removeToast = useCallback((id: string) => {
    setToasts(prev => prev.filter(t => t.id !== id))
  }, [])

  useEffect(() => {
    let active = true

    listSessions()
      .then(res => {
        if (!active) return
        const sorted = [...res.sessions].sort(
          (a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)
        )
        setSessions(sorted.slice(0, 4))
      })
      .catch(() => {
        // Keep dashboard usable even if sessions fail to load
      })

    getQuota()
      .then(res => {
        if (!active) return
        setQuota(res)
      })
      .catch(() => {
        // Quota badge stays hidden if unavailable
      })

    Promise.allSettled(
      SUBJECTS.map(async subject => {
        const res = await listUploadedFiles(subject)
        return [subject, res.files.length] as const
      })
    ).then(results => {
      if (!active) return
      const next: Partial<Record<Subject, number>> = {}
      for (const item of results) {
        if (item.status === 'fulfilled') {
          next[item.value[0]] = item.value[1]
        }
      }
      setFileCounts(next)
    })

    return () => {
      active = false
    }
  }, [])

  const filteredSubjects = SUBJECTS.filter(subject =>
    subject.toLowerCase().includes(searchQuery.trim().toLowerCase())
  )

  async function handleStartStudying(subject: Subject) {
    if (creatingSubject) return
    setCreatingSubject(subject)
    try {
      const { session_id } = await createSession(subject)
      navigate(`/chat/${session_id}`)
    } catch (err: unknown) {
      addToast('error', err instanceof Error ? err.message : 'Failed to start session')
      setCreatingSubject(null)
    }
  }

  return (
    <div className="dashboard-page">
      <header className="dashboard-header">
        <div className="dashboard-header-inner">
          <Link to="/dashboard" className="dashboard-brand" aria-label="AI Sensei Subject Hub">
            <img src="/logo.svg" alt="" className="dashboard-brand-logo" />
            <span className="dashboard-brand-name">AI Sensei</span>
          </Link>

          <div className="dashboard-header-actions">
            {quota && (
              <span className="dashboard-quota" aria-label="Daily question quota">
                {quota.used} / {quota.limit} questions today
              </span>
            )}

            {isGuest ? (
              <span className="dashboard-guest-pill">Demo Guest</span>
            ) : (
              user?.email && <span className="dashboard-user-email">{user.email}</span>
            )}

            <button
              type="button"
              className="dashboard-icon-btn"
              onClick={toggleTheme}
              aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
              title={theme === 'dark' ? 'Light mode' : 'Dark mode'}
            >
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
            </button>

            <button
              type="button"
              className="dashboard-signout-btn"
              onClick={() => void signOut()}
            >
              <SignOut size={16} aria-hidden="true" />
              <span>{isGuest ? 'Exit Demo' : 'Sign Out'}</span>
            </button>
          </div>
        </div>
      </header>

      <main className="dashboard-main">
        <section className="dashboard-intro">
          <h1 className="dashboard-title">Subject Hub</h1>
          <p className="dashboard-subtitle">
            Choose a subject to start a study session or upload your own PDF notes.
          </p>
        </section>

        {sessions.length > 0 && (
          <section className="dashboard-section" aria-labelledby="continue-studying-heading">
            <div className="dashboard-section-header">
              <h2 id="continue-studying-heading" className="dashboard-section-title">
                Continue Studying
              </h2>
              <span className="dashboard-section-meta">Recent sessions</span>
            </div>

            <div className="continue-grid">
              {sessions.map(sess => (
                <Link
                  key={sess.id}
                  to={`/chat/${sess.id}`}
                  className="continue-card"
                >
                  <div className="continue-card-left">
                    <span className="continue-icon-wrap">
                      <SubjectIcon subject={sess.subject} size={18} />
                    </span>
                    <span className="continue-card-text">
                      <span className="continue-card-subject">{sess.subject}</span>
                      <span className="continue-card-time">
                        {formatSessionTimestamp(sess.created_at)}
                      </span>
                    </span>
                  </div>
                  <ArrowRight size={16} className="continue-card-arrow" aria-hidden="true" />
                </Link>
              ))}
            </div>
          </section>
        )}

        <section className="dashboard-section" aria-labelledby="subjects-heading">
          <div className="dashboard-section-header">
            <div className="dashboard-section-title-group">
              <h2 id="subjects-heading" className="dashboard-section-title">
                All Subjects
              </h2>
              <span className="dashboard-section-meta">{filteredSubjects.length} subjects</span>
            </div>

            <label className="subject-search-wrap">
              <MagnifyingGlass size={14} className="subject-search-icon" aria-hidden="true" />
              <input
                type="search"
                className="subject-search-input"
                placeholder="Filter subjects…"
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
                aria-label="Filter subjects"
              />
            </label>
          </div>

          <div className="subject-grid">
            {filteredSubjects.map(subject => {
              const isSampleReady = isGuest && DEMO_SAMPLE_SUBJECTS.has(subject)
              const isCreating = creatingSubject === subject
              const count = fileCounts[subject]
              const docStatus =
                count === undefined
                  ? isSampleReady
                    ? '1 PDF · Ready'
                    : 'No PDFs yet'
                  : count === 0
                    ? 'No PDFs yet'
                    : `${count} ${count === 1 ? 'PDF' : 'PDFs'} · Ready`

              return (
                <article
                  key={subject}
                  className="subject-card"
                  role="button"
                  tabIndex={0}
                  onClick={() => void handleStartStudying(subject)}
                  onKeyDown={e => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      void handleStartStudying(subject)
                    }
                  }}
                  aria-disabled={creatingSubject !== null}
                >
                  <div>
                    <div className="subject-card-top">
                      <div className="subject-card-identity">
                        <span className="subject-icon-box">
                          <SubjectIcon subject={subject} size={22} monochrome />
                        </span>
                        <h3 className="subject-card-name">{subject}</h3>
                      </div>

                      {isSampleReady && (
                        <span className="subject-sample-badge">
                          <CheckCircle size={12} weight="fill" aria-hidden="true" />
                          Sample PDF · Ready
                        </span>
                      )}
                    </div>

                    <p className="subject-status-mono">{docStatus}</p>
                  </div>

                  <div className="subject-card-actions">
                    <span className="subject-open-label">
                      <span>{isCreating ? 'Opening…' : 'Open'}</span>
                      <ArrowRight size={14} aria-hidden="true" />
                    </span>

                    <button
                      type="button"
                      className="subject-btn-secondary"
                      onClick={e => {
                        e.stopPropagation()
                        setUploadSubject(subject)
                      }}
                      disabled={creatingSubject !== null}
                    >
                      <UploadSimple size={14} aria-hidden="true" />
                      <span>Upload PDF</span>
                    </button>
                  </div>
                </article>
              )
            })}
          </div>
        </section>
      </main>

      {uploadSubject && (
        <UploadModal
          defaultSubject={uploadSubject}
          onClose={() => setUploadSubject(null)}
          onSuccess={msg => {
            addToast('success', msg)
            const target = uploadSubject
            listUploadedFiles(target)
              .then(res => {
                setFileCounts(prev => ({ ...prev, [target]: res.files.length }))
              })
              .catch(() => {})
          }}
          onError={msg => addToast('error', msg)}
        />
      )}

      <ToastContainer toasts={toasts} onRemove={removeToast} />
    </div>
  )
}
