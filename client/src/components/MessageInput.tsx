import { useState, useRef, useEffect } from 'react'
import { PaperPlaneRight, StopCircle } from '@phosphor-icons/react'

interface Props {
  onSend: (text: string) => void
  disabled: boolean
  isStreaming?: boolean
  onStop?: () => void
  placeholder?: string
  noActiveSources?: boolean
}

export default function MessageInput({
  onSend,
  disabled,
  isStreaming = false,
  onStop,
  placeholder,
  noActiveSources = false,
}: Props) {
  const [value, setValue] = useState('')
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // Auto-grow textarea
  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight}px`
  }, [value])

  function handleSend() {
    const trimmed = value.trim()
    if (!trimmed || disabled) return
    onSend(trimmed)
    setValue('')
    if (textareaRef.current) textareaRef.current.style.height = 'auto'
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div className="input-area">
      <div className="input-wrapper">
        <textarea
          ref={textareaRef}
          id="message-input"
          className="message-textarea"
          value={value}
          onChange={e => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={placeholder ?? 'Ask a question about your study material…'}
          disabled={disabled}
          rows={1}
          aria-label="Message input"
        />
        {noActiveSources && (
          <div className="input-sources-warning" role="status">
            All sources toggled off — enable or upload a PDF to ask questions
          </div>
        )}
        <div className="input-footer">
          <span className="input-hint">Enter to send · Shift+Enter for new line</span>
          {isStreaming && onStop ? (
            <button
              type="button"
              id="stop-generation-btn"
              className="stop-btn"
              onClick={onStop}
              aria-label="Stop generating"
            >
              <StopCircle size={16} weight="fill" />
              <span>Stop</span>
            </button>
          ) : (
            <button
              type="button"
              id="send-message-btn"
              className="send-btn"
              onClick={handleSend}
              disabled={!value.trim() || disabled}
              aria-label="Send message"
            >
              <PaperPlaneRight size={16} weight="fill" />
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
