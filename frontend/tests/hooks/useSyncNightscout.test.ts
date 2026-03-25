import { renderHook, act, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { setupServer } from 'msw/node'
import { http, HttpResponse } from 'msw'
import { handlers } from '../mocks/handlers'
import { useSyncNightscout } from '@/hooks/useSyncNightscout'
import React from 'react'

const server = setupServer(...handlers)
beforeAll(() => server.listen())
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

function wrapper({ children }: { children: React.ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { mutations: { retry: false }, queries: { retry: false } } })
  return React.createElement(QueryClientProvider, { client: qc }, children)
}

test('useSyncNightscout mutation succeeds', async () => {
  const { result } = renderHook(() => useSyncNightscout(), { wrapper })
  await act(async () => { result.current.mutate() })
  await waitFor(() => expect(result.current.isSuccess).toBe(true))
})

test('useSyncNightscout mutation sets isError when server returns status: error', async () => {
  server.use(
    http.post('/api/v1/sync/nightscout', () =>
      HttpResponse.json({ status: 'error', error: 'Nightscout not configured' }, { status: 200 })
    )
  )
  const { result } = renderHook(() => useSyncNightscout(), { wrapper })
  await act(async () => { result.current.mutate() })
  await waitFor(() => expect(result.current.isError).toBe(true))
})
