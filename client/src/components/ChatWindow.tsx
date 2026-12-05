import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import type { Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import 'katex/dist/katex.min.css'
import {
  ArrowClockwise,
  BookOpen,
  Check,
  Copy,
  SlidersHorizontal,
  UploadSimple,
} from '@phosphor-icons/react'
import { GUEST_DEMO_PROMPTS, SUBJECT_META } from '../lib/constants'
import type { Subject } from '../lib/constants'
import type { LeanSource, RetrievalStage, SourceDocument } from '../lib/api'

export interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources?: LeanSource[] | SourceDocument[]
  aborted?: boolean
}

interface Props {
  messages: Message[]
  loading: boolean
  asking?: boolean
  retrievalStage?: RetrievalStage | null
  subject: Subject
  isGuest?: boolean
  onSuggestion?: (text: string) => void
  onCitationClick?: (index: number, sources?: LeanSource[]) => void
  onRetry?: (messageIndex: number) => void
  onOpenUpload?: () => void
  onHighlightSources?: () => void
}

const LEGACY_STAGE_LABELS: Record<string, string> = {
  searching: 'Searching textbook...',
  reranking: 'Reranking sources...',
  answering: 'Composing answer...',
}

function formatRetrievalStage(stage: RetrievalStage | null): string {
  if (!stage) return 'Searching textbook...'
  return LEGACY_STAGE_LABELS[stage] ?? stage
}

const REFUSAL_PATTERN =
  /not covered|don't have (enough )?information|do not have (enough )?information|don't have that covered|do not have that covered|try uploading more notes|uploaded material yet|enable at least one document|no relevant (passages|sources|documents)/i

export function normalizeSources(sources?: LeanSource[] | SourceDocument[]): LeanSource[] {
  if (!sources || sources.length === 0) return []
  return sources.map((src, idx) => {
    const pageContent = 'page_content' in src ? src.page_content : undefined
    const metadata = 'metadata' in src ? src.metadata : undefined

    if ('filename' in src && typeof src.filename === 'string' && src.filename) {
      return {
        index: src.index ?? idx + 1,
        filename: src.filename,
        page: src.page ?? null,
        section: src.section ?? null,
        excerpt: src.excerpt ?? pageContent ?? '',
      }
    }
    const rawSource = typeof metadata?.source === 'string' ? metadata.source : 'Source'
    const filename = rawSource.split(/[\\/]/).pop() || 'Source'
    const rawPage = metadata?.page
    const page =
      typeof rawPage === 'number'
        ? rawPage + 1
        : typeof rawPage === 'string'
          ? rawPage
          : src.page ?? null
    return {
      index: src.index ?? idx + 1,
      filename,
      page,
      section: src.section ?? null,
      excerpt: src.excerpt ?? pageContent ?? '',
    }
  })
}

function isRefusalResponse(
  content: string,
  sourcesCount: number,
  isComplete: boolean,
  aborted?: boolean
): boolean {
  if (aborted || !isComplete || !content.trim()) return false
  if (sourcesCount === 0) return true
  return REFUSAL_PATTERN.test(content)
}

function renderInlineCitations(
  children: ReactNode,
  sources: LeanSource[],
  onCitationClick?: (index: number, sources?: LeanSource[]) => void
): ReactNode {
  if (typeof children === 'string') {
    if (!children.includes('[')) return children
    const parts = children.split(/(\[\d+(?:\s*,\s*\d+)*\])/g)
    if (parts.length === 1) return children

    let prevBadgeKey: string | null = null
    return parts.map((part, idx) => {
      const match = /^\[(\d+(?:\s*,\s*\d+)*)\]$/.exec(part)
      if (!match) {
        const trimmed = prevBadgeKey !== null ? part.replace(/^\s+([.,:])/, '$1') : part
        if (part.trim().length > 0) prevBadgeKey = null
        return <Fragment key={idx}>{trimmed}</Fragment>
      }

      const nums = match[1]
        .split(',')
        .map(s => Number.parseInt(s.trim(), 10))
        .filter(n => !Number.isNaN(n))

      return (
        <Fragment key={idx}>
          {nums.map((num, nIdx) => {
            if (sources.length === 0 || num < 1 || num > sources.length) {
              prevBadgeKey = null
              return <Fragment key={nIdx}>{`[${num}]`}</Fragment>
            }

            const source = sources.find(s => s.index === num) ?? sources[num - 1]
            if (!source) {
              prevBadgeKey = null
              return <Fragment key={nIdx}>{`[${num}]`}</Fragment>
            }

            const label =
              source.page !== null && source.page !== undefined
                ? `${source.filename} · p. ${source.page}`
                : source.filename
            const badgeKey = `${source.filename}::${source.page ?? ''}`
            if (badgeKey === prevBadgeKey) {
              return null
            }
            prevBadgeKey = badgeKey

            return (
              <button
                key={nIdx}
                type="button"
                className="citation-badge"
                onClick={() => onCitationClick?.(source.index ?? num, sources)}
                aria-label={`Source ${num}: ${label}`}
              >
                {label}
              </button>
            )
          })}
        </Fragment>
      )
    })
  }

  if (Array.isArray(children)) {
    return children.map((child, idx) => (
      <Fragment key={idx}>{renderInlineCitations(child, sources, onCitationClick)}</Fragment>
    ))
  }

  return children
}

function RetrievalStatusPill({
  isStreaming,
  hasContent,
  retrievalStage,
  sources,
  onOpenSources,
}: {
  isStreaming: boolean
  hasContent: boolean
  retrievalStage: RetrievalStage | null
  sources: LeanSource[]
  onOpenSources?: () => void
}) {
  if (isStreaming) {
    if (hasContent) return null

    return (
      <div className="retrieval-status-line" role="status" aria-live="polite">
        {formatRetrievalStage(retrievalStage)}
      </div>
    )
  }

  if (sources.length > 0) {
    return (
      <button
        type="button"
        className="retrieval-pill grounded"
        onClick={onOpenSources}
      >
        <BookOpen size={13} />
        <span>
          Grounded in {sources.length} {sources.length === 1 ? 'source' : 'sources'}
        </span>
      </button>
    )
  }

  return null
}

function normalizeDisplayMath(content: string): string {
  return content
    .replace(/\\\[([\s\S]*?)\\\]/g, (_match, inner: string) => `\n\n$$\n${inner.trim()}\n$$\n\n`)
    .replace(/\\\(([\s\S]*?)\\\)/g, (_match, inner: string) => `$${inner.trim()}$`)
    .replace(/\$\$([\s\S]*?)\$\$/g, (_match, inner: string) => `\n\n$$\n${inner.trim()}\n$$\n\n`)
}

function AssistantProse({
  content,
  sources,
  onCitationClick,
}: {
  content: string
  sources: LeanSource[]
  onCitationClick?: (index: number, sources?: LeanSource[]) => void
}) {
  const components = useMemo<Components>(
    () => ({
      a: ({ node: _node, ...props }) => (
        <a {...props} target="_blank" rel="noopener noreferrer" />
      ),
      p: ({ children }) => <p>{renderInlineCitations(children, sources, onCitationClick)}</p>,
      li: ({ children }) => <li>{renderInlineCitations(children, sources, onCitationClick)}</li>,
      td: ({ children }) => <td>{renderInlineCitations(children, sources, onCitationClick)}</td>,
      th: ({ children }) => <th>{renderInlineCitations(children, sources, onCitationClick)}</th>,
      blockquote: ({ children }) => (
        <blockquote>{renderInlineCitations(children, sources, onCitationClick)}</blockquote>
      ),
      h1: ({ children }) => <h1>{renderInlineCitations(children, sources, onCitationClick)}</h1>,
      h2: ({ children }) => <h2>{renderInlineCitations(children, sources, onCitationClick)}</h2>,
      h3: ({ children }) => <h3>{renderInlineCitations(children, sources, onCitationClick)}</h3>,
      h4: ({ children }) => <h4>{renderInlineCitations(children, sources, onCitationClick)}</h4>,
      strong: ({ children }) => (
        <strong>{renderInlineCitations(children, sources, onCitationClick)}</strong>
      ),
      em: ({ children }) => <em>{renderInlineCitations(children, sources, onCitationClick)}</em>,
    }),
    [onCitationClick, sources]
  )

  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm, remarkMath]}
      rehypePlugins={[rehypeKatex]}
      components={components}
    >
      {normalizeDisplayMath(content)}
    </ReactMarkdown>
  )
}

export default function ChatWindow({
  messages,
  loading,
  asking = false,
  retrievalStage = null,
  subject,
  isGuest = false,
  onSuggestion,
  onCitationClick,
  onRetry,
  onOpenUpload,
  onHighlightSources,
}: Props) {
  const bottomRef = useRef<HTMLDivElement>(null)
  const [copiedId, setCopiedId] = useState<string | null>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'auto' })
  }, [messages, loading])

  async function handleCopy(id: string, content: string) {
    try {
      await navigator.clipboard?.writeText(content)
      setCopiedId(id)
      window.setTimeout(() => {
        setCopiedId(prev => (prev === id ? null : prev))
      }, 1800)
    } catch {
      // Clipboard API may be unavailable in restricted contexts
    }
  }

  if (messages.length === 0 && !loading) {
    const starterPrompts =
      (isGuest && GUEST_DEMO_PROMPTS[subject]) ||
      SUBJECT_META[subject]?.prompts ||
      SUBJECT_META.Physics.prompts
    return (
      <div className="chat-window">
        <div className="empty-chat">
          <img
            src="/zen-sensei.webp"
            alt="AI Sensei"
            className="empty-chat-illustration"
            width={150}
          />
          <h3>Ask anything about {subject}</h3>
          <p>
            Upload your PDFs and start asking questions. I&apos;ll answer grounded in your study material.
          </p>
          {onSuggestion && (
            <div className="suggestions">
              {starterPrompts.map((prompt, i) => (
                <button
                  key={i}
                  type="button"
                  id={`suggestion-${i}`}
                  className="suggestion-chip"
                  onClick={() => onSuggestion(prompt)}
                >
                  {prompt}
                </button>
              ))}
            </div>
          )}
        </div>
        <div ref={bottomRef} />
      </div>
    )
  }

  return (
    <div className="chat-window" id="chat-window-scroll">
      {messages.map((msg, index) => {
        if (msg.role === 'user') {
          return (
            <div key={msg.id} className="prose-turn prose-turn-user border-b border-hairline pb-4 mb-4" id={`msg-${msg.id}`}>
              <h2 className="prose-user-prompt">{msg.content}</h2>
            </div>
          )
        }

        const isLast = index === messages.length - 1
        const isStreamingThis = isLast && asking
        const isComplete = !isStreamingThis && !loading
        const normalizedSources = normalizeSources(msg.sources)
        const showRefusal = isRefusalResponse(
          msg.content,
          normalizedSources.length,
          isComplete,
          msg.aborted
        )

        return (
          <article
            key={msg.id}
            className="prose-turn prose-turn-assistant"
            id={`msg-${msg.id}`}
          >
            <RetrievalStatusPill
              isStreaming={isStreamingThis}
              hasContent={Boolean(msg.content)}
              retrievalStage={retrievalStage}
              sources={normalizedSources}
              onOpenSources={() => {
                if (normalizedSources.length > 0) {
                  onCitationClick?.(normalizedSources[0].index ?? 1, normalizedSources)
                }
              }}
            />

            <div className="prose-content">
              {msg.content === '' && isStreamingThis ? (
                <p className="prose-streaming-placeholder">Preparing grounded explanation…</p>
              ) : (
                <AssistantProse
                  content={msg.content}
                  sources={normalizedSources}
                  onCitationClick={onCitationClick}
                />
              )}
            </div>

            {showRefusal && (
              <div className="refusal-actions">
                <button
                  type="button"
                  className="refusal-action-btn"
                  onClick={() => onOpenUpload?.()}
                >
                  <UploadSimple size={14} />
                  <span>Upload PDF</span>
                </button>
                <button
                  type="button"
                  className="refusal-action-btn"
                  onClick={() => onHighlightSources?.()}
                >
                  <SlidersHorizontal size={14} />
                  <span>Check active sources</span>
                </button>
              </div>
            )}

            {!isStreamingThis && msg.content.trim().length > 0 && (
              <div className="prose-turn-actions">
                <button
                  type="button"
                  className="prose-action-btn"
                  onClick={() => handleCopy(msg.id, msg.content)}
                  aria-label="Copy response"
                >
                  {copiedId === msg.id ? <Check size={14} /> : <Copy size={14} />}
                  <span>{copiedId === msg.id ? 'Copied' : 'Copy'}</span>
                </button>
                <button
                  type="button"
                  className="prose-action-btn"
                  onClick={() => onRetry?.(index)}
                  aria-label="Retry prompt"
                >
                  <ArrowClockwise size={14} />
                  <span>Retry</span>
                </button>
              </div>
            )}
          </article>
        )
      })}
      <div ref={bottomRef} />
    </div>
  )
}
