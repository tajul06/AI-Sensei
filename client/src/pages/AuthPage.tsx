import { useState } from 'react'
import { useAuth } from '../contexts/AuthContext'
import { supabase } from '../lib/supabase'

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

export default function AuthPage() {
  const [mode, setMode] = useState<'login' | 'signup'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [googleLoading, setGoogleLoading] = useState(false)
  const [demoLoading, setDemoLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const { signIn, signUp, signInAsGuest } = useAuth()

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
      const { error } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: {
          redirectTo: window.location.origin,
        },
      })
      if (error) throw error
      // Page will redirect to Google — no need to setLoading(false)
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

  return (
    <div className="auth-page">

      {/* Hero: logo + big serif headline + subtitle */}
      <div className="auth-hero">
        <div className="auth-hero-logo">
          <div className="auth-hero-logo-icon">🎓</div>
          <span className="auth-hero-logo-name">AI Sensei</span>
        </div>
        <h1>Study smarter,<br />not harder</h1>
        <p className="auth-hero-sub">
          Upload your textbooks and notes, then ask questions —
          answers grounded in your own study material.
        </p>
      </div>

      {/* Minimal auth card */}
      <div className="auth-card">
        {/* 1-click Demo */}
        <button
          id="try-demo-btn"
          className="btn-demo"
          onClick={handleDemoSignIn}
          disabled={demoLoading || googleLoading || loading}
          type="button"
        >
          {demoLoading ? 'Starting demo…' : 'Try Demo (No Sign-Up)'}
        </button>

        {/* Google OAuth */}
        <button
          id="google-signin-btn"
          className="btn-google"
          onClick={handleGoogleSignIn}
          disabled={demoLoading || googleLoading || loading}
          type="button"
        >
          <GoogleIcon />
          {googleLoading ? 'Redirecting…' : 'Continue with Google'}
        </button>

        <div className="auth-divider"><span>or</span></div>

        <div className="auth-tabs">
          <button
            id="tab-login"
            className={`auth-tab ${mode === 'login' ? 'active' : ''}`}
            onClick={() => { setMode('login'); setError(''); setSuccess('') }}
          >
            Sign In
          </button>
          <button
            id="tab-signup"
            className={`auth-tab ${mode === 'signup' ? 'active' : ''}`}
            onClick={() => { setMode('signup'); setError(''); setSuccess('') }}
          >
            Sign Up
          </button>
        </div>

        {error && <div className="auth-error" role="alert" style={{ marginBottom: 12 }}>{error}</div>}
        {success && <div className="auth-success" role="status" style={{ marginBottom: 12 }}>{success}</div>}

        <form className="auth-form" onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="auth-email">Email</label>
            <input
              id="auth-email"
              type="email"
              className="form-input"
              placeholder="you@example.com"
              value={email}
              onChange={e => setEmail(e.target.value)}
              required
              autoComplete="email"
            />
          </div>
          <div className="form-group">
            <label htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              type="password"
              className="form-input"
              placeholder="••••••••"
              value={password}
              onChange={e => setPassword(e.target.value)}
              required
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              minLength={6}
            />
          </div>
          <button
            id="auth-submit-btn"
            type="submit"
            className="btn-primary"
            disabled={demoLoading || loading || googleLoading}
          >
            {loading
              ? mode === 'login' ? 'Signing in…' : 'Creating account…'
              : mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </form>
      </div>

      {/* Feature bullets below card */}
      <div className="auth-features-outer">
        <ul>
          <li>
            <span className="feat-check">✓</span>
            <span><strong>Subject-aware tutoring</strong> — Physics, Biology, History, and more</span>
          </li>
          <li>
            <span className="feat-check">✓</span>
            <span><strong>Upload your own PDFs</strong> — answers from your material, not the web</span>
          </li>
          <li>
            <span className="feat-check">✓</span>
            <span><strong>Follow-up questions remembered</strong> within each session</span>
          </li>
          <li>
            <span className="feat-check">✓</span>
            <span><strong>Private</strong> — your uploads are only visible to you</span>
          </li>
        </ul>
      </div>

    </div>
  )
}
