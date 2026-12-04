import { describe, it, expect, vi, beforeEach } from 'vitest'

vi.mock('./supabase', () => ({
  supabase: {
    auth: {
      getSession: vi.fn().mockResolvedValue({
        data: { session: { access_token: 'test-token' } },
      }),
    },
  },
}))

import {
  deleteUploadedFile,
  fetchHistory,
  uploadPdfs,
  askQuestion,
} from './api'

describe('api client', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('deleteUploadedFile sends DELETE with encoded id and auth header', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ message: 'File deleted successfully.' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    )
    vi.stubGlobal('fetch', fetchMock)

    const result = await deleteUploadedFile('file/123')

    expect(result).toEqual({ message: 'File deleted successfully.' })
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringMatching(/\/uploaded_files\/file%2F123$/),
      expect.objectContaining({
        method: 'DELETE',
        headers: { Authorization: 'Bearer test-token' },
      })
    )
  })

  it('uploadPdfs surfaces FastAPI detail error message', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: 'PDF exceeds 20 page limit' }), {
        status: 422,
        headers: { 'Content-Type': 'application/json' },
      })
    )
    vi.stubGlobal('fetch', fetchMock)

    const file = new File(['%PDF-1.4'], 'big.pdf', { type: 'application/pdf' })
    await expect(uploadPdfs([file], 'Physics')).rejects.toThrow('PDF exceeds 20 page limit')
  })

  it('fetchHistory forwards AbortSignal to fetch', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ messages: [] }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    )
    vi.stubGlobal('fetch', fetchMock)
    const controller = new AbortController()

    await fetchHistory('sess-1', controller.signal)

    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringMatching(/\/chat_sessions\/sess-1\/history$/),
      expect.objectContaining({
        method: 'GET',
        signal: controller.signal,
      })
    )
  })

  it('askQuestion forwards AbortSignal to fetch', async () => {
    const stream = new ReadableStream({
      start(c) {
        c.enqueue(new TextEncoder().encode('Hello'))
        c.close()
      },
    })
    const fetchMock = vi.fn().mockResolvedValue(new Response(stream, { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const controller = new AbortController()
    const chunks: string[] = []

    await askQuestion('Hi', 'Physics', 'sess-1', t => chunks.push(t), controller.signal)

    expect(chunks.join('')).toBe('Hello')
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringMatching(/\/ask\/$/),
      expect.objectContaining({
        method: 'POST',
        signal: controller.signal,
      })
    )
  })

  it('askQuestion strips __SOURCES__ marker and invokes onSources', async () => {
    const encoder = new TextEncoder()
    const sourcesPayload = JSON.stringify([
      { page_content: 'F = ma', metadata: { source: 'physics.pdf', page: 2 } },
    ])
    const stream = new ReadableStream({
      start(c) {
        c.enqueue(encoder.encode('Force equals mass'))
        c.enqueue(encoder.encode('\n__SOUR'))
        c.enqueue(encoder.encode(`CES__:${sourcesPayload}`))
        c.close()
      },
    })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(stream, { status: 200 })))

    const chunks: string[] = []
    const onSources = vi.fn()

    await askQuestion('Hi', 'Physics', 'sess-1', t => chunks.push(t), undefined, onSources)

    expect(chunks.join('')).toBe('Force equals mass')
    expect(onSources).toHaveBeenCalledWith([
      { page_content: 'F = ma', metadata: { source: 'physics.pdf', page: 2 } },
    ])
  })
})
