import { describe, it, expect, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'

const getSessionMock = vi.fn()

vi.mock('../lib/supabase', () => ({
  supabase: {
    auth: {
      getSession: (...args: unknown[]) => getSessionMock(...args),
      onAuthStateChange: () => ({
        data: { subscription: { unsubscribe: vi.fn() } },
      }),
    },
  },
}))

import { AuthProvider, useAuth } from './AuthContext'

function StatusProbe() {
  const { loading, user } = useAuth()
  return <div>{loading ? 'loading' : user ? 'authed' : 'anon'}</div>
}

describe('AuthContext', () => {
  it('sets loading to false even if getSession rejects', async () => {
    getSessionMock.mockRejectedValueOnce(new Error('network down'))

    render(
      <AuthProvider>
        <StatusProbe />
      </AuthProvider>
    )

    await waitFor(() => {
      expect(screen.getByText('anon')).toBeInTheDocument()
    })
  })
})
