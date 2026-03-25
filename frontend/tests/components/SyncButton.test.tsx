import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { setupServer } from 'msw/node'
import { handlers } from '../mocks/handlers'
import SyncButton from '@/features/live/SyncButton'
import React from 'react'

const server = setupServer(...handlers)
beforeAll(() => server.listen())
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

function wrapper({ children }: { children: React.ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return React.createElement(MemoryRouter, null,
    React.createElement(QueryClientProvider, { client: qc }, children)
  )
}

const recentSync = new Date(Date.now() - 3 * 60_000).toISOString()

test('renders sync button', () => {
  render(<SyncButton lastSync={recentSync} />, { wrapper })
  expect(screen.getByRole('button')).toBeInTheDocument()
})

test('shows last sync time', () => {
  render(<SyncButton lastSync={recentSync} />, { wrapper })
  expect(screen.getByText(/ago/i)).toBeInTheDocument()
})
