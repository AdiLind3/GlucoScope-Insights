import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { setupServer } from 'msw/node'
import { http, HttpResponse } from 'msw'
import React from 'react'
import SettingsPage from '@/pages/SettingsPage'

const server = setupServer(
  http.get('/api/v1/sync/status', () =>
    HttpResponse.json({
      nightscout: { last_sync: null, rows_synced: null },
      tandem: { last_sync: null, rows_synced: null },
    })
  ),
  http.get('/api/v1/metrics/summary', () =>
    HttpResponse.json({
      tir_pct: 72, tbr_pct: 2, tar_pct: 26, very_low_pct: 0, low_pct: 2,
      high_pct: 20, very_high_pct: 6, mean_glucose: 145, cv_pct: 32,
      gmi_pct: 7.1, gri: 18, mage: 65, sensor_usage_pct: 95,
      period_days: 14, reading_count: 4032,
    })
  )
)
beforeAll(() => server.listen())
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

function wrapper({ children }: { children: React.ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return React.createElement(QueryClientProvider, { client: qc }, children)
}

it('shows data coverage card heading', async () => {
  render(<SettingsPage />, { wrapper })
  expect(await screen.findByText(/data coverage/i)).toBeInTheDocument()
})
