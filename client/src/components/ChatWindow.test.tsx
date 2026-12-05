import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import ChatWindow, { type Message } from './ChatWindow'
import type { LeanSource } from '../lib/api'

describe('ChatWindow', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders quiet monospace retrieval-status-line while asking with empty assistant content', () => {
    const messages: Message[] = [
      { id: 'u1', role: 'user', content: 'What is Newton second law?' },
      { id: 'a1', role: 'assistant', content: '' },
    ]

    const { container, rerender } = render(
      <ChatWindow
        messages={messages}
        loading={false}
        asking={true}
        retrievalStage="Searching textbook..."
        subject="Physics"
      />
    )

    const statusLine = container.querySelector('.retrieval-status-line')
    expect(statusLine).toBeInTheDocument()
    expect(statusLine).toHaveTextContent('Searching textbook...')
    expect(statusLine).toHaveAttribute('role', 'status')

    rerender(
      <ChatWindow
        messages={messages}
        loading={false}
        asking={true}
        retrievalStage="Evaluating math..."
        subject="Physics"
      />
    )

    expect(container.querySelector('.retrieval-status-line')).toHaveTextContent('Evaluating math...')
  })

  it('folds away retrieval-status-line once content streams and keeps clickable PDF citations', () => {
    const sources: LeanSource[] = [
      {
        index: 1,
        filename: 'physics.pdf',
        page: 2,
        section: 'Dynamics',
        excerpt: 'F = ma',
      },
    ]
    const onCitationClick = vi.fn()

    const initialMessages: Message[] = [
      { id: 'u1', role: 'user', content: 'What is Newton second law?' },
      { id: 'a1', role: 'assistant', content: '' },
    ]

    const { container, rerender } = render(
      <ChatWindow
        messages={initialMessages}
        loading={false}
        asking={true}
        retrievalStage="Refining query..."
        subject="Physics"
        onCitationClick={onCitationClick}
      />
    )

    expect(container.querySelector('.retrieval-status-line')).toHaveTextContent('Refining query...')

    const streamingWithContent: Message[] = [
      { id: 'u1', role: 'user', content: 'What is Newton second law?' },
      { id: 'a1', role: 'assistant', content: 'Force equals mass [1].', sources },
    ]

    rerender(
      <ChatWindow
        messages={streamingWithContent}
        loading={false}
        asking={true}
        retrievalStage="Refining query..."
        subject="Physics"
        onCitationClick={onCitationClick}
      />
    )

    expect(container.querySelector('.retrieval-status-line')).not.toBeInTheDocument()

    const citationBtn = screen.getByRole('button', { name: /Source 1: physics\.pdf · p\. 2/i })
    expect(citationBtn).toHaveClass('citation-badge')
    fireEvent.click(citationBtn)
    expect(onCitationClick).toHaveBeenCalledWith(1, sources)

    // Once streaming completes, grounded pill is shown
    rerender(
      <ChatWindow
        messages={streamingWithContent}
        loading={false}
        asking={false}
        retrievalStage={null}
        subject="Physics"
        onCitationClick={onCitationClick}
      />
    )

    expect(screen.getByText('Grounded in 1 source')).toBeInTheDocument()
  })
})
