import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'

import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { ThemeProvider } from '../contexts/ThemeContext'

const listSessionsMock = vi.fn()
const fetchHistoryMock = vi.fn()
const askQuestionMock = vi.fn()
const getQuotaMock = vi.fn()
const listUploadedFilesMock = vi.fn()

vi.mock('../lib/api', () => ({
  listSessions: (...args: unknown[]) => listSessionsMock(...args),
  fetchHistory: (...args: unknown[]) => fetchHistoryMock(...args),
  askQuestion: (...args: unknown[]) => askQuestionMock(...args),
  getQuota: (...args: unknown[]) => getQuotaMock(...args),
  listUploadedFiles: (...args: unknown[]) => listUploadedFilesMock(...args),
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
    getQuotaMock.mockReset()
    listUploadedFilesMock.mockReset()
    getQuotaMock.mockResolvedValue({ used: 2, limit: 20, is_guest: false })
    listUploadedFilesMock.mockResolvedValue({ files: [] })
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

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={['/chat']}>
          <Routes>
            <Route path="/chat/:sessionId" element={<ChatPage />} />
            <Route path="/chat" element={<ChatPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    )

    const physicsLink = await screen.findByRole('link', { name: /Physics/ })
    fireEvent.click(physicsLink)
    fireEvent.click(screen.getByRole('link', { name: /Chemistry/ }))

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

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={['/chat/s1']}>
          <Routes>
            <Route path="/chat/:sessionId" element={<ChatPage />} />
            <Route path="/chat" element={<ChatPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    )
    const physicsLink = await screen.findByRole('link', { name: /Physics/ })
    fireEvent.click(physicsLink)

    const input = await screen.findByPlaceholderText(/ask about physics/i)
    fireEvent.change(input, { target: { value: 'What is F=ma?' } })
    fireEvent.click(screen.getByRole('button', { name: /send message/i }))

    await screen.findByText('What is F=ma?')
    const assistantTurns = document.querySelectorAll('.prose-turn-assistant')
    expect(assistantTurns.length).toBe(1)
  })

  it('hides empty-state illustration and starter chips after first message', async () => {
    listSessionsMock.mockResolvedValue({
      sessions: [{ id: 's1', subject: 'Physics', created_at: '2026-12-01T10:00:00Z' }],
    })
    fetchHistoryMock.mockResolvedValue({ messages: [] })
    askQuestionMock.mockImplementation(
      async (
        _q: string,
        _subj: string,
        _sid: string,
        onChunk: (c: string) => void
      ) => {
        onChunk('Force equals mass times acceleration.')
      }
    )

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={['/chat/s1']}>
          <Routes>
            <Route path="/chat/:sessionId" element={<ChatPage />} />
            <Route path="/chat" element={<ChatPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    )

    const img = await screen.findByAltText('AI Sensei')
    expect(img).toHaveAttribute('src', '/zen-sensei.webp')

    const starterChip = screen.getByRole('button', {
      name: /Explain the main equations and units in my notes/i,
    })
    fireEvent.click(starterChip)

    await screen.findByText('Force equals mass times acceleration.')
    expect(screen.queryByAltText('AI Sensei')).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', {
        name: /Explain the main equations and units in my notes/i,
      })
    ).not.toBeInTheDocument()
  })

  it('renders valid [1] as clickable citation badge opening SourcesDrawer and [99] as plain text', async () => {
    listSessionsMock.mockResolvedValue({
      sessions: [{ id: 's1', subject: 'Physics', created_at: '2026-12-01T10:00:00Z' }],
    })
    fetchHistoryMock.mockResolvedValue({
      messages: [
        { role: 'user', content: 'Explain inertia' },
        {
          role: 'assistant',
          content: 'Inertia resists changes in motion [1]. Unknown ref [99].',
          sources: [
            {
              index: 1,
              filename: 'Mechanics.pdf',
              page: 12,
              section: 'Chapter 2',
              excerpt: 'An object remains at rest unless acted upon.',
            },
          ],
        },
      ],
    })

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={['/chat/s1']}>
          <Routes>
            <Route path="/chat/:sessionId" element={<ChatPage />} />
            <Route path="/chat" element={<ChatPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    )

    const badge = await screen.findByRole('button', { name: /Source 1: Mechanics\.pdf · p\. 12/i })
    expect(badge).toHaveTextContent('Mechanics.pdf · p. 12')
    expect(screen.getByText(/Unknown ref \[99\]\./)).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.queryByText('Loading history…')).not.toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /Source 1: Mechanics\.pdf · p\. 12/i }))

    const drawer = await screen.findByRole('complementary', { name: 'Sources drawer' }, { timeout: 3000 })
    expect(drawer).toBeInTheDocument()
    expect(screen.getByText('An object remains at rest unless acted upon.')).toBeInTheDocument()
  })

  it('aborts stream on Stop button click and preserves partial prose', async () => {
    listSessionsMock.mockResolvedValue({
      sessions: [{ id: 's1', subject: 'Physics', created_at: '2026-12-01T10:00:00Z' }],
    })
    fetchHistoryMock.mockResolvedValue({ messages: [] })

    let capturedSignal: AbortSignal | undefined
    askQuestionMock.mockImplementation(
      (
        _q: string,
        _subj: string,
        _sid: string,
        onChunk: (c: string) => void,
        signal?: AbortSignal
      ) => {
        capturedSignal = signal
        onChunk('Partial physics explanation')
        return new Promise(() => {})
      }
    )

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={['/chat/s1']}>
          <Routes>
            <Route path="/chat/:sessionId" element={<ChatPage />} />
            <Route path="/chat" element={<ChatPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    )

    const input = await screen.findByPlaceholderText(/ask about physics/i)
    fireEvent.change(input, { target: { value: 'What is momentum?' } })
    fireEvent.click(screen.getByRole('button', { name: /send message/i }))

    await screen.findByText('Partial physics explanation')

    const stopBtn = screen.getByRole('button', { name: /stop generating/i })
    fireEvent.click(stopBtn)

    expect(capturedSignal?.aborted).toBe(true)
    expect(screen.getByText('Partial physics explanation')).toBeInTheDocument()
    expect(document.querySelector('.refusal-actions')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /check active sources/i })).not.toBeInTheDocument()
  })

  it('removes empty trailing assistant message on immediate Stop before any chunks arrive', async () => {
    listSessionsMock.mockResolvedValue({
      sessions: [{ id: 's1', subject: 'Physics', created_at: '2026-12-01T10:00:00Z' }],
    })
    fetchHistoryMock.mockResolvedValue({ messages: [] })
    askQuestionMock.mockReturnValue(new Promise(() => {}))

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={['/chat/s1']}>
          <Routes>
            <Route path="/chat/:sessionId" element={<ChatPage />} />
            <Route path="/chat" element={<ChatPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    )

    const input = await screen.findByPlaceholderText(/ask about physics/i)
    fireEvent.change(input, { target: { value: 'What is momentum?' } })
    fireEvent.click(screen.getByRole('button', { name: /send message/i }))

    await screen.findByText('What is momentum?')
    expect(document.querySelectorAll('.prose-turn-assistant').length).toBe(1)

    fireEvent.click(screen.getByRole('button', { name: /stop generating/i }))

    expect(document.querySelectorAll('.prose-turn-assistant').length).toBe(0)
    expect(document.querySelector('.refusal-actions')).not.toBeInTheDocument()
  })

  it('opens SourcesDrawer with the clicked turn sources rather than latestSources on earlier turns', async () => {
    listSessionsMock.mockResolvedValue({
      sessions: [{ id: 's1', subject: 'Physics', created_at: '2026-12-01T10:00:00Z' }],
    })
    fetchHistoryMock.mockResolvedValue({
      messages: [
        { role: 'user', content: 'First question' },
        {
          role: 'assistant',
          content: 'First answer [1].',
          sources: [
            {
              index: 1,
              filename: 'Optics.pdf',
              page: 4,
              excerpt: 'Light bends when entering a denser medium.',
            },
          ],
        },
        { role: 'user', content: 'Second question' },
        {
          role: 'assistant',
          content: 'Second answer [1].',
          sources: [
            {
              index: 1,
              filename: 'Thermo.pdf',
              page: 9,
              excerpt: 'Entropy increases in an isolated system.',
            },
          ],
        },
      ],
    })

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={['/chat/s1']}>
          <Routes>
            <Route path="/chat/:sessionId" element={<ChatPage />} />
            <Route path="/chat" element={<ChatPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    )

    await screen.findByRole('button', { name: /Source 1: Optics\.pdf · p\. 4/i })
    await waitFor(() => {
      expect(screen.queryByText('Loading history…')).not.toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /Source 1: Optics\.pdf · p\. 4/i }))

    const drawer = await screen.findByRole('complementary', { name: 'Sources drawer' }, { timeout: 3000 })
    expect(drawer).toBeInTheDocument()
    expect(screen.getByText('Light bends when entering a denser medium.')).toBeInTheDocument()
    expect(screen.queryByText('Entropy increases in an isolated system.')).not.toBeInTheDocument()
  })
})
