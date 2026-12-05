import { useEffect, useRef } from 'react'
import { BookOpen, X } from '@phosphor-icons/react'
import type { LeanSource } from '../lib/api'

interface SourcesDrawerProps {
  open: boolean
  sources: LeanSource[]
  selectedCitationIndex: number | null
  onClose: () => void
}

export default function SourcesDrawer({
  open,
  sources,
  selectedCitationIndex,
  onClose,
}: SourcesDrawerProps) {
  const cardRefs = useRef<Map<number, HTMLDivElement>>(new Map())

  useEffect(() => {
    if (!open || selectedCitationIndex === null) return
    const target = cardRefs.current.get(selectedCitationIndex)
    if (target && typeof target.scrollIntoView === 'function') {
      target.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    }
  }, [open, selectedCitationIndex])

  if (!open) return null

  return (
    <aside className="workspace-drawer" aria-label="Sources drawer">
      <div className="workspace-drawer-header">
        <div className="workspace-drawer-title">
          <BookOpen size={16} />
          <span>Sources</span>
        </div>
        <button
          type="button"
          className="icon-btn"
          onClick={onClose}
          aria-label="Close sources drawer"
        >
          <X size={16} />
        </button>
      </div>

      <div className="workspace-drawer-body">
        {sources.length === 0 ? (
          <p className="workspace-drawer-empty">
            Citations from your uploaded PDFs will appear here when AI Sensei answers a question.
          </p>
        ) : (
          sources.map((src, idx) => {
            const citationNum = src.index ?? idx + 1
            const isSelected = selectedCitationIndex === citationNum
            return (
              <div
                key={`${src.filename ?? 'src'}-${citationNum}-${idx}`}
                ref={el => {
                  if (el) {
                    cardRefs.current.set(citationNum, el)
                  } else {
                    cardRefs.current.delete(citationNum)
                  }
                }}
                className={`workspace-source-card ${isSelected ? 'selected' : ''}`}
                data-citation-index={citationNum}
              >
                <div className="workspace-source-meta">
                  <span className="workspace-source-badge">[{citationNum}]</span>
                  <span className="workspace-source-file">{src.filename}</span>
                  {src.page !== null && src.page !== undefined && (
                    <span className="workspace-source-page">p. {src.page}</span>
                  )}
                </div>
                {src.section && (
                  <div className="workspace-source-section">{src.section}</div>
                )}
                <p className="workspace-source-excerpt">{src.excerpt}</p>
              </div>
            )
          })
        )}
      </div>
    </aside>
  )
}
