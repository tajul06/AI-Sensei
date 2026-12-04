import { useEffect, useState } from 'react'
import { FileText, Trash2 } from 'lucide-react'
import { listUploadedFiles, deleteUploadedFile } from '../lib/api'
import type { UploadedFile } from '../lib/api'
import type { Subject } from '../lib/constants'

interface Props {
  subject: Subject
  onError?: (msg: string) => void
  disabled?: boolean
}

export default function UploadedFilesList({ subject, onError, disabled }: Props) {
  const [state, setState] = useState<{ subject: Subject | null; files: UploadedFile[] }>({
    subject: null,
    files: [],
  })
  const [deletingId, setDeletingId] = useState<string | null>(null)

  const loading = state.subject !== subject
  const files = state.subject === subject ? state.files : []

  useEffect(() => {
    let cancelled = false
    listUploadedFiles(subject)
      .then(res => {
        if (!cancelled) setState({ subject, files: res.files })
      })
      .catch(() => {
        if (!cancelled) setState({ subject, files: [] })
      })
    return () => {
      cancelled = true
    }
  }, [subject])

  async function handleDelete(file: UploadedFile) {
    setDeletingId(file.id)
    try {
      await deleteUploadedFile(file.id)
      setState(prev => ({
        ...prev,
        files: prev.files.filter(f => f.id !== file.id),
      }))
    } catch (err: unknown) {
      onError?.(err instanceof Error ? err.message : 'Failed to delete file')
    } finally {
      setDeletingId(null)
    }
  }

  if (loading) {
    return (
      <p style={{ fontSize: 12, color: 'var(--text-muted)', margin: '4px 0 8px' }}>
        Loading existing files…
      </p>
    )
  }

  if (files.length === 0) return null

  return (
    <div style={{ marginBottom: 12 }}>
      <p style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 6 }}>
        Already uploaded for <strong>{subject}</strong>:
      </p>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
        {files.map(f => (
          <div
            key={f.id}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 8,
              padding: '6px 10px',
              background: 'var(--bg-elevated)',
              borderRadius: 'var(--radius-sm)',
              border: '1px solid var(--border-subtle)',
            }}
          >
            <FileText size={13} color="var(--text-muted)" />
            <span style={{ fontSize: 12, color: 'var(--text-secondary)', flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {f.filename}
            </span>
            <span style={{ fontSize: 11, color: 'var(--text-muted)', flexShrink: 0 }}>
              {new Date(f.uploaded_at).toLocaleDateString()}
            </span>
            {f.readonly ? (
              <span
                style={{
                  fontSize: 10,
                  fontWeight: 600,
                  padding: '2px 7px',
                  borderRadius: 999,
                  color: 'var(--text-muted)',
                  background: 'var(--bg-surface)',
                  border: '1px solid var(--border-moderate)',
                  flexShrink: 0,
                }}
              >
                Sample
              </span>
            ) : (
              <button
                type="button"
                className="icon-btn"
                onClick={() => handleDelete(f)}
                disabled={disabled || deletingId === f.id}
                aria-label={`Delete ${f.filename}`}
                title={`Delete ${f.filename}`}
              >
                <Trash2 size={13} />
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}