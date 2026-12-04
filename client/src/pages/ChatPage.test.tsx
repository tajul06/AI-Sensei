import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'

const listSessionsMock = vi.fn()
const fetchHistoryMock = vi.fn()
const askQuestionMock = vi.fn()

vi.mock('../lib/api', () => ({
  listSessions: (...args: unknown[]) => listSessionsMock(...args),
  fetchHistory: (...args: unknown[]) => fetchHistoryMock(...args),
  askQuestion: (...args: unknown[]) => askQuestionMock(...args),
}))

vi.mock('../contexts/AuthContext', () => ({
  useAuth: () => ({
    user: { email: 'student@example.com' },
    signOut: vi.fn(),
  }),
}))

import ChatPage from './ChatPage'

describe('ChatPage', () => {
  beforeEach(() => {
    listSessionsMock.mockReset()
    fetchHistoryMock.mockReset()
    askQuestionMock.mockReset()
  })

  it('aborts stale fetchHistory when switching sessions rapidly', async () => {
    listSessionsMock.mockResolvedValue({
      sessions: [
        { id: 's1', subject: 'Physics', created_at: '2026-12-01T10:00:00Z' },
        { id: 's2', subject: 'Chemistry', created_at: '2026-12-02T10:00:00Z' },
      ],
    })

    let resolveS1!: (v: unknown) => void
    let s1Signal: AbortSignal | undefined
    fetchHistoryMock.mockImplementation((id: string, signal?: AbortSignal) => {
      if (id === 's1') {
        s1Signal = signal
        return new Promise(r => {
          resolveS1 = r
        })
      }
      return Promise.resolve({
        messages: [{ role: 'assistant', content: 'Chemistry answer' }],
      })
    })

    render(<ChatPage />)

    await screen.findByText(/Physics/)
    fireEvent.click(screen.getByText(/Physics/))
    fireEvent.click(screen.getByText(/Chemistry/))

    await screen.findByText('Chemistry answer')
    expect(s1Signal?.aborted).toBe(true)

    resolveS1({ messages: [{ role: 'assistant', content: 'Stale Physics answer' }] })
    await waitFor(() => {
      expect(screen.queryByText('Stale Physics answer')).not.toBeInTheDocument()
      expect(screen.getByText('Chemistry answer')).toBeInTheDocument()
    })
  })

  it('does not render duplicate AI avatar rows while streaming an answer', async () => {
    listSessionsMock.mockResolvedValue({
      sessions: [{ id: 's1', subject: 'Physics', created_at: '2026-12-01T10:00:00Z' }],
    })
    fetchHistoryMock.mockResolvedValue({ messages: [] })
    askQuestionMock.mockReturnValue(new Promise(() => {})) // keep streaming pending

    render(<ChatPage />)
    await screen.findByText(/Physics/)
    fireEvent.click(screen.getByText(/Physics/))

    const input = await screen.findByPlaceholderText(/ask about physics/i)
    fireEvent.change(input, { target: { value: 'What is F=ma?' } })
    fireEvent.click(screen.getByRole('button', { name: /send message/i }))

    await screen.findByText('What is F=ma?')
    const aiAvatars = document.querySelectorAll('.ai-avatar')
    expect(aiAvatars.length).toBe(1)
  })
})
