import { renderHook, act, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { setupServer } from 'msw/node'
import { handlers } from '../mocks/handlers'
import { useSyncNightscout } from '@/hooks/useSyncNightscout'
import React from 'react'

const server = setupServer(...handlers)
beforeAll(() => server.listen())
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

function wrapper({ children }: { children: React.ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return React.createElement(QueryClientProvider, { client: qc }, children)
}

test('useSyncNightscout mutation succeeds', async () => {
  const { result } = renderHook(() => useSyncNightscout(), { wrapper })
  await act(async () => { result.current.mutate() })
  await waitFor(() => { return result.current.isSuccess })
  expect(result.current.isSuccess).toBe(true)
})
