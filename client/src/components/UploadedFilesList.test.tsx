import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'

const listMock = vi.fn()
const deleteMock = vi.fn()

vi.mock('../lib/api', () => ({
  listUploadedFiles: (...args: unknown[]) => listMock(...args),
  deleteUploadedFile: (...args: unknown[]) => deleteMock(...args),
}))

import UploadedFilesList from './UploadedFilesList'

describe('UploadedFilesList', () => {
  beforeEach(() => {
    listMock.mockReset()
    deleteMock.mockReset()
  })

  it('deletes a PDF when delete button is clicked and removes it from list', async () => {
    listMock.mockResolvedValue({
      files: [
        { id: 'f1', filename: 'kinematics.pdf', uploaded_at: '2026-12-01T10:00:00Z' },
        { id: 'f2', filename: 'optics.pdf', uploaded_at: '2026-12-02T10:00:00Z' },
      ],
    })
    deleteMock.mockResolvedValue({ message: 'File deleted successfully.' })

    const onError = vi.fn()
    render(<UploadedFilesList subject="Physics" onError={onError} />)

    await screen.findByText('kinematics.pdf')
    const delBtn = screen.getByRole('button', { name: /delete kinematics\.pdf/i })
    fireEvent.click(delBtn)

    await waitFor(() => {
      expect(deleteMock).toHaveBeenCalledWith('f1')
    })
    expect(screen.queryByText('kinematics.pdf')).not.toBeInTheDocument()
    expect(screen.getByText('optics.pdf')).toBeInTheDocument()
    expect(onError).not.toHaveBeenCalled()
  })

  it('ignores stale listUploadedFiles response when subject changes rapidly', async () => {
    let resolvePhysics!: (v: unknown) => void
    const physicsPromise = new Promise(r => {
      resolvePhysics = r
    })
    listMock
      .mockReturnValueOnce(physicsPromise)
      .mockResolvedValueOnce({
        files: [{ id: 'c1', filename: 'organic.pdf', uploaded_at: '2026-12-02T10:00:00Z' }],
      })

    const { rerender } = render(<UploadedFilesList subject="Physics" />)
    rerender(<UploadedFilesList subject="Chemistry" />)

    await screen.findByText('organic.pdf')

    resolvePhysics({
      files: [{ id: 'p1', filename: 'stale-physics.pdf', uploaded_at: '2026-12-01T10:00:00Z' }],
    })

    await waitFor(() => {
      expect(screen.getByText('organic.pdf')).toBeInTheDocument()
      expect(screen.queryByText('stale-physics.pdf')).not.toBeInTheDocument()
    })
  })

  it('renders a Sample badge instead of delete button for read-only demo files', async () => {
    listMock.mockResolvedValue({
      files: [
        {
          id: 'demo_math',
          filename: 'calculus.pdf',
          uploaded_at: '2026-01-01T00:00:00Z',
          readonly: true,
        },
        {
          id: 'gfile_1',
          filename: 'my-notes.pdf',
          uploaded_at: '2026-12-02T10:00:00Z',
        },
      ],
    })

    render(<UploadedFilesList subject="Math" />)

    await screen.findByText('calculus.pdf')
    expect(screen.getByText('Sample')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /delete calculus\.pdf/i })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /delete my-notes\.pdf/i })).toBeInTheDocument()
  })

  it('renders per-PDF context toggles and calls onToggleFile when clicked', async () => {
    listMock.mockResolvedValue({
      files: [
        { id: 'f1', filename: 'kinematics.pdf', uploaded_at: '2026-12-01T10:00:00Z' },
        { id: 'f2', filename: 'optics.pdf', uploaded_at: '2026-12-02T10:00:00Z', readonly: true },
      ],
    })

    const onToggleFile = vi.fn()
    render(
      <UploadedFilesList
        subject="Physics"
        activeFiles={['kinematics.pdf']}
        onToggleFile={onToggleFile}
        compact
      />
    )

    await screen.findByText('kinematics.pdf')

    const kinematicsToggle = screen.getByRole('checkbox', { name: /include kinematics\.pdf in ai context/i })
    const opticsToggle = screen.getByRole('checkbox', { name: /include optics\.pdf in ai context/i })

    expect(kinematicsToggle).toHaveAttribute('aria-checked', 'true')
    expect(opticsToggle).toHaveAttribute('aria-checked', 'false')

    fireEvent.click(opticsToggle)
    expect(onToggleFile).toHaveBeenCalledWith('optics.pdf')

    // Readonly file still hides delete button even with toggle enabled
    expect(screen.queryByRole('button', { name: /delete optics\.pdf/i })).not.toBeInTheDocument()
  })
})
