import { useState, useRef, useEffect } from 'react'
import {
  X,
  UploadSimple,
  FileText,
  Trash,
  FilePdf,
  CheckCircle,
  WarningCircle,
} from '@phosphor-icons/react'
import { useAuth } from '../contexts/AuthContext'
import { uploadPdfs } from '../lib/api'
import { SUBJECTS } from '../lib/constants'
import type { Subject } from '../lib/constants'
import UploadedFilesList from './UploadedFilesList'

type UploadStatus = 'idle' | 'uploading' | 'indexing' | 'ready' | 'error'

interface Props {
  onClose: () => void
  onSuccess: (msg: string) => void
  onError: (msg: string) => void
  defaultSubject?: Subject
}

export default function UploadModal({ onClose, onSuccess, onError, defaultSubject }: Props) {
  const { isGuest } = useAuth()
  const maxMb = isGuest ? 5 : 25
  const maxBytes = maxMb * 1024 * 1024
  const [subject, setSubject] = useState<Subject>(defaultSubject ?? 'Physics')
  const [files, setFiles] = useState<File[]>([])
  const [dragOver, setDragOver] = useState(false)
  const [status, setStatus] = useState<UploadStatus>('idle')
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [progress, setProgress] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const progressRef = useRef(0)
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const timeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const closeTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const isBusy = status === 'uploading' || status === 'indexing'

  useEffect(() => {
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current)
      if (timeoutRef.current) clearTimeout(timeoutRef.current)
      if (closeTimeoutRef.current) clearTimeout(closeTimeoutRef.current)
    }
  }, [])

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isBusy) onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [isBusy, onClose])

  function addFiles(newFiles: FileList | null) {
    if (!newFiles) return
    const valid: File[] = []
    const rejected: string[] = []
    for (const f of Array.from(newFiles)) {
      const isPdf = f.type === 'application/pdf' || f.name.toLowerCase().endsWith('.pdf')
      if (!isPdf) {
        rejected.push(`${f.name} (not a PDF)`)
      } else if (f.size > maxBytes) {
        rejected.push(`${f.name} (exceeds ${maxMb} MB)`)
      } else {
        valid.push(f)
      }
    }
    if (rejected.length > 0) {
      onError(`Skipped: ${rejected.join(', ')}`)
    }
    if (valid.length > 0) {
      setFiles(prev => [...prev, ...valid])
      if (status === 'error') {
        setStatus('idle')
        setErrorMessage(null)
      }
    }
  }

  function removeFile(index: number) {
    setFiles(prev => prev.filter((_, i) => i !== index))
    if (status === 'error') {
      setStatus('idle')
      setErrorMessage(null)
    }
  }

  function formatSize(bytes: number) {
    if (bytes < 1024) return `${bytes} B`
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  }

  async function handleUpload() {
    if (!files.length || isBusy) return
    setStatus('uploading')
    setErrorMessage(null)
    progressRef.current = 15
    setProgress(15)

    intervalRef.current = setInterval(() => {
      const next = Math.min(progressRef.current + 10, 85)
      progressRef.current = next
      setProgress(next)
      if (next >= 50) {
        setStatus(prev => (prev === 'uploading' ? 'indexing' : prev))
      }
    }, 400)

    try {
      const result = await uploadPdfs(files, subject)
      if (intervalRef.current) {
        clearInterval(intervalRef.current)
        intervalRef.current = null
      }
      setStatus('indexing')
      progressRef.current = 80
      setProgress(80)
      timeoutRef.current = setTimeout(() => {
        setStatus('ready')
        progressRef.current = 100
        setProgress(100)
        onSuccess(result.message)
        closeTimeoutRef.current = setTimeout(() => {
          onClose()
        }, 350)
      }, 300)
    } catch (err: unknown) {
      if (intervalRef.current) {
        clearInterval(intervalRef.current)
        intervalRef.current = null
      }
      const msg = err instanceof Error ? err.message : 'Upload failed'
      setStatus('error')
      setErrorMessage(msg)
      progressRef.current = 0
      setProgress(0)
      onError(msg)
    }
  }

  return (
    <div className="modal-overlay" onClick={e => e.target === e.currentTarget && !isBusy && onClose()}>
      <div className="modal-card" role="dialog" aria-modal="true" aria-labelledby="upload-modal-title">
        <div className="modal-header">
          <h2 className="modal-title" id="upload-modal-title">Upload Study Material</h2>
          <button
            id="upload-modal-close"
            className="icon-btn"
            onClick={onClose}
            disabled={isBusy}
            aria-label="Close"
          >
            <X size={18} />
          </button>
        </div>

        <div className="modal-body">
          <div className="form-group">
            <label htmlFor="upload-subject-select">Subject</label>
            <select
              id="upload-subject-select"
              className="select-input"
              value={subject}
              onChange={e => setSubject(e.target.value as Subject)}
              disabled={isBusy}
            >
              {SUBJECTS.map(s => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>
          <UploadedFilesList subject={subject} onError={onError} disabled={isBusy} />
          <div
            className={`drop-zone ${dragOver ? 'drag-over' : ''}`}
            onClick={() => !isBusy && inputRef.current?.click()}
            onDragOver={e => { e.preventDefault(); if (!isBusy) setDragOver(true) }}
            onDragLeave={() => setDragOver(false)}
            onDrop={e => {
              e.preventDefault()
              setDragOver(false)
              if (!isBusy) addFiles(e.dataTransfer.files)
            }}
            role="button"
            tabIndex={0}
            id="pdf-drop-zone"
            aria-label="Drop PDFs here or click to browse"
            onKeyDown={e => (e.key === 'Enter' || e.key === ' ') && !isBusy && inputRef.current?.click()}
          >
            <div className="drop-zone-icon" aria-hidden="true">
              <FilePdf size={28} />
            </div>
            <p>Drop PDF files here or <strong>click to browse</strong></p>
            <span>PDF only · Max {maxMb} MB per file · Max 20 pages</span>
            <input
              ref={inputRef}
              type="file"
              accept=".pdf"
              multiple
              style={{ display: 'none' }}
              onChange={e => {
                addFiles(e.target.files)
                e.target.value = ''
              }}
            />
          </div>

          {files.length > 0 && (
            <div className="file-list">
              {files.map((f, i) => (
                <div key={`${f.name}-${f.size}-${i}`} className="file-item">
                  <FileText size={14} color="var(--accent-primary)" />
                  <span className="file-item-name">{f.name}</span>
                  <span className="file-item-size">{formatSize(f.size)}</span>
                  {!isBusy && (
                    <button
                      id={`remove-file-${i}`}
                      className="icon-btn"
                      onClick={() => removeFile(i)}
                      aria-label={`Remove ${f.name}`}
                    >
                      <Trash size={14} />
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}

          {status !== 'idle' && (
            <div className="upload-status-panel" role="status" aria-live="polite">
              <div className="upload-steps">
                <div
                  className={`upload-step ${
                    status === 'uploading'
                      ? 'active'
                      : status === 'indexing' || status === 'ready'
                        ? 'done'
                        : ''
                  }`}
                >
                  <span className="upload-step-dot" />
                  <span>Uploading</span>
                </div>
                <span className="upload-step-sep" aria-hidden="true">→</span>
                <div
                  className={`upload-step ${
                    status === 'indexing' ? 'active' : status === 'ready' ? 'done' : ''
                  }`}
                >
                  <span className="upload-step-dot" />
                  <span>Indexing</span>
                </div>
                <span className="upload-step-sep" aria-hidden="true">→</span>
                {status === 'error' ? (
                  <div className="upload-step error active">
                    <WarningCircle size={14} weight="fill" />
                    <span>Error</span>
                  </div>
                ) : (
                  <div className={`upload-step ${status === 'ready' ? 'done active' : ''}`}>
                    {status === 'ready' ? (
                      <CheckCircle size={14} weight="fill" />
                    ) : (
                      <span className="upload-step-dot" />
                    )}
                    <span>Ready</span>
                  </div>
                )}
              </div>
              {status !== 'error' && (
                <div className="progress-bar">
                  <div className="progress-fill" style={{ width: `${progress}%` }} />
                </div>
              )}
              {status === 'error' && errorMessage && (
                <p className="upload-error-text">{errorMessage}</p>
              )}
            </div>
          )}
        </div>

        <div className="modal-footer">
          <button id="upload-cancel-btn" className="btn-ghost" onClick={onClose} disabled={isBusy}>
            Cancel
          </button>
          <button
            id="upload-submit-btn"
            className="btn-primary"
            onClick={handleUpload}
            disabled={!files.length || isBusy || status === 'ready'}
          >
            <UploadSimple size={14} style={{ marginRight: 6 }} />
            {status === 'uploading'
              ? 'Uploading…'
              : status === 'indexing'
                ? 'Indexing…'
                : status === 'ready'
                  ? 'Ready'
                  : `Upload ${files.length || ''} File${files.length !== 1 ? 's' : ''}`}
          </button>
        </div>
      </div>
    </div>
  )
}
