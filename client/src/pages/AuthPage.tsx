import { Component, useEffect, useState, type ReactNode } from 'react'
import {
  BookOpen,
  BookOpenText,
  CaretDown,
  CaretUp,
  CheckCircle,
  FileText,
  Moon,
  Sun,
  WarningCircle,
} from '@phosphor-icons/react'
import { useAuth } from '../contexts/AuthContext'
import { useTheme, type Theme } from '../contexts/ThemeContext'
import { supabase } from '../lib/supabase'
import '../styles/tokens.css'
import '../styles/auth.css'

const THEME_STORAGE_KEY = 'ai_sensei_theme'

function getFallbackTheme(): Theme {
  if (typeof document !== 'undefined' && document.documentElement.dataset.theme === 'dark') {
    return 'dark'
  }
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY)
    if (stored === 'light' || stored === 'dark') return stored
  } catch {
    // Ignore storage access errors
  }
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  }
  return 'light'
}

class ThemeFallbackBoundary extends Component<
  { fallback: ReactNode; children: ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false }

  static getDerivedStateFromError() {
    return { hasError: true }
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback
    }
    return this.props.children
  }
}

function AuthPageWithTheme() {
  const { theme, toggleTheme } = useTheme()
  return <AuthPageView theme={theme} toggleTheme={toggleTheme} />
}

function AuthPageFallback() {
  const [theme, setTheme] = useState<Theme>(getFallbackTheme)

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme)
    } catch {
      // Ignore storage write errors
    }
  }, [theme])

  return (
    <AuthPageView
      theme={theme}
      toggleTheme={() => setTheme(prev => (prev === 'light' ? 'dark' : 'light'))}
    />
  )
}

function GoogleIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
      />
      <path
        fill="#34A853"
        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
      />
      <path
        fill="#FBBC05"
        d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.84z"
      />
      <path
        fill="#EA4335"
        d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
      />
    </svg>
  )
}

function AuthPageView({
  theme,
  toggleTheme,
}: {
  theme: Theme
  toggleTheme: () => void
}) {
  const [mode, setMode] = useState<'login' | 'signup'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [googleLoading, setGoogleLoading] = useState(false)
  const [demoLoading, setDemoLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [excerptOpen, setExcerptOpen] = useState(true)

  const { signIn, signUp, signInAsGuest } = useAuth()

  const anyBusy = demoLoading || googleLoading || loading

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    setSuccess('')
    setLoading(true)
    try {
      if (mode === 'login') {
        await signIn(email, password)
      } else {
        await signUp(email, password)
        setSuccess('Account created. Check your email to confirm, then sign in.')
        setMode('login')
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setLoading(false)
    }
  }

  async function handleGoogleSignIn() {
    setError('')
    setGoogleLoading(true)
    try {
      const { error: oauthError } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: {
          redirectTo: window.location.origin,
        },
      })
      if (oauthError) throw oauthError
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Google sign-in failed')
      setGoogleLoading(false)
    }
  }

  async function handleDemoSignIn() {
    setError('')
    setSuccess('')
    setDemoLoading(true)
    try {
      await signInAsGuest()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to start demo')
      setDemoLoading(false)
    }
  }

  function handleTabChange(nextMode: 'login' | 'signup') {
    setMode(nextMode)
    setError('')
    setSuccess('')
  }

  return (
    <div className="auth-split-page">
      {/* Left Column (45%): Auth & Guest Demo */}
      <section className="auth-left" aria-label="Authentication">
        <header className="auth-left-topbar">
          <div className="auth-brand">
            <span className="auth-brand-logo-wrap">
              <img
                src="/logo.svg"
                alt="AI Sensei logo"
                className="auth-brand-logo"
                width={32}
                height={32}
              />
            </span>
            <span className="auth-brand-name">AI Sensei</span>
          </div>

          <button
            type="button"
            className="auth-theme-toggle"
            onClick={toggleTheme}
            aria-label={theme === 'light' ? 'Switch to dark theme' : 'Switch to light theme'}
            title={theme === 'light' ? 'Switch to dark theme' : 'Switch to light theme'}
          >
            {theme === 'light' ? <Moon size={18} weight="regular" /> : <Sun size={18} weight="regular" />}
          </button>
        </header>

        <main className="auth-left-body">
          <h1 className="auth-heading">
            Ask your textbooks.
            <br />
            Verify every answer.
          </h1>
          <p className="auth-subtitle">
            Upload your textbooks and lecture PDFs, then ask questions grounded directly in your
            own study material.
          </p>

          <div className="auth-quick-actions">
            <button
              id="try-demo-btn"
              type="button"
              className="auth-btn-demo"
              onClick={handleDemoSignIn}
              disabled={anyBusy}
            >
              <BookOpenText size={17} weight="fill" aria-hidden="true" />
              {demoLoading ? 'Starting demo…' : 'Try Demo (No Sign-Up)'}
            </button>

            <button
              id="google-signin-btn"
              type="button"
              className="auth-btn-google"
              onClick={handleGoogleSignIn}
              disabled={anyBusy}
            >
              <GoogleIcon />
              {googleLoading ? 'Redirecting…' : 'Continue with Google'}
            </button>
          </div>

          <div className="auth-split-divider">
            <span>or</span>
          </div>

          <div className="auth-panel">
            <div className="auth-split-tabs" role="tablist" aria-label="Authentication mode">
              <button
                id="tab-login"
                type="button"
                role="tab"
                aria-selected={mode === 'login'}
                className={`auth-split-tab ${mode === 'login' ? 'active' : ''}`}
                onClick={() => handleTabChange('login')}
              >
                Sign In
              </button>
              <button
                id="tab-signup"
                type="button"
                role="tab"
                aria-selected={mode === 'signup'}
                className={`auth-split-tab ${mode === 'signup' ? 'active' : ''}`}
                onClick={() => handleTabChange('signup')}
              >
                Sign Up
              </button>
            </div>

            {error && (
              <div className="auth-alert auth-alert-error" role="alert">
                <WarningCircle size={16} weight="fill" className="auth-alert-icon" aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}

            {success && (
              <div className="auth-alert auth-alert-success" role="status">
                <CheckCircle size={16} weight="fill" className="auth-alert-icon" aria-hidden="true" />
                <span>{success}</span>
              </div>
            )}

            <form className="auth-split-form" onSubmit={handleSubmit}>
              <div className="auth-field">
                <label htmlFor="auth-email" className="auth-field-label">
                  Email
                </label>
                <input
                  id="auth-email"
                  type="email"
                  className="auth-field-input"
                  placeholder="you@example.com"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  required
                  autoComplete="email"
                  disabled={anyBusy}
                  aria-invalid={Boolean(error)}
                />
              </div>

              <div className="auth-field">
                <label htmlFor="auth-password" className="auth-field-label">
                  Password
                </label>
                <input
                  id="auth-password"
                  type="password"
                  className="auth-field-input"
                  placeholder="••••••••"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  required
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                  minLength={6}
                  disabled={anyBusy}
                  aria-invalid={Boolean(error)}
                />
              </div>

              <button
                id="auth-submit-btn"
                type="submit"
                className="auth-btn-submit"
                disabled={anyBusy}
              >
                {loading
                  ? mode === 'login'
                    ? 'Signing in…'
                    : 'Creating account…'
                  : mode === 'login'
                    ? 'Sign In'
                    : 'Create Account'}
              </button>
            </form>
          </div>
        </main>

        <footer className="auth-left-footer">
          Private by default — your uploaded PDFs and notes are visible only to you.
        </footer>
      </section>

      {/* Right Column (55%): Dot-Grid Surface & Interactive Citation Preview */}
      <aside className="auth-right" aria-label="Interactive citation preview">
        <img
          src="/zen-sensei.webp"
          alt=""
          aria-hidden="true"
          className="auth-corner-illustration"
        />

        <div className="auth-preview-stage">
          <div className="auth-preview-eyebrow">
            <BookOpen size={14} weight="regular" aria-hidden="true" />
            <span>Live Citation Preview</span>
          </div>

          <div className="auth-preview-card">
            <div className="auth-preview-card-header">
              <span>Subject · Physics</span>
              <span className="auth-preview-doc-tag">
                <FileText size={14} weight="regular" aria-hidden="true" />
                Physics_Ch4.pdf
              </span>
            </div>

            <div className="auth-preview-card-body">
              <div className="auth-preview-question">
                Why does momentum stay conserved during an elastic collision?
              </div>

              <div className="auth-preview-answer">
                <span className="auth-preview-answer-label">AI Sensei</span>
                <p>
                  In an isolated system with no net external force, the internal impulse exerted by
                  object A on B is equal and opposite to B on A, so total linear momentum before
                  and after impact remains constant.{' '}
                  <button
                    type="button"
                    className="auth-inline-cite"
                    onClick={() => setExcerptOpen(prev => !prev)}
                    aria-label="Toggle source 1 excerpt"
                  >
                    [1]
                  </button>
                </p>

                <button
                  type="button"
                  className="auth-citation-pill"
                  aria-expanded={excerptOpen}
                  aria-controls="auth-citation-excerpt"
                  onClick={() => setExcerptOpen(prev => !prev)}
                >
                  <span>[1] Physics_Ch4.pdf · p. 94</span>
                  {excerptOpen ? (
                    <CaretUp size={13} weight="bold" aria-hidden="true" />
                  ) : (
                    <CaretDown size={13} weight="bold" aria-hidden="true" />
                  )}
                </button>

                {excerptOpen && (
                  <div id="auth-citation-excerpt" className="auth-excerpt-drawer">
                    <div className="auth-excerpt-header">
                      <span>Source Excerpt · Page 94</span>
                      <span>Chapter 4: Conservation Laws</span>
                    </div>
                    <p className="auth-excerpt-quote">
                      “By Newton’s third law, F₁₂ = −F₂₁ at every instant of contact. Integrating
                      over the collision interval Δt yields Δp₁ + Δp₂ = 0, confirming that total
                      momentum P = p₁ + p₂ is conserved whenever external impulse is zero.”
                    </p>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </aside>
    </div>
  )
}

export default function AuthPage() {
  return (
    <ThemeFallbackBoundary fallback={<AuthPageFallback />}>
      <AuthPageWithTheme />
    </ThemeFallbackBoundary>
  )
}
