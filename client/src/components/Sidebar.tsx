import { Link } from 'react-router-dom'
import {
  ArrowLeft,
  Moon,
  Plus,
  SignOut,
  Sun,
  UploadSimple,
  X,
} from '@phosphor-icons/react'
import { useAuth } from '../contexts/AuthContext'
import { useTheme } from '../contexts/ThemeContext'
import UploadedFilesList from './UploadedFilesList'
import { SUBJECT_COLORS } from '../lib/constants'
import type { Subject } from '../lib/constants'
import type { ChatSession, QuotaStatus, UploadedFile } from '../lib/api'

interface Props {
  sessions: ChatSession[]
  activeSession: ChatSession | null
  onSelectSession: (session: ChatSession) => void
  onNewSession: () => void
  onUpload: () => void
  loading: boolean
  activeFiles: string[]
  onToggleFile: (filename: string) => void
  onFilesLoaded: (files: UploadedFile[]) => void
  filesRefreshKey: number
  quota: QuotaStatus | null
  onError: (msg: string) => void
  mobileOpen?: boolean
  onCloseMobile?: () => void
}

function formatDate(iso: string) {
  const d = new Date(iso)
  const now = new Date()
  const diffDays = Math.floor((now.getTime() - d.getTime()) / (1000 * 60 * 60 * 24))
  if (diffDays === 0) return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  if (diffDays === 1) return 'Yesterday'
  if (diffDays < 7) return d.toLocaleDateString([], { weekday: 'short' })
  return d.toLocaleDateString([], { month: 'short', day: 'numeric' })
}

export default function Sidebar({
  sessions,
  activeSession,
  onSelectSession,
  onNewSession,
  onUpload,
  loading,
  activeFiles,
  onToggleFile,
  onFilesLoaded,
  filesRefreshKey,
  quota,
  onError,
  mobileOpen = false,
  onCloseMobile,
}: Props) {
  const { user, isGuest, signOut } = useAuth()
  const { theme, toggleTheme } = useTheme()

  const emailInitial = user?.email?.[0]?.toUpperCase() ?? '?'
  const shortEmail = user?.email ?? ''
  const activeSubject = activeSession?.subject as Subject | undefined
  const activeColor = activeSubject ? SUBJECT_COLORS[activeSubject] : 'var(--accent-primary)'

  return (
    <aside className={`sidebar workspace-sidebar ${mobileOpen ? 'open' : ''}`}>
      {/* Top navigation & active subject header */}
      <div className="sidebar-header">
        <div className="sidebar-top-row">
          <Link to="/dashboard" className="sidebar-back-link" onClick={onCloseMobile}>
            <ArrowLeft size={14} />
            <span>Subject Hub</span>
          </Link>
          {onCloseMobile && (
            <button
              type="button"
              className="icon-btn sidebar-mobile-close"
              onClick={onCloseMobile}
              aria-label="Close sidebar"
            >
              <X size={15} />
            </button>
          )}
        </div>

        <div className="sidebar-subject-header">
          <div className="sidebar-subject-title">
            <span
              className="sidebar-subject-dot"
              style={{ backgroundColor: activeColor }}
              aria-hidden="true"
            />
            <span className="sidebar-subject-name">
              {activeSubject ?? 'AI Sensei'}
            </span>
          </div>
          <button
            id="new-chat-btn"
            type="button"
            className="sidebar-new-chat-btn"
            onClick={onNewSession}
            title="New Chat"
          >
            <Plus size={14} />
            <span>New Chat</span>
          </button>
        </div>
      </div>

      {/* Study Materials & PDF Context Toggles */}
      <div className="sidebar-materials">
        <div className="sidebar-section-header">
          <span className="sidebar-section-label">Study Materials</span>
          <button
            id="upload-pdf-btn"
            type="button"
            className="sidebar-upload-btn"
            onClick={onUpload}
          >
            <UploadSimple size={14} />
            <span>Upload PDF</span>
          </button>
        </div>

        {activeSubject ? (
          <>
            <UploadedFilesList
              subject={activeSubject}
              activeFiles={activeFiles}
              onToggleFile={onToggleFile}
              onFilesLoaded={onFilesLoaded}
              onError={onError}
              refreshKey={filesRefreshKey}
              compact
            />
            <p className="sidebar-materials-hint">
              Toggle PDFs to scope AI answers
            </p>
          </>
        ) : (
          <p className="sidebar-materials-hint">
            Select or start a session to manage its PDFs.
          </p>
        )}
      </div>

      {/* Sessions list */}
      <div className="sidebar-sessions">
        {loading ? (
          <div className="sidebar-skeleton-list">
            {[1, 2, 3].map(i => (
              <div key={i} className="sidebar-skeleton-item">
                <div className="skeleton" style={{ width: 8, height: 8, borderRadius: '50%' }} />
                <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <div className="skeleton" style={{ height: 12, width: '60%', borderRadius: 4 }} />
                  <div className="skeleton" style={{ height: 10, width: '35%', borderRadius: 4 }} />
                </div>
              </div>
            ))}
          </div>
        ) : sessions.length === 0 ? (
          <div className="sidebar-empty-sessions">
            No sessions yet. Click <strong>New Chat</strong> to begin.
          </div>
        ) : (
          <>
            <div className="sessions-label">Recent Sessions</div>
            {sessions.map(session => {
              const subj = session.subject as Subject
              const color = SUBJECT_COLORS[subj] ?? 'var(--accent-primary)'
              const isActive = session.id === activeSession?.id

              return (
                <Link
                  key={session.id}
                  id={`session-${session.id}`}
                  to={`/chat/${session.id}`}
                  className={`session-item ${isActive ? 'active' : ''}`}
                  onClick={() => {
                    onSelectSession(session)
                    onCloseMobile?.()
                  }}
                  aria-current={isActive ? 'page' : undefined}
                >
                  <div
                    className="session-subject-dot"
                    style={{ backgroundColor: color }}
                    title={subj}
                  />
                  <div className="session-info">
                    <div className="session-subject-name">{subj}</div>
                    <div className="session-date">{formatDate(session.created_at)}</div>
                  </div>
                </Link>
              )
            })}
          </>
        )}
      </div>

      {/* Footer: Quiet Quota, Theme Toggle, Account & AI Disclosure */}
      <div className="sidebar-footer-wrap">
        {quota && (
          <div className="sidebar-quota" aria-label="Daily question quota">
            <span>{quota.used} / {quota.limit} questions today</span>
          </div>
        )}

        {isGuest ? (
          <div className="sidebar-footer sidebar-footer-demo">
            <div className="demo-footer-top">
              <span className="demo-mode-badge">Demo Mode</span>
              <div className="sidebar-footer-actions">
                <button
                  type="button"
                  className="icon-btn"
                  onClick={toggleTheme}
                  title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                  aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                >
                  {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
                </button>
                <button
                  id="demo-signin-btn"
                  className="demo-signin-btn"
                  onClick={signOut}
                  type="button"
                >
                  Sign In / Sign Up
                </button>
              </div>
            </div>
            <p className="demo-upload-note">Max 2 PDFs · 5 MB / 20 pages</p>
          </div>
        ) : (
          <div className="sidebar-footer">
            <div className="user-avatar">{emailInitial}</div>
            <span className="user-email" title={shortEmail}>{shortEmail}</span>
            <button
              type="button"
              className="icon-btn"
              onClick={toggleTheme}
              title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
              aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
            >
              {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
            </button>
            <button
              id="signout-btn"
              className="icon-btn"
              onClick={signOut}
              title="Sign out"
              aria-label="Sign out"
            >
              <SignOut size={15} />
            </button>
          </div>
        )}

        <p className="sidebar-ai-disclosure">
          Answers are AI-generated from your uploaded materials
        </p>
      </div>
    </aside>
  )
}
