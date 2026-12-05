import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, act, within } from '@testing-library/react'

const uploadMock = vi.fn()
let mockIsGuest = false

vi.mock('../contexts/AuthContext', () => ({
  useAuth: () => ({ isGuest: mockIsGuest }),
}))

vi.mock('../lib/api', () => ({
  uploadPdfs: (...args: unknown[]) => uploadMock(...args),
  listUploadedFiles: vi.fn().mockResolvedValue({ files: [] }),
  deleteUploadedFile: vi.fn().mockResolvedValue({ message: 'ok' }),
}))

import UploadModal from './UploadModal'

describe('UploadModal', () => {
  beforeEach(() => {
    uploadMock.mockReset()
    mockIsGuest = false
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('rejects non-PDF files and oversized files (>25MB) via onError', () => {
    const onError = vi.fn()
    render(
      <UploadModal onClose={vi.fn()} onSuccess={vi.fn()} onError={onError} />
    )

    const input = document.querySelector('input[type="file"]') as HTMLInputElement
    const badTxt = new File(['hello'], 'notes.txt', { type: 'text/plain' })
    const bigPdf = new File(['x'], 'huge.pdf', { type: 'application/pdf' })
    Object.defineProperty(bigPdf, 'size', { value: 26 * 1024 * 1024 })
    const okPdf = new File(['%PDF'], 'valid.pdf', { type: '' })

    fireEvent.change(input, { target: { files: [badTxt, bigPdf, okPdf] } })

    expect(screen.getByText('valid.pdf')).toBeInTheDocument()
    expect(screen.queryByText('notes.txt')).not.toBeInTheDocument()
    expect(screen.queryByText('huge.pdf')).not.toBeInTheDocument()
    expect(onError).toHaveBeenCalled()
  })

  it('prevents closing modal while upload is in progress', () => {
    uploadMock.mockReturnValue(new Promise(() => {})) // stays pending
    const onClose = vi.fn()
    render(
      <UploadModal onClose={onClose} onSuccess={vi.fn()} onError={vi.fn()} />
    )

    const input = document.querySelector('input[type="file"]') as HTMLInputElement
    const pdf = new File(['%PDF'], 'notes.pdf', { type: 'application/pdf' })
    fireEvent.change(input, { target: { files: [pdf] } })

    const uploadBtn = screen.getByRole('button', { name: /upload 1 file/i })
    fireEvent.click(uploadBtn)

    const closeBtn = screen.getByRole('button', { name: /close/i })
    expect(closeBtn).toBeDisabled()
    fireEvent.click(closeBtn)
    expect(onClose).not.toHaveBeenCalled()

    const overlay = document.querySelector('.modal-overlay') as HTMLElement
    fireEvent.click(overlay)
    expect(onClose).not.toHaveBeenCalled()
  })

  it('enforces and displays 5 MB limit for guest users', () => {
    mockIsGuest = true
    const onError = vi.fn()
    render(
      <UploadModal onClose={vi.fn()} onSuccess={vi.fn()} onError={onError} />
    )

    expect(screen.getByText(/max 5 mb per file/i)).toBeInTheDocument()

    const input = document.querySelector('input[type="file"]') as HTMLInputElement
    const over5Mb = new File(['x'], 'too-big-guest.pdf', { type: 'application/pdf' })
    Object.defineProperty(over5Mb, 'size', { value: 6 * 1024 * 1024 })
    const under5Mb = new File(['%PDF'], 'ok-guest.pdf', { type: 'application/pdf' })
    Object.defineProperty(under5Mb, 'size', { value: 4 * 1024 * 1024 })

    fireEvent.change(input, { target: { files: [over5Mb, under5Mb] } })

    expect(screen.getByText('ok-guest.pdf')).toBeInTheDocument()
    expect(screen.queryByText('too-big-guest.pdf')).not.toBeInTheDocument()
    expect(onError).toHaveBeenCalledWith(expect.stringContaining('exceeds 5 MB'))
  })

  it('progresses through Uploading -> Indexing -> Ready on drag-and-drop upload', async () => {
    vi.useFakeTimers()
    uploadMock.mockResolvedValue({ message: 'Uploaded 1 file' })
    const onSuccess = vi.fn()
    const onClose = vi.fn()

    render(
      <UploadModal onClose={onClose} onSuccess={onSuccess} onError={vi.fn()} />
    )

    const dropZone = screen.getByRole('button', { name: /drop pdfs here/i })
    const pdf = new File(['%PDF'], 'lecture.pdf', { type: 'application/pdf' })

    fireEvent.dragOver(dropZone)
    expect(dropZone).toHaveClass('drag-over')

    fireEvent.drop(dropZone, { dataTransfer: { files: [pdf] } })
    expect(dropZone).not.toHaveClass('drag-over')
    expect(screen.getByText('lecture.pdf')).toBeInTheDocument()

    const uploadBtn = screen.getByRole('button', { name: /upload 1 file/i })
    fireEvent.click(uploadBtn)

    expect(within(screen.getByRole('status')).getByText('Uploading').closest('.upload-step')).toHaveClass('active')

    await act(async () => {
      await Promise.resolve()
    })
    expect(within(screen.getByRole('status')).getByText('Indexing').closest('.upload-step')).toHaveClass('active')

    await act(async () => {
      vi.advanceTimersByTime(350)
    })
    expect(within(screen.getByRole('status')).getByText('Ready').closest('.upload-step')).toHaveClass('active')

    await act(async () => {
      vi.advanceTimersByTime(400)
    })
    expect(onSuccess).toHaveBeenCalledWith('Uploaded 1 file')
    expect(onClose).toHaveBeenCalled()
  })

  it('transitions to Error state when upload rejects', async () => {
    uploadMock.mockRejectedValue(new Error('Server rejected PDF'))
    const onError = vi.fn()
    const onClose = vi.fn()

    render(
      <UploadModal onClose={onClose} onSuccess={vi.fn()} onError={onError} />
    )

    const input = document.querySelector('input[type="file"]') as HTMLInputElement
    const pdf = new File(['%PDF'], 'broken.pdf', { type: 'application/pdf' })
    fireEvent.change(input, { target: { files: [pdf] } })

    const uploadBtn = screen.getByRole('button', { name: /upload 1 file/i })
    fireEvent.click(uploadBtn)

    await act(async () => {
      await Promise.resolve()
    })

    expect(screen.getByText('Error').closest('.upload-step')).toHaveClass('error')
    expect(screen.getByText('Server rejected PDF')).toBeInTheDocument()
    expect(onError).toHaveBeenCalledWith('Server rejected PDF')
    expect(onClose).not.toHaveBeenCalled()
  })
})
