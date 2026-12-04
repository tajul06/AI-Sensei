import { useRef, useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import 'katex/dist/katex.min.css'
import { ChevronDown, ChevronRight, BookOpen } from 'lucide-react'
import { SUBJECT_ICONS } from '../lib/constants'
import type { Subject } from '../lib/constants'
import type { SourceDocument } from '../lib/api'

export interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources?: SourceDocument[]
}

interface Props {
  messages: Message[]
  loading: boolean
  subject: Subject
  onSuggestion?: (text: string) => void
}

const SUGGESTIONS: Record<string, string[]> = {
  Physics: ['What is Newton\'s second law?', 'Explain quantum entanglement', 'What is relativity?'],
  Chemistry: [
    'Summarize Dalton’s atomic theory and the laws of definite and multiple proportions.',
    'Create a comparison table of protons, neutrons, and electrons (mass, charge, and location).',
    'How is average atomic mass calculated from isotope abundances? Show the formula and an example.',
  ],
  Biology: ['What is DNA?', 'Explain photosynthesis', 'What is cellular respiration?'],
  Math: [
    'Define the derivative using the limit definition and compute f\'(x) for f(x) = x^2.',
    'Create a comparison table of the difference quotient vs. instantaneous rate of change.',
    'When is a function not differentiable at a point? Give examples with equations.',
  ],
  History: [
    'Create a comparison table of Confucianism, Daoism, and Legalism during China’s Warring States Period.',
    'How did Shang oracle-bone divination and Zhou ancestor rites shape early Chinese governance?',
    'Describe the relationship between Han China and the Xiongnu confederacy on the steppes.',
  ],
  default: ['Ask a question about this subject', 'Summarize my uploaded notes', 'Give me practice questions'],
}

function SourcesAccordion({ sources }: { sources: SourceDocument[] }) {
  const [open, setOpen] = useState(false)

  return (
    <div className="sources-accordion">
      <button
        className="sources-toggle"
        onClick={() => setOpen(o => !o)}
        aria-expanded={open}
      >
        {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
        <BookOpen size={12} />
        {sources.length} source document{sources.length !== 1 ? 's' : ''}
      </button>
      {open && (
        <div className="sources-body">
          {sources.map((src, i) => {
            const page = src.metadata?.page as number | undefined
            const source = src.metadata?.source as string | undefined
            return (
              <div key={i} className="source-card">
                <div className="source-meta">
                  {source && <span>📄 {String(source).split(/[\\/]/).pop()}</span>}
                  {page !== undefined && <span>Page {page + 1}</span>}
                </div>
                <p className="source-text">{src.page_content}</p>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

const THINKING_STEPS = [
  'Searching your notes…',
  'Reading relevant passages…',
  'Formulating answer…',
]

function ThinkingIndicator() {
  const [stepIndex, setStepIndex] = useState(0)

  useEffect(() => {
    const id = setInterval(() => {
      setStepIndex(i => (i + 1) % THINKING_STEPS.length)
    }, 1800)
    return () => clearInterval(id)
  }, [])

  return (
    <div className="thinking-indicator" role="status" aria-live="polite">
      <span className="thinking-dot" aria-hidden="true" />
      <span key={stepIndex} className="thinking-text">
        {THINKING_STEPS[stepIndex]}
      </span>
    </div>
  )
}

function TypingIndicator() {
  return (
    <div className="message-row ai">
      <div className="message-avatar ai-avatar">🎓</div>
      <div className="message-body">
        <div className="message-bubble">
          <ThinkingIndicator />
        </div>
      </div>
    </div>
  )
}

export default function ChatWindow({ messages, loading, subject, onSuggestion }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null)

  const hasEmptyStreamingAi =
    loading &&
    messages.length > 0 &&
    messages[messages.length - 1].role === 'assistant' &&
    messages[messages.length - 1].content === ''

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'auto' })
  }, [messages, loading])

  if (messages.length === 0 && !loading) {
    const suggestions = SUGGESTIONS[subject] ?? SUGGESTIONS.default
    return (
      <div className="chat-window">
        <div className="empty-chat">
          <div className="empty-chat-subject-icon">{SUBJECT_ICONS[subject] ?? '📚'}</div>
          <h3>Ask anything about {subject}</h3>
          <p>Upload your PDFs and start asking questions. I'll answer based on your study material.</p>
          {onSuggestion && (
            <div className="suggestions">
              {suggestions.map((s, i) => (
                <button
                  key={i}
                  id={`suggestion-${i}`}
                  className="suggestion-chip"
                  onClick={() => onSuggestion(s)}
                >
                  {s}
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
      {messages.map(msg => (
        <div
          key={msg.id}
          className={`message-row ${msg.role === 'user' ? 'user' : 'ai'}`}
          id={`msg-${msg.id}`}
        >
          <div className={`message-avatar ${msg.role === 'user' ? 'user-avatar-msg' : 'ai-avatar'}`}>
            {msg.role === 'user' ? '👤' : '🎓'}
          </div>
          <div className="message-body">
            <div className="message-bubble">
              {msg.role === 'assistant' ? (
                msg.content === '' && loading ? (
                  <ThinkingIndicator />
                ) : (
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm, remarkMath]}
                    rehypePlugins={[rehypeKatex]}
                    components={{
                      a: ({ node: _node, ...props }) => (
                        <a {...props} target="_blank" rel="noopener noreferrer" />
                      ),
                    }}
                  >
                    {msg.content}
                  </ReactMarkdown>
                )
              ) : (
                msg.content
              )}
            </div>
            {msg.role === 'assistant' && msg.sources && msg.sources.length > 0 && (
              <SourcesAccordion sources={msg.sources} />
            )}
          </div>
        </div>
      ))}
      {loading && !hasEmptyStreamingAi && <TypingIndicator />}
      <div ref={bottomRef} />
    </div>
  )
}
