import React, { createContext, useContext, useEffect, useState } from 'react'
import type { Session, User } from '@supabase/supabase-js'
import { supabase } from '../lib/supabase'
import {
  GUEST_SESSION_KEY,
  getStoredGuestSession,
  requestGuestSession,
} from '../lib/api'

interface AuthContextType {
  user: User | null
  session: Session | null
  loading: boolean
  isGuest: boolean
  signIn: (email: string, password: string) => Promise<void>
  signUp: (email: string, password: string) => Promise<void>
  signInAsGuest: () => Promise<void>
  signOut: () => Promise<void>
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

function createGuestUser(userId: string): User {
  return { id: userId, email: 'Demo Guest' } as User
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [session, setSession] = useState<Session | null>(null)
  const [loading, setLoading] = useState(true)
  const [isGuest, setIsGuest] = useState(false)

  useEffect(() => {
    let mounted = true
    supabase.auth
      .getSession()
      .then(({ data }) => {
        if (!mounted) return
        if (data.session) {
          setSession(data.session)
          setUser(data.session.user)
          setIsGuest(false)
        } else {
          const guest = getStoredGuestSession()
          setSession(null)
          if (guest) {
            setIsGuest(true)
            setUser(createGuestUser(guest.user_id))
          } else {
            setIsGuest(false)
            setUser(null)
          }
        }
      })
      .catch(() => {
        if (!mounted) return
        const guest = getStoredGuestSession()
        setSession(null)
        if (guest) {
          setIsGuest(true)
          setUser(createGuestUser(guest.user_id))
        } else {
          setIsGuest(false)
          setUser(null)
        }
      })
      .finally(() => {
        if (mounted) setLoading(false)
      })

    const { data: listener } = supabase.auth.onAuthStateChange((_event, sess) => {
      if (sess) {
        localStorage.removeItem(GUEST_SESSION_KEY)
        setIsGuest(false)
        setSession(sess)
        setUser(sess.user)
      } else {
        const guest = getStoredGuestSession()
        setSession(null)
        if (guest) {
          setIsGuest(true)
          setUser(createGuestUser(guest.user_id))
        } else {
          setIsGuest(false)
          setUser(null)
        }
      }
    })

    return () => {
      mounted = false
      listener.subscription.unsubscribe()
    }
  }, [])

  async function signIn(email: string, password: string) {
    const { error } = await supabase.auth.signInWithPassword({ email, password })
    if (error) throw error
  }

  async function signUp(email: string, password: string) {
    const { error } = await supabase.auth.signUp({ email, password })
    if (error) throw error
  }

  async function signInAsGuest() {
    const data = await requestGuestSession()
    localStorage.setItem(GUEST_SESSION_KEY, JSON.stringify(data))
    setSession(null)
    setIsGuest(true)
    setUser(createGuestUser(data.user_id))
  }

  async function signOut() {
    localStorage.removeItem(GUEST_SESSION_KEY)
    setIsGuest(false)
    setSession(null)
    setUser(null)
    await supabase.auth.signOut()
  }

  return (
    <AuthContext.Provider value={{ user, session, loading, isGuest, signIn, signUp, signInAsGuest, signOut }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
