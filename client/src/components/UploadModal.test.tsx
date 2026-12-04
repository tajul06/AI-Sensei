import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'

const uploadMock = vi.fn()

vi.mock('../lib/api', () => ({
  uploadPdfs: (...args: unknown[]) => uploadMock(...args),
  listUploadedFiles: vi.fn().mockResolvedValue({ files: [] }),
  deleteUploadedFile: vi.fn().mockResolvedValue({ message: 'ok' }),
}))

import UploadModal from './UploadModal'

describe('UploadModal', () => {
  beforeEach(() => {
    uploadMock.mockReset()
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
})
