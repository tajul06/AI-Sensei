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
  getQuota,
  type LeanSource,
  type RetrievalStage,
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

  it('parses __STAGE__:searching, __STAGE__:reranking, __STAGE__:answering lines without leaking them into onChunk', async () => {
    const encoder = new TextEncoder()
    const leanSources: LeanSource[] = [
      {
        index: 1,
        filename: 'physics.pdf',
        page: 2,
        section: 'Dynamics',
        excerpt: 'F = ma',
      },
    ]
    const stream = new ReadableStream({
      start(c) {
        c.enqueue(encoder.encode('\n__STAGE__:searching\n'))
        c.enqueue(encoder.encode('\n__STAGE__:reranking\n'))
        c.enqueue(encoder.encode('\n__STAGE__:answering\nForce equals mass.'))
        c.enqueue(encoder.encode(`\n__SOURCES__:${JSON.stringify(leanSources)}`))
        c.close()
      },
    })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(stream, { status: 200 })))

    const chunks: string[] = []
    const stages: RetrievalStage[] = []
    const onSources = vi.fn()

    await askQuestion(
      'What is F?',
      'Physics',
      'sess-1',
      t => chunks.push(t),
      undefined,
      onSources,
      s => stages.push(s)
    )

    expect(stages).toEqual(['searching', 'reranking', 'answering'])
    expect(chunks.join('')).toBe('Force equals mass.')
    expect(onSources).toHaveBeenCalledWith(leanSources)

    // Also verify stage markers do not leak when onStage is omitted
    const streamNoCallback = new ReadableStream({
      start(c) {
        c.enqueue(encoder.encode('\n__STAGE__:searching\n\n__STAGE__:answering\nClean text'))
        c.close()
      },
    })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(streamNoCallback, { status: 200 })))
    const chunks2: string[] = []
    await askQuestion('What?', 'Physics', 'sess-1', t => chunks2.push(t))
    expect(chunks2.join('')).toBe('Clean text')
  })

  it('forwards agent status strings (__STAGE__:Searching textbook..., Refining query..., Evaluating math...) to onStage without leaking into onChunk', async () => {
    const encoder = new TextEncoder()
    const stream = new ReadableStream({
      start(c) {
        c.enqueue(encoder.encode('__STAGE__:Searching textbook...\n'))
        c.enqueue(encoder.encode('\n__STAGE__:Refining query...\n'))
        c.enqueue(encoder.encode('\n__STAGE__:Evaluating math...\nForce equals mass.'))
        c.close()
      },
    })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(stream, { status: 200 })))

    const chunks: string[] = []
    const stages: RetrievalStage[] = []

    await askQuestion(
      'Derive F = ma',
      'Physics',
      'sess-1',
      t => chunks.push(t),
      undefined,
      undefined,
      s => stages.push(s)
    )

    expect(stages).toEqual([
      'Searching textbook...',
      'Refining query...',
      'Evaluating math...',
    ])
    expect(chunks.join('')).toBe('Force equals mass.')
  })

  it('handles __STAGE__ and __SOURCES__ split across arbitrary chunk boundaries and incomplete abort', async () => {
    const encoder = new TextEncoder()
    const leanSources: LeanSource[] = [
      { index: 1, filename: 'notes.pdf', page: 4, section: null, excerpt: 'Velocity is dx/dt.' },
    ]
    const fullPayload =
      '\n__STAGE__:searching\n' +
      '\n__STAGE__:reranking\n' +
      '\n__STAGE__:answering\n' +
      'Line one.\nLine two.' +
      `\n__SOURCES__:${JSON.stringify(leanSources)}`

    // Split payload into 3-character chunks across every marker boundary
    const chunkedStream = new ReadableStream({
      start(c) {
        for (let i = 0; i < fullPayload.length; i += 3) {
          c.enqueue(encoder.encode(fullPayload.slice(i, i + 3)))
        }
        c.close()
      },
    })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(chunkedStream, { status: 200 })))

    const chunks: string[] = []
    const stages: RetrievalStage[] = []
    const onSources = vi.fn()

    await askQuestion(
      'Explain velocity',
      'Physics',
      'sess-1',
      t => chunks.push(t),
      undefined,
      onSources,
      s => stages.push(s)
    )

    expect(stages).toEqual(['searching', 'reranking', 'answering'])
    expect(chunks.join('')).toBe('Line one.\nLine two.')
    expect(onSources).toHaveBeenCalledWith(leanSources)

    // Incomplete __STAGE__ marker followed by AbortError on subsequent read
    let stagePulls = 0
    const abortStageStream = new ReadableStream({
      pull(c) {
        if (stagePulls++ === 0) {
          c.enqueue(encoder.encode('\n__STAGE__:searching\nPartial answer\n__STAGE__:reran'))
        } else {
          c.error(new DOMException('Aborted', 'AbortError'))
        }
      },
    })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(abortStageStream, { status: 200 })))

    const abortChunks: string[] = []
    const abortStages: RetrievalStage[] = []
    await expect(
      askQuestion(
        'Explain',
        'Physics',
        'sess-1',
        t => abortChunks.push(t),
        undefined,
        undefined,
        s => abortStages.push(s)
      )
    ).rejects.toMatchObject({ name: 'AbortError' })
    expect(abortStages).toEqual(['searching'])
    expect(abortChunks.join('')).toBe('Partial answer')

    // Incomplete __SOURCES__ JSON followed by AbortError on subsequent read
    let sourcesPulls = 0
    const abortSourcesStream = new ReadableStream({
      pull(c) {
        if (sourcesPulls++ === 0) {
          c.enqueue(encoder.encode('Answer text\n__SOURCES__:[{"index":1,"filen'))
        } else {
          c.error(new DOMException('Aborted', 'AbortError'))
        }
      },
    })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(abortSourcesStream, { status: 200 })))

    const abortSourcesChunks: string[] = []
    const abortOnSources = vi.fn()
    await expect(
      askQuestion(
        'Explain',
        'Physics',
        'sess-1',
        t => abortSourcesChunks.push(t),
        undefined,
        abortOnSources
      )
    ).rejects.toMatchObject({ name: 'AbortError' })
    expect(abortSourcesChunks.join('')).toBe('Answer text')
    expect(abortOnSources).not.toHaveBeenCalled()

    // Stream closing prematurely mid-__STAGE__ marker does not leak marker text
    const truncatedStream = new ReadableStream({
      start(c) {
        c.enqueue(encoder.encode('Before\n__STAGE__:rerank'))
        c.close()
      },
    })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(truncatedStream, { status: 200 })))
    const truncatedChunks: string[] = []
    await askQuestion('Explain', 'Physics', 'sess-1', t => truncatedChunks.push(t))
    expect(truncatedChunks.join('')).toBe('Before')
  })

  it('sends active_files JSON when provided and calls GET /quota/', async () => {
    const encoder = new TextEncoder()
    const makeOkStream = () =>
      new Response(
        new ReadableStream({
          start(c) {
            c.enqueue(encoder.encode('Ok'))
            c.close()
          },
        }),
        { status: 200 }
      )

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(makeOkStream())
      .mockResolvedValueOnce(makeOkStream())
      .mockResolvedValueOnce(makeOkStream())
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ used: 3, limit: 15, is_guest: true }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      )
    vi.stubGlobal('fetch', fetchMock)

    await askQuestion('Q1', 'Physics', 'sess-1', () => {}, undefined, undefined, undefined, [
      'notes.pdf',
      'lab.pdf',
    ])
    const bodyWithFiles = fetchMock.mock.calls[0][1].body as FormData
    expect(bodyWithFiles.get('active_files')).toBe(JSON.stringify(['notes.pdf', 'lab.pdf']))

    await askQuestion('Q2', 'Physics', 'sess-1', () => {}, undefined, undefined, undefined, [])
    const bodyEmptyFiles = fetchMock.mock.calls[1][1].body as FormData
    expect(bodyEmptyFiles.get('active_files')).toBe('[]')

    await askQuestion('Q3', 'Physics', 'sess-1', () => {})
    const bodyNoFiles = fetchMock.mock.calls[2][1].body as FormData
    expect(bodyNoFiles.get('active_files')).toBeNull()

    const quota = await getQuota()
    expect(quota).toEqual({ used: 3, limit: 15, is_guest: true })
    expect(fetchMock.mock.calls[3][0]).toMatch(/\/quota\/$/)
    expect(fetchMock.mock.calls[3][1]).toEqual(
      expect.objectContaining({
        method: 'GET',
        headers: { Authorization: 'Bearer test-token' },
      })
    )
  })
})
