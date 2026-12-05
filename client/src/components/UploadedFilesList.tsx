import { useEffect, useRef, useState } from 'react'
import { CheckSquare, FileText, Square, Trash } from '@phosphor-icons/react'
import { listUploadedFiles, deleteUploadedFile } from '../lib/api'
import type { UploadedFile } from '../lib/api'
import type { Subject } from '../lib/constants'

interface Props {
  subject: Subject
  onError?: (msg: string) => void
  disabled?: boolean
  activeFiles?: string[]
  onToggleFile?: (filename: string) => void
  onFilesLoaded?: (files: UploadedFile[]) => void
  refreshKey?: number
  compact?: boolean
}

export default function UploadedFilesList({
  subject,
  onError,
  disabled,
  activeFiles,
  onToggleFile,
  onFilesLoaded,
  refreshKey = 0,
  compact = false,
}: Props) {
  const [state, setState] = useState<{ subject: Subject | null; files: UploadedFile[] }>({
    subject: null,
    files: [],
  })
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const onFilesLoadedRef = useRef(onFilesLoaded)

  useEffect(() => {
    onFilesLoadedRef.current = onFilesLoaded
  }, [onFilesLoaded])

  const loading = state.subject !== subject
  const files = state.subject === subject ? state.files : []

  useEffect(() => {
    let cancelled = false
    listUploadedFiles(subject)
      .then(res => {
        if (cancelled) return
        setState({ subject, files: res.files })
        onFilesLoadedRef.current?.(res.files)
      })
      .catch(() => {
        if (cancelled) return
        setState({ subject, files: [] })
        onFilesLoadedRef.current?.([])
      })
    return () => {
      cancelled = true
    }
  }, [subject, refreshKey])

  async function handleDelete(file: UploadedFile) {
    setDeletingId(file.id)
    try {
      await deleteUploadedFile(file.id)
      setState(prev => {
        const nextFiles = prev.files.filter(f => f.id !== file.id)
        onFilesLoadedRef.current?.(nextFiles)
        return {
          ...prev,
          files: nextFiles,
        }
      })
    } catch (err: unknown) {
      onError?.(err instanceof Error ? err.message : 'Failed to delete file')
    } finally {
      setDeletingId(null)
    }
  }

  if (loading) {
    return (
      <p className="uploaded-files-status">
        Loading existing files…
      </p>
    )
  }

  if (files.length === 0) return null

  return (
    <div className={`uploaded-files-list ${compact ? 'compact' : ''}`}>
      {!compact && (
        <p className="uploaded-files-heading">
          Already uploaded for <strong>{subject}</strong>:
        </p>
      )}
      <div className="uploaded-files-items">
        {files.map(f => {
          const isActive = activeFiles ? activeFiles.includes(f.filename) : true
          return (
            <div
              key={f.id}
              className={`uploaded-file-row ${onToggleFile && !isActive ? 'inactive' : ''}`}
            >
              {onToggleFile && (
                <button
                  type="button"
                  role="checkbox"
                  aria-checked={isActive}
                  aria-label={`Include ${f.filename} in AI context`}
                  title={
                    isActive
                      ? `Exclude ${f.filename} from AI context`
                      : `Include ${f.filename} in AI context`
                  }
                  className={`file-toggle-btn ${isActive ? 'active' : ''}`}
                  onClick={() => onToggleFile(f.filename)}
                  disabled={disabled}
                >
                  {isActive ? <CheckSquare size={15} weight="fill" /> : <Square size={15} />}
                </button>
              )}
              <FileText size={14} className="uploaded-file-icon" />
              <span className="uploaded-file-name" title={f.filename}>
                {f.filename}
              </span>
              {!compact && (
                <span className="uploaded-file-date">
                  {new Date(f.uploaded_at).toLocaleDateString()}
                </span>
              )}
              {f.readonly ? (
                <span className="uploaded-file-badge">Sample</span>
              ) : (
                <button
                  type="button"
                  className="icon-btn uploaded-file-delete"
                  onClick={() => handleDelete(f)}
                  disabled={disabled || deletingId === f.id}
                  aria-label={`Delete ${f.filename}`}
                  title={`Delete ${f.filename}`}
                >
                  <Trash size={14} />
                </button>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
