import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { setupServer } from 'msw/node'
import { handlers } from '../mocks/handlers'
import { useLiveStatus } from '@/hooks/useLiveStatus'
import React from 'react'

const server = setupServer(...handlers)
beforeAll(() => server.listen())
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

function wrapper({ children }: { children: React.ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return React.createElement(QueryClientProvider, { client: qc }, children)
}

test('useLiveStatus returns glucose_mg_dl from API', async () => {
  const { result } = renderHook(() => useLiveStatus(), { wrapper })
  await waitFor(() => expect(result.current.isSuccess).toBe(true))
  expect(result.current.data?.glucose_mg_dl).toBe(142)
})

test('useLiveStatus returns trend from API', async () => {
  const { result } = renderHook(() => useLiveStatus(), { wrapper })
  await waitFor(() => expect(result.current.isSuccess).toBe(true))
  expect(result.current.data?.trend).toBe('stable')
})
