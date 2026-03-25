import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { setupServer } from 'msw/node'
import { http, HttpResponse } from 'msw'
import React from 'react'
import TrendsTab from '@/pages/metrics/TrendsTab'

const AGP_SLOT = { time_of_day_min: 0, p10: 80, p25: 90, median: 120, p75: 150, p90: 170, reading_count: 5 }

const server = setupServer(
  http.get('/api/v1/metrics/agp', () => HttpResponse.json([AGP_SLOT]))
)
beforeAll(() => server.listen())
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

function wrapper({ children }: { children: React.ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return React.createElement(QueryClientProvider, { client: qc }, children)
}

it('renders time-of-day heading', async () => {
  render(<TrendsTab />, { wrapper })
  expect(await screen.findByText(/time of day/i)).toBeInTheDocument()
})
