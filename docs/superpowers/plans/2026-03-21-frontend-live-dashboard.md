# Frontend — Live Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the React PWA scaffold, data layer, responsive layout, and fully working Live Dashboard page showing real-time glucose, IOB/COB/Basal chart, ambient glow, and sync button — all consuming the existing FastAPI backend.

**Architecture:** React 18 + TypeScript + Vite 5 SPA inside `frontend/` at the project root. TanStack Query polls the FastAPI backend (port 8000) every 5s for live data. Zustand holds UI state (glowZone, selectedDays, offline flag). The responsive Layout switches between bottom-tabs (mobile) and sidebar (desktop) at the 768px breakpoint.

**Tech Stack:** React 18, TypeScript, Vite 5, Tailwind CSS 3, TanStack Query v5, Zustand 4, Framer Motion 11, Recharts 2, React Router 6, Axios 1, date-fns, Vitest, React Testing Library, msw (API mocking in tests)

**Spec:** `docs/superpowers/specs/2026-03-21-frontend-design.md`
**Plan 2 (next):** History + Metrics + Insights + Meals + Settings + PWA

---

## Session 9 Progress (2026-03-21)

**Status: Tasks 1-12 COMPLETE. Task 13 (commit) pending.**

| Task | Status | Notes |
|---|---|---|
| 1 — Scaffold | DONE | Vite + React TS, all deps, configs |
| 2 — TypeScript types | DONE | live.ts, glucose.ts, metrics.ts, sync.ts |
| 3 — Axios + Zustand | DONE | client.ts, store.ts |
| 4 — Data hooks | DONE | All 6 hooks + MSW handlers |
| 5 — App shell | DONE | router.tsx, main.tsx, placeholder pages |
| 6 — Shared components | DONE | SkeletonCard, Toast, BottomSheet |
| 7 — Responsive layout | DONE | Layout, Sidebar, BottomNav, useLayout |
| 8 — AmbientGlow + GlucoseHero | DONE | Clinical Noir design: Bebas Neue, glow, animated arrows |
| 9 — GlucoseTrace | DONE | Prediction-ready ChartPoint model, IOB/COB tooltip |
| 10 — IBCChart | DONE | Colored-border stat chips, basal 2dp |
| 11 — SyncButton | DONE | Spin + toast |
| 12 — LivePage assembly | DONE | Full composition with backdrop-blur |
| 13 — Tests + commit | PENDING | 14/14 tests pass, tsc clean — just needs commit |

**Extra improvements beyond plan:**
- `tsconfig.app.json` — added `paths: { "@/*": ["src/*"] }` so IDE resolves `@` alias
- Fonts: Bebas Neue (display numbers) + Manrope (body) loaded via Google Fonts in index.css
- Custom CSS keyframes: `pulse-up`, `pulse-down`, `live-dot` for trend arrow + header animations
- `GlucoseTrace` is prediction-ready: unified `ChartPoint` model (`actual | predicted | iob | cob`); dashed violet prediction line renders automatically when `predictionData` prop is passed
- Hover tooltip on `GlucoseTrace` shows IOB + COB for prediction-region timestamps
- Basal display capped to 2 significant decimal places (`+n.toFixed(2)`)
- `tests/setup.ts` — `ResizeObserver` polyfill for Recharts in jsdom
- RTL v16 `waitFor` pattern corrected: `expect()` inside `waitFor` instead of bare return

---

## File Map

```
frontend/
├── index.html
├── package.json
├── vite.config.ts                         ← Vite + proxy to :8000 + path aliases
├── tailwind.config.ts
├── tsconfig.json
├── vitest.config.ts
├── src/
│   ├── main.tsx                           ← React root, QueryClient, Zustand, Router
│   ├── router.tsx                         ← React Router v6, lazy page imports
│   ├── store.ts                           ← Zustand: glowZone, selectedDays, isOffline
│   ├── api/
│   │   └── client.ts                      ← Axios instance (baseURL /api/v1)
│   ├── types/
│   │   ├── live.ts                        ← LiveStatus, IOBPoint
│   │   ├── glucose.ts                     ← GlucoseReading, DailyStats
│   │   ├── metrics.ts                     ← MetricsSummary, AGPSlot, Pattern
│   │   └── sync.ts                        ← SyncStatus
│   ├── hooks/
│   │   ├── useLayout.ts                   ← isMobile boolean from 768px breakpoint
│   │   ├── useLiveStatus.ts               ← GET /live/status, 5s poll
│   │   ├── useIOBCurve.ts                 ← GET /live/iob-curve, 5s poll
│   │   ├── useCurrentGlucose.ts           ← GET /glucose/current, 5s poll (includes age_min)
│   │   ├── useGlucoseHistory.ts           ← GET /glucose/history?hours=N, 1h stale
│   │   ├── useSyncStatus.ts               ← GET /sync/status, 60s stale
│   │   └── useSyncNightscout.ts           ← POST /sync/nightscout mutation
│   ├── shared/
│   │   ├── Layout.tsx                     ← switches sidebar vs bottom-tabs by breakpoint
│   │   ├── Sidebar.tsx                    ← desktop persistent nav (240px)
│   │   ├── BottomNav.tsx                  ← 5 tabs + center camera FAB
│   │   ├── SkeletonCard.tsx               ← loading placeholder
│   │   ├── Toast.tsx                      ← success/error notification
│   │   └── BottomSheet.tsx                ← mobile modal wrapper
│   ├── features/
│   │   └── live/
│   │       ├── AmbientGlow.tsx            ← full-screen glow layer (Framer Motion)
│   │       ├── GlucoseHero.tsx            ← large BG number + trend arrow + RoC
│   │       ├── GlucoseTrace.tsx           ← Recharts LineChart, zone bands, markers
│   │       ├── IBCChart.tsx               ← IOB/COB/Basal stacked area (Recharts)
│   │       └── SyncButton.tsx             ← POST /sync/nightscout trigger
│   └── pages/
│       ├── LivePage.tsx                   ← composes all live/ features
│       ├── HistoryPage.tsx                ← placeholder (Plan 2)
│       ├── MetricsPage.tsx                ← placeholder (Plan 2)
│       ├── InsightsPage.tsx               ← placeholder (Plan 2)
│       ├── MealLoggerPage.tsx             ← placeholder (Plan 2)
│       └── SettingsPage.tsx               ← placeholder (Plan 2)
└── tests/
    ├── setup.ts                           ← RTL + jest-dom setup
    ├── mocks/
    │   └── handlers.ts                    ← msw request handlers
    ├── hooks/
    │   ├── useLiveStatus.test.ts
    │   ├── useSyncNightscout.test.ts
    │   └── useGlucoseHistory.test.ts
    └── components/
        ├── AmbientGlow.test.tsx
        ├── GlucoseHero.test.tsx
        ├── IBCChart.test.tsx
        └── SyncButton.test.tsx
```

---

## Task 1: Project Scaffold

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/vite.config.ts`
- Create: `frontend/tailwind.config.ts`
- Create: `frontend/tsconfig.json`
- Create: `frontend/index.html`
- Create: `frontend/vitest.config.ts`

- [ ] **Step 1: Create the frontend directory and initialise the project**

```bash
cd c:/Dev/GlucoScope-Insights
mkdir frontend
cd frontend
npm create vite@latest . -- --template react-ts
```

Expected: Vite scaffold created with `src/`, `index.html`, `package.json`.

- [ ] **Step 2: Install all dependencies**

```bash
npm install \
  react-router-dom@6 \
  @tanstack/react-query@5 \
  zustand@4 \
  axios@1 \
  framer-motion@11 \
  recharts@2 \
  date-fns \
  class-variance-authority clsx tailwind-merge \
  lucide-react

npm install -D \
  @vitejs/plugin-react \
  tailwindcss@3 postcss autoprefixer \
  @tailwindcss/typography \
  vitest @vitest/ui \
  @testing-library/react @testing-library/jest-dom @testing-library/user-event \
  jsdom msw@2
```

- [ ] **Step 3: Initialise Tailwind**

```bash
npx tailwindcss init -p
```

- [ ] **Step 4: Write `vite.config.ts`**

```typescript
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { '@': path.resolve(__dirname, './src') },
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})
```

- [ ] **Step 5: Write `vitest.config.ts`**

```typescript
import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import path from 'path'

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./tests/setup.ts'],
  },
  resolve: {
    alias: { '@': path.resolve(__dirname, './src') },
  },
})
```

- [ ] **Step 6: Write `tailwind.config.ts`**

```typescript
import type { Config } from 'tailwindcss'

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          green:  '#059669',
          amber:  '#F59E0B',
          orange: '#EA580C',
          red:    '#DC2626',
          darkred:'#991B1B',
        },
        surface: {
          base:  '#0A0A0F',
          card:  '#111827',
          hover: '#1F2937',
          border:'#1F2937',
        },
      },
    },
  },
  plugins: [],
} satisfies Config
```

- [ ] **Step 7: Write `src/index.css`** (replace Vite default)

```css
@tailwind base;
@tailwind components;
@tailwind utilities;

:root {
  color-scheme: dark;
}

body {
  background-color: #0A0A0F;
  color: #fff;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  margin: 0;
}
```

- [ ] **Step 8: Write `tests/setup.ts`**

```typescript
import '@testing-library/jest-dom'
```

- [ ] **Step 9: Verify the dev server starts**

```bash
npm run dev
```

Expected: `Local: http://localhost:5173/` with the default Vite page.

---

## Task 2: TypeScript Types

**Files:**
- Create: `frontend/src/types/live.ts`
- Create: `frontend/src/types/glucose.ts`
- Create: `frontend/src/types/metrics.ts`
- Create: `frontend/src/types/sync.ts`

No tests needed — types are validated at compile time by TypeScript.

- [ ] **Step 1: Write `src/types/live.ts`**

```typescript
export type GlowZone = 'in-range' | 'high' | 'very-high' | 'low' | 'very-low'

export type TrendDirection = 'stable' | 'rising' | 'falling'

export interface LiveStatus {
  glucose_mg_dl: number
  trend: TrendDirection
  roc_mg_dl_per_min: number
  iob_units: number
  cob_grams: number
  basal_rate_u_hr: number
  is_temp_basal: boolean
}

export interface IOBPoint {
  timestamp: string
  iob_units: number
}

export function glucoseToGlowZone(mg: number): GlowZone {
  if (mg < 54)  return 'very-low'
  if (mg < 70)  return 'low'
  if (mg <= 180) return 'in-range'
  if (mg <= 250) return 'high'
  return 'very-high'
}
```

- [ ] **Step 2: Write `src/types/glucose.ts`**

```typescript
export interface GlucoseReading {
  timestamp: string
  glucose_mg_dl: number
}

export interface CurrentGlucose {
  glucose_mg_dl: number
  trend: string
  roc_mg_dl_per_min: number | null
  age_min: number
}

export interface DailyStats {
  date: string
  mean: number
  min: number
  max: number
  count: number
}
```

- [ ] **Step 3: Write `src/types/metrics.ts`**

```typescript
export interface MetricsSummary {
  tir_pct: number
  tbr_pct: number
  tar_pct: number
  very_low_pct: number
  low_pct: number
  high_pct: number
  very_high_pct: number
  mean_glucose: number
  cv_pct: number
  gmi_pct: number
  gri: number
  mage: number
  sensor_usage_pct: number
  period_days: number
  reading_count: number
  [key: string]: number
}

export interface AGPSlot {
  time_slot: string
  p10: number
  p25: number
  p50: number
  p75: number
  p90: number
}

export interface Pattern {
  pattern_type: string
  detected: boolean
  confidence: number
  severity: 'low' | 'medium' | 'high'
  evidence: Record<string, unknown>
}
```

- [ ] **Step 4: Write `src/types/sync.ts`**

```typescript
export interface SyncSourceStatus {
  last_sync: string | null
  rows_synced: number | null
}

export interface SyncStatus {
  nightscout: SyncSourceStatus
  tandem: SyncSourceStatus
}
```

- [ ] **Step 5: Verify TypeScript compiles with no errors**

```bash
npx tsc --noEmit
```

Expected: No output (no errors).

---

## Task 3: Axios Client + Zustand Store

**Files:**
- Create: `frontend/src/api/client.ts`
- Create: `frontend/src/store.ts`

- [ ] **Step 1: Write `src/api/client.ts`**

```typescript
import axios from 'axios'

const client = axios.create({
  baseURL: '/api/v1',
  headers: { 'Content-Type': 'application/json' },
})

client.interceptors.response.use(
  (response) => response,
  (error) => Promise.reject(error)
)

export default client
```

- [ ] **Step 2: Write `src/store.ts`**

```typescript
import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { GlowZone } from '@/types/live'

interface AppStore {
  selectedDays: 7 | 14 | 30 | 90
  glowZone: GlowZone
  isOffline: boolean
  setSelectedDays: (days: 7 | 14 | 30 | 90) => void
  setGlowZone: (zone: GlowZone) => void
  setIsOffline: (offline: boolean) => void
}

export const useAppStore = create<AppStore>()(
  persist(
    (set) => ({
      selectedDays: 14,
      glowZone: 'in-range',
      isOffline: false,
      setSelectedDays: (days) => set({ selectedDays: days }),
      setGlowZone: (zone) => set({ glowZone: zone }),
      setIsOffline: (offline) => set({ isOffline: offline }),
    }),
    {
      name: 'glucovision-app',
      partialize: (state) => ({ selectedDays: state.selectedDays }),
    }
  )
)
```

- [ ] **Step 3: Verify TypeScript compiles**

```bash
npx tsc --noEmit
```

Expected: No errors.

---

## Task 4: Data Hooks (TDD)

**Files:**
- Create: `frontend/tests/mocks/handlers.ts`
- Create: `frontend/tests/hooks/useLiveStatus.test.ts`
- Create: `frontend/tests/hooks/useSyncNightscout.test.ts`
- Create: `frontend/src/hooks/useLiveStatus.ts`
- Create: `frontend/src/hooks/useIOBCurve.ts`
- Create: `frontend/src/hooks/useCurrentGlucose.ts`
- Create: `frontend/src/hooks/useSyncStatus.ts`
- Create: `frontend/src/hooks/useSyncNightscout.ts`
- Create: `frontend/src/hooks/useLayout.ts`

- [ ] **Step 1: Write msw handlers**

```typescript
// tests/mocks/handlers.ts
import { http, HttpResponse } from 'msw'
import type { LiveStatus } from '@/types/live'

const mockLiveStatus: LiveStatus = {
  glucose_mg_dl: 142,
  trend: 'stable',
  roc_mg_dl_per_min: 0.5,
  iob_units: 2.3,
  cob_grams: 15,
  basal_rate_u_hr: 1.2,
  is_temp_basal: false,
}

export const handlers = [
  http.get('/api/v1/live/status', () => HttpResponse.json(mockLiveStatus)),
  http.get('/api/v1/live/iob-curve', () =>
    HttpResponse.json([
      { timestamp: '2026-03-21T10:00:00', iob_units: 2.3 },
      { timestamp: '2026-03-21T11:00:00', iob_units: 1.1 },
    ])
  ),
  http.get('/api/v1/glucose/current', () =>
    HttpResponse.json({
      glucose_mg_dl: 142,
      trend: 'stable',
      roc_mg_dl_per_min: 0.5,
      age_min: 4.2,
    })
  ),
  http.get('/api/v1/sync/status', () =>
    HttpResponse.json({
      nightscout: { last_sync: '2026-03-21T09:55:00', rows_synced: 12 },
      tandem: { last_sync: null, rows_synced: null },
    })
  ),
  http.post('/api/v1/sync/nightscout', () =>
    HttpResponse.json({ status: 'ok', rows_synced: 8 })
  ),
]
```

- [ ] **Step 2: Write failing test for `useLiveStatus`**

```typescript
// tests/hooks/useLiveStatus.test.ts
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
  await waitFor(() => { return result.current.isSuccess })
  expect(result.current.data?.glucose_mg_dl).toBe(142)
})

test('useLiveStatus returns trend from API', async () => {
  const { result } = renderHook(() => useLiveStatus(), { wrapper })
  await waitFor(() => { return result.current.isSuccess })
  expect(result.current.data?.trend).toBe('stable')
})
```

- [ ] **Step 3: Run test to verify it fails**

```bash
npx vitest run tests/hooks/useLiveStatus.test.ts
```

Expected: FAIL — `Cannot find module '@/hooks/useLiveStatus'`

- [ ] **Step 4: Implement `src/hooks/useLiveStatus.ts`**

```typescript
import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { LiveStatus } from '@/types/live'

export function useLiveStatus() {
  return useQuery<LiveStatus>({
    queryKey: ['live', 'status'],
    queryFn: () => client.get('/live/status').then((r) => r.data),
    staleTime: 5_000,
    refetchInterval: 5_000,
  })
}
```

- [ ] **Step 5: Run test to verify it passes**

```bash
npx vitest run tests/hooks/useLiveStatus.test.ts
```

Expected: PASS (2 tests)

- [ ] **Step 6: Implement simple hooks (no dedicated tests — same pattern as useLiveStatus)**

`src/hooks/useIOBCurve.ts`:
```typescript
import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { IOBPoint } from '@/types/live'

export function useIOBCurve() {
  return useQuery<IOBPoint[]>({
    queryKey: ['live', 'iob-curve'],
    queryFn: () => client.get('/live/iob-curve').then((r) => r.data),
    staleTime: 5_000,
    refetchInterval: 5_000,
  })
}
```

`src/hooks/useSyncStatus.ts`:
```typescript
import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { SyncStatus } from '@/types/sync'

export function useSyncStatus() {
  return useQuery<SyncStatus>({
    queryKey: ['sync', 'status'],
    queryFn: () => client.get('/sync/status').then((r) => r.data),
    staleTime: 60_000,
  })
}
```

`src/hooks/useLayout.ts`:
```typescript
import { useEffect, useState } from 'react'

export function useLayout() {
  const [isMobile, setIsMobile] = useState(() => window.matchMedia('(max-width: 767px)').matches)
  useEffect(() => {
    const mq = window.matchMedia('(max-width: 767px)')
    const handler = (e: MediaQueryListEvent) => setIsMobile(e.matches)
    mq.addEventListener('change', handler)
    return () => mq.removeEventListener('change', handler)
  }, [])
  return { isMobile }
}
```

`src/hooks/useCurrentGlucose.ts`:
```typescript
import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { CurrentGlucose } from '@/types/glucose'

export function useCurrentGlucose() {
  return useQuery<CurrentGlucose>({
    queryKey: ['glucose', 'current'],
    queryFn: () => client.get('/glucose/current').then((r) => r.data),
    staleTime: 5_000,
    refetchInterval: 5_000,
  })
}
```

No unit test for `useLayout` — it relies on `window.matchMedia` which jsdom does not implement. Layout is verified end-to-end in Task 12 Step 5 by resizing the browser window.

- [ ] **Step 7: Write failing test for `useSyncNightscout`**

```typescript
// tests/hooks/useSyncNightscout.test.ts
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
```

- [ ] **Step 7b: Run test to verify it fails**

```bash
npx vitest run tests/hooks/useSyncNightscout.test.ts
```

Expected: FAIL — `Cannot find module '@/hooks/useSyncNightscout'`

- [ ] **Step 7c: Implement `src/hooks/useSyncNightscout.ts`**

```typescript
import { useMutation, useQueryClient } from '@tanstack/react-query'
import client from '@/api/client'

export function useSyncNightscout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => client.post('/sync/nightscout').then((r) => r.data),
    onSuccess: () => qc.invalidateQueries(),
  })
}
```

- [ ] **Step 8: Run all hook tests**

```bash
npx vitest run tests/hooks/
```

Expected: PASS (3 tests: 2 useLiveStatus + 1 useSyncNightscout)

- [ ] **Step 9: Commit**

```bash
cd c:/Dev/GlucoScope-Insights
git add frontend/
git commit -m "feat(frontend): scaffold + types + axios + zustand + data hooks"
```

---

## Task 5: App Shell — Router + Providers

**Files:**
- Create: `frontend/src/shared/SkeletonCard.tsx` (minimal stub; Task 6 expands it)
- Create: `frontend/src/router.tsx`
- Modify: `frontend/src/main.tsx`

- [ ] **Step 1: Create minimal `src/shared/SkeletonCard.tsx` stub** (Task 6 expands this)

```tsx
interface Props { className?: string }
export default function SkeletonCard({ className = '' }: Props) {
  return <div className={`animate-pulse bg-surface-card rounded-2xl h-24 ${className}`} />
}
```

- [ ] **Step 2: Write `src/router.tsx`**

```tsx
import { lazy, Suspense } from 'react'
import { createBrowserRouter, RouterProvider } from 'react-router-dom'
import Layout from '@/shared/Layout'
import SkeletonCard from '@/shared/SkeletonCard'

const LivePage       = lazy(() => import('@/pages/LivePage'))
const HistoryPage    = lazy(() => import('@/pages/HistoryPage'))
const MetricsPage    = lazy(() => import('@/pages/MetricsPage'))
const InsightsPage   = lazy(() => import('@/pages/InsightsPage'))
const MealLoggerPage = lazy(() => import('@/pages/MealLoggerPage'))
const SettingsPage   = lazy(() => import('@/pages/SettingsPage'))

const router = createBrowserRouter([
  {
    path: '/',
    element: <Layout />,
    children: [
      { index: true,        element: <Suspense fallback={<SkeletonCard />}><LivePage /></Suspense> },
      { path: 'history',    element: <Suspense fallback={<SkeletonCard />}><HistoryPage /></Suspense> },
      { path: 'metrics/*',  element: <Suspense fallback={<SkeletonCard />}><MetricsPage /></Suspense> },
      { path: 'insights',   element: <Suspense fallback={<SkeletonCard />}><InsightsPage /></Suspense> },
      { path: 'meals',      element: <Suspense fallback={<SkeletonCard />}><MealLoggerPage /></Suspense> },
      { path: 'settings',   element: <Suspense fallback={<SkeletonCard />}><SettingsPage /></Suspense> },
    ],
  },
])

export default function App() {
  return <RouterProvider router={router} />
}
```

- [ ] **Step 3: Write `src/main.tsx`**

```tsx
import React from 'react'
import ReactDOM from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './router'
import './index.css'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 5_000, retry: 1 },
  },
})

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </React.StrictMode>
)
```

- [ ] **Step 4: Add placeholder pages so the router doesn't error**

Each placeholder page (`HistoryPage`, `MetricsPage`, `InsightsPage`, `MealLoggerPage`, `SettingsPage`) is one line:

```tsx
// src/pages/HistoryPage.tsx
export default function HistoryPage() { return <div className="p-4 text-gray-500">History — coming in Plan 2</div> }
```

Repeat for each placeholder page.

---

## Task 6: Shared Components

**Files:**
- Create: `frontend/src/shared/SkeletonCard.tsx`
- Create: `frontend/src/shared/Toast.tsx`
- Create: `frontend/src/shared/BottomSheet.tsx`

- [ ] **Step 1: Write `src/shared/SkeletonCard.tsx`**

```tsx
export default function SkeletonCard({ className = '' }: { className?: string }) {
  return (
    <div className={`bg-surface-card rounded-2xl p-5 border border-surface-border animate-pulse ${className}`}>
      <div className="h-4 bg-surface-hover rounded w-1/3 mb-3" />
      <div className="h-10 bg-surface-hover rounded w-1/2 mb-2" />
      <div className="h-3 bg-surface-hover rounded w-2/3" />
    </div>
  )
}
```

- [ ] **Step 2: Write `src/shared/Toast.tsx`**

```tsx
import { useEffect } from 'react'

interface ToastProps {
  message: string
  type: 'success' | 'error'
  onClose: () => void
}

export default function Toast({ message, type, onClose }: ToastProps) {
  useEffect(() => {
    const t = setTimeout(onClose, 3000)
    return () => clearTimeout(t)
  }, [onClose])

  const colors = type === 'success'
    ? 'bg-brand-green border-green-700'
    : 'bg-red-900 border-red-700'

  return (
    <div className={`fixed bottom-24 left-1/2 -translate-x-1/2 z-50 px-4 py-2 rounded-xl border text-sm font-medium text-white shadow-lg ${colors}`}>
      {message}
    </div>
  )
}
```

- [ ] **Step 3: Write `src/shared/BottomSheet.tsx`**

```tsx
import { motion, AnimatePresence } from 'framer-motion'

interface BottomSheetProps {
  open: boolean
  onClose: () => void
  children: React.ReactNode
}

export default function BottomSheet({ open, onClose, children }: BottomSheetProps) {
  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div
            className="fixed inset-0 bg-black/60 z-40"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            onClick={onClose}
          />
          <motion.div
            className="fixed bottom-0 left-0 right-0 z-50 bg-surface-card rounded-t-2xl p-5 border-t border-surface-border"
            initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }}
            transition={{ type: 'spring', damping: 30, stiffness: 300 }}
          >
            {children}
          </motion.div>
        </>
      )}
    </AnimatePresence>
  )
}
```

---

## Task 7: Responsive Layout + Navigation

**Files:**
- Create: `frontend/src/shared/Layout.tsx`
- Create: `frontend/src/shared/Sidebar.tsx`
- Create: `frontend/src/shared/BottomNav.tsx`

- [ ] **Step 1: Write `src/shared/Sidebar.tsx`**

```tsx
import { NavLink } from 'react-router-dom'
import { Activity, BarChart2, Clock, Lightbulb, UtensilsCrossed, Settings } from 'lucide-react'

const links = [
  { to: '/',        label: 'Live',     Icon: Activity },
  { to: '/history', label: 'History',  Icon: Clock },
  { to: '/metrics', label: 'Metrics',  Icon: BarChart2 },
  { to: '/insights',label: 'Insights', Icon: Lightbulb },
  { to: '/meals',   label: 'Meals',    Icon: UtensilsCrossed },
  { to: '/settings',label: 'Settings', Icon: Settings },
]

export default function Sidebar() {
  return (
    <nav className="w-60 h-screen bg-surface-card border-r border-surface-border flex flex-col p-4 fixed left-0 top-0 z-30">
      <div className="text-lg font-bold tracking-tight mb-6 text-white">GlucoVision</div>
      <div className="flex flex-col gap-1">
        {links.map(({ to, label, Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-brand-green/20 text-brand-green'
                  : 'text-gray-500 hover:text-white hover:bg-surface-hover'
              }`
            }
          >
            <Icon size={18} />
            {label}
          </NavLink>
        ))}
      </div>
    </nav>
  )
}
```

- [ ] **Step 2: Write `src/shared/BottomNav.tsx`**

```tsx
import { NavLink, useNavigate } from 'react-router-dom'
import { Activity, Clock, BarChart2, Lightbulb, Camera } from 'lucide-react'

const tabs = [
  { to: '/',        label: 'Live',     Icon: Activity },
  { to: '/history', label: 'History',  Icon: Clock },
  null, // camera FAB slot
  { to: '/metrics', label: 'Metrics',  Icon: BarChart2 },
  { to: '/insights',label: 'Insights', Icon: Lightbulb },
]

export default function BottomNav() {
  const navigate = useNavigate()
  return (
    <nav className="fixed bottom-0 left-0 right-0 z-30 bg-surface-card border-t border-surface-border">
      <div className="flex items-end h-16 px-2">
        {tabs.map((tab, i) => {
          if (!tab) {
            return (
              <button
                key="camera"
                onClick={() => navigate('/meals')}
                className="flex-1 flex flex-col items-center justify-center pb-1"
              >
                <div className="w-12 h-12 rounded-full bg-brand-green flex items-center justify-center shadow-lg shadow-brand-green/40 -translate-y-3">
                  <Camera size={22} className="text-white" />
                </div>
                <span className="text-[10px] text-brand-green font-medium -mt-1">Meal</span>
              </button>
            )
          }
          return (
            <NavLink
              key={tab.to}
              to={tab.to}
              end={tab.to === '/'}
              className={({ isActive }) =>
                `flex-1 flex flex-col items-center justify-center gap-1 pb-2 pt-1 text-[10px] font-medium transition-colors ${
                  isActive ? 'text-brand-green' : 'text-gray-600'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <tab.Icon size={20} className={isActive ? 'text-brand-green' : 'text-gray-600'} />
                  {tab.label}
                </>
              )}
            </NavLink>
          )
        })}
      </div>
    </nav>
  )
}
```

- [ ] **Step 3: Write `src/shared/Layout.tsx`**

```tsx
import { Outlet } from 'react-router-dom'
import { useLayout } from '@/hooks/useLayout'
import Sidebar from './Sidebar'
import BottomNav from './BottomNav'

export default function Layout() {
  const { isMobile } = useLayout()
  return (
    <div className="min-h-screen bg-surface-base">
      {!isMobile && <Sidebar />}
      <main className={`${!isMobile ? 'pl-60' : ''} pb-16`}>
        <Outlet />
      </main>
      {isMobile && <BottomNav />}
    </div>
  )
}
```

- [ ] **Step 4: Start the dev server and verify the navigation renders**

```bash
npm run dev
```

Expected: Sidebar visible on desktop, bottom tabs on mobile (narrow the browser window). All nav links work. Placeholder pages show their "coming in Plan 2" messages.

---

## Task 8: Live Page — Ambient Glow + Glucose Hero (TDD)

**Files:**
- Create: `frontend/tests/components/GlucoseHero.test.tsx`
- Create: `frontend/tests/components/AmbientGlow.test.tsx`
- Create: `frontend/src/features/live/AmbientGlow.tsx`
- Create: `frontend/src/features/live/GlucoseHero.tsx`

- [ ] **Step 1: Write failing test for `GlucoseHero`**

```tsx
// tests/components/GlucoseHero.test.tsx
import { render, screen } from '@testing-library/react'
import GlucoseHero from '@/features/live/GlucoseHero'

test('displays glucose value', () => {
  render(<GlucoseHero glucose={142} trend="stable" roc={0.5} ageMin={3} />)
  expect(screen.getByText('142')).toBeInTheDocument()
})

test('displays trend direction text', () => {
  render(<GlucoseHero glucose={142} trend="rising" roc={1.2} ageMin={3} />)
  expect(screen.getByText(/rising/i)).toBeInTheDocument()
})

test('displays age in minutes', () => {
  render(<GlucoseHero glucose={142} trend="stable" roc={0.5} ageMin={4} />)
  expect(screen.getByText(/4 min ago/i)).toBeInTheDocument()
})
```

- [ ] **Step 2: Run test to verify it fails**

```bash
npx vitest run tests/components/GlucoseHero.test.tsx
```

Expected: FAIL — module not found.

- [ ] **Step 3: Write failing test for `AmbientGlow`**

```tsx
// tests/components/AmbientGlow.test.tsx
import { render } from '@testing-library/react'
import { useAppStore } from '@/store'
import AmbientGlow from '@/features/live/AmbientGlow'

test('renders glow layer for in-range zone', () => {
  useAppStore.setState({ glowZone: 'in-range' })
  render(<AmbientGlow />)
  expect(document.querySelector('.fixed.inset-0')).not.toBeNull()
})

test('renders glow layer for low zone', () => {
  useAppStore.setState({ glowZone: 'low' })
  render(<AmbientGlow />)
  expect(document.querySelector('.fixed.inset-0')).not.toBeNull()
})
```

- [ ] **Step 3b: Run test to verify it fails**

```bash
npx vitest run tests/components/AmbientGlow.test.tsx
```

Expected: FAIL — module not found.

- [ ] **Step 4: Implement `src/features/live/AmbientGlow.tsx`**

```tsx
import { motion, AnimatePresence } from 'framer-motion'
import { useAppStore } from '@/store'

const zoneStyles: Record<string, { color: string; opacity: number; duration: number }> = {
  'in-range':  { color: '5,150,105',   opacity: 0.18, duration: 4   },
  'high':      { color: '245,158,11',  opacity: 0.22, duration: 2.5 },
  'very-high': { color: '234,88,12',   opacity: 0.24, duration: 2   },
  'low':       { color: '220,38,38',   opacity: 0.24, duration: 1.4 },
  'very-low':  { color: '153,27,27',   opacity: 0.32, duration: 0.9 },
}

export default function AmbientGlow() {
  const glowZone = useAppStore((s) => s.glowZone)
  const { color, opacity, duration } = zoneStyles[glowZone]

  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={glowZone}
        className="fixed inset-0 pointer-events-none z-0"
        initial={{ opacity: 0 }}
        animate={{ opacity: [opacity * 0.6, opacity, opacity * 0.6] }}
        exit={{ opacity: 0 }}
        transition={{ opacity: { duration, repeat: Infinity, ease: 'easeInOut' } }}
        style={{
          background: `radial-gradient(ellipse 80% 50% at 50% 10%, rgb(${color}) 0%, transparent 70%)`,
        }}
      />
    </AnimatePresence>
  )
}
```

- [ ] **Step 5: Run AmbientGlow test to verify it passes**

```bash
npx vitest run tests/components/AmbientGlow.test.tsx
```

Expected: PASS (2 tests)

- [ ] **Step 6: Implement `src/features/live/GlucoseHero.tsx`**

```tsx
import type { TrendDirection } from '@/types/live'

const trendArrow: Record<TrendDirection, string> = {
  stable:  '→',
  rising:  '↗',
  falling: '↘',
}

const trendColor: Record<TrendDirection, string> = {
  stable:  'text-gray-400',
  rising:  'text-amber-400',
  falling: 'text-blue-400',
}

interface Props {
  glucose: number
  trend: TrendDirection
  roc: number
  ageMin: number
}

export default function GlucoseHero({ glucose, trend, roc, ageMin }: Props) {
  const glucoseColor =
    glucose < 54  ? 'text-red-600' :
    glucose < 70  ? 'text-red-400' :
    glucose <= 180 ? 'text-emerald-400' :
    glucose <= 250 ? 'text-amber-400' :
                     'text-orange-500'

  return (
    <div className="px-5 pt-6 pb-4">
      <div className={`text-7xl font-black leading-none tracking-tight ${glucoseColor}`}>
        {glucose}
      </div>
      <div className="flex items-center gap-3 mt-2 text-sm text-gray-400">
        <span className={`text-xl ${trendColor[trend]}`}>{trendArrow[trend]}</span>
        <span className="capitalize">{trend}</span>
        <span>{roc > 0 ? '+' : ''}{roc.toFixed(1)} mg/dL/min</span>
        <span className="ml-auto">{ageMin} min ago</span>
      </div>
    </div>
  )
}
```

- [ ] **Step 7: Run GlucoseHero test to verify it passes**

```bash
npx vitest run tests/components/GlucoseHero.test.tsx
```

Expected: PASS (3 tests)

---

## Task 9: Live Page — Glucose Trace Chart

**Files:**
- Create: `frontend/src/features/live/GlucoseTrace.tsx`

No unit test — Recharts SVG output is best verified visually in the browser. Integration verified in Task 12.

- [ ] **Step 1: Write `src/features/live/GlucoseTrace.tsx`**

```tsx
import {
  LineChart, Line, ReferenceLine, ReferenceArea,
  XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
} from 'recharts'
import type { GlucoseReading } from '@/types/glucose'
import { format } from 'date-fns'

interface Props {
  data: GlucoseReading[]
  height?: number
}

function CustomTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null
  const mg = payload[0].value as number
  const color = mg < 70 ? '#f87171' : mg > 180 ? '#fbbf24' : '#10b981'
  return (
    <div className="bg-surface-card border border-surface-border rounded-xl px-3 py-2 text-xs">
      <div className="font-bold" style={{ color }}>{mg} mg/dL</div>
      <div className="text-gray-500">{format(new Date(label), 'HH:mm')}</div>
    </div>
  )
}

export default function GlucoseTrace({ data, height = 160 }: Props) {
  return (
    <div className="px-2" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
          {/* Zone bands */}
          <ReferenceArea y1={250} fill="#EA580C" fillOpacity={0.08} />
          <ReferenceArea y1={180} y2={250} fill="#F59E0B" fillOpacity={0.08} />
          <ReferenceArea y1={70}  y2={180} fill="#059669" fillOpacity={0.06} />
          <ReferenceArea y1={54}  y2={70}  fill="#DC2626" fillOpacity={0.08} />
          <ReferenceArea y2={54}  fill="#991B1B" fillOpacity={0.12} />
          {/* Target lines */}
          <ReferenceLine y={180} stroke="#F59E0B" strokeOpacity={0.3} strokeDasharray="4 4" />
          <ReferenceLine y={70}  stroke="#DC2626" strokeOpacity={0.3} strokeDasharray="4 4" />
          <CartesianGrid stroke="#1F2937" strokeOpacity={0.5} vertical={false} />
          <XAxis
            dataKey="timestamp"
            tickFormatter={(v) => format(new Date(v), 'HH:mm')}
            tick={{ fill: '#4B5563', fontSize: 10 }}
            axisLine={false} tickLine={false}
          />
          <YAxis
            domain={[40, 300]}
            tick={{ fill: '#4B5563', fontSize: 10 }}
            axisLine={false} tickLine={false}
          />
          <Tooltip content={<CustomTooltip />} />
          <Line
            type="monotone"
            dataKey="glucose_mg_dl"
            stroke="#10b981"
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4, fill: '#10b981' }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
```

---

## Task 10: Live Page — IBC Stacked Area Chart (TDD)

**Files:**
- Create: `frontend/tests/components/IBCChart.test.tsx`
- Create: `frontend/src/features/live/IBCChart.tsx`

- [ ] **Step 1: Write failing test**

```tsx
// tests/components/IBCChart.test.tsx
import { render, screen } from '@testing-library/react'
import IBCChart from '@/features/live/IBCChart'

const mockCurve = [
  { timestamp: '2026-03-21T10:00:00', iob_units: 2.3 },
  { timestamp: '2026-03-21T11:00:00', iob_units: 1.1 },
  { timestamp: '2026-03-21T12:00:00', iob_units: 0.2 },
]

test('renders IOB stat chip', () => {
  render(<IBCChart iob={2.3} cob={15} basalRate={1.2} isTempBasal={false} iobCurve={mockCurve} />)
  expect(screen.getByText(/2\.3/)).toBeInTheDocument()
})

test('renders COB stat chip', () => {
  render(<IBCChart iob={2.3} cob={15} basalRate={1.2} isTempBasal={false} iobCurve={mockCurve} />)
  expect(screen.getByText(/15/)).toBeInTheDocument()
})

test('shows temp basal label when is_temp_basal is true', () => {
  render(<IBCChart iob={2.3} cob={15} basalRate={0.8} isTempBasal={true} iobCurve={mockCurve} />)
  expect(screen.getByText(/temp/i)).toBeInTheDocument()
})
```

- [ ] **Step 2: Run test to verify it fails**

```bash
npx vitest run tests/components/IBCChart.test.tsx
```

Expected: FAIL — module not found.

- [ ] **Step 3: Implement `src/features/live/IBCChart.tsx`**

```tsx
import { AreaChart, Area, XAxis, YAxis, ResponsiveContainer, ReferenceLine, Tooltip } from 'recharts'
import type { IOBPoint } from '@/types/live'
import { format, parseISO } from 'date-fns'

interface Props {
  iob: number
  cob: number
  basalRate: number
  isTempBasal: boolean
  iobCurve: IOBPoint[]
}

function buildChartData(iobCurve: IOBPoint[], cobGrams: number) {
  return iobCurve.map((pt, i) => {
    const elapsed = i * 5  // backend calculate_iob_curve uses step_min=5
    const cobRemaining = Math.max(0, cobGrams * (1 - elapsed / 180))  // 180 = 3h COB absorption window (spec Section 5)
    return {
      time: pt.timestamp,
      iob: pt.iob_units,
      cob: cobRemaining,
    }
  })
}

export default function IBCChart({ iob, cob, basalRate, isTempBasal, iobCurve }: Props) {
  const data = buildChartData(iobCurve, cob)

  return (
    <div className="bg-surface-card rounded-2xl border border-surface-border p-4">
      {/* Stat chips */}
      <div className="flex gap-3 mb-3">
        <div className="flex-1 bg-surface-base rounded-xl p-3">
          <div className="text-[9px] text-gray-600 uppercase tracking-widest">IOB</div>
          <div className="text-lg font-bold text-blue-400 mt-0.5">{iob.toFixed(1)} u</div>
        </div>
        <div className="flex-1 bg-surface-base rounded-xl p-3">
          <div className="text-[9px] text-gray-600 uppercase tracking-widest">COB</div>
          <div className="text-lg font-bold text-amber-400 mt-0.5">{cob} g</div>
        </div>
        <div className="flex-1 bg-surface-base rounded-xl p-3">
          <div className="text-[9px] text-gray-600 uppercase tracking-widest">Basal</div>
          <div className={`text-lg font-bold mt-0.5 ${isTempBasal ? 'text-orange-400' : 'text-purple-400'}`}>
            {basalRate} u/h
          </div>
          {isTempBasal && <div className="text-[9px] text-orange-400">temp</div>}
        </div>
      </div>

      {/* Stacked area chart */}
      <div style={{ height: 80 }}>
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ top: 4, right: 0, left: -30, bottom: 0 }}>
            <defs>
              <linearGradient id="cobGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#F59E0B" stopOpacity={0.4} />
                <stop offset="95%" stopColor="#F59E0B" stopOpacity={0.04} />
              </linearGradient>
              <linearGradient id="iobGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#60A5FA" stopOpacity={0.4} />
                <stop offset="95%" stopColor="#60A5FA" stopOpacity={0.04} />
              </linearGradient>
            </defs>
            <XAxis dataKey="time" tickFormatter={(v) => format(parseISO(v), 'HH:mm')} tick={{ fill: '#374151', fontSize: 9 }} axisLine={false} tickLine={false} />
            <YAxis tick={false} axisLine={false} />
            <ReferenceLine y={basalRate * 0.5} stroke="#A78BFA" strokeDasharray="4 3" strokeOpacity={0.5} />
            <Area type="monotone" dataKey="cob" stroke="#F59E0B" strokeWidth={1.5} fill="url(#cobGrad)" />
            <Area type="monotone" dataKey="iob" stroke="#60A5FA" strokeWidth={1.5} fill="url(#iobGrad)" />
          </AreaChart>
        </ResponsiveContainer>
      </div>

      {/* Legend */}
      <div className="flex gap-4 mt-2">
        <div className="flex items-center gap-1.5 text-[10px] text-gray-500">
          <div className="w-3 h-1 rounded bg-blue-400" />IOB decay
        </div>
        <div className="flex items-center gap-1.5 text-[10px] text-gray-500">
          <div className="w-3 h-1 rounded bg-amber-400" />COB absorption
        </div>
        <div className="flex items-center gap-1.5 text-[10px] text-gray-500">
          <div className="w-3 h-0.5 border-t border-dashed border-purple-400" />Basal {basalRate} u/h
        </div>
      </div>
    </div>
  )
}
```

- [ ] **Step 4: Run test to verify it passes**

```bash
npx vitest run tests/components/IBCChart.test.tsx
```

Expected: PASS (3 tests)

---

## Task 11: Live Page — Sync Button (TDD)

**Files:**
- Create: `frontend/tests/components/SyncButton.test.tsx`
- Create: `frontend/src/features/live/SyncButton.tsx`

- [ ] **Step 1: Write failing test**

```tsx
// tests/components/SyncButton.test.tsx
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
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

const recentSync = new Date(Date.now() - 3 * 60_000).toISOString()  // 3 min ago

test('renders sync button', () => {
  render(<SyncButton lastSync={recentSync} />, { wrapper })
  expect(screen.getByRole('button')).toBeInTheDocument()
})

test('shows last sync time', () => {
  render(<SyncButton lastSync={recentSync} />, { wrapper })
  expect(screen.getByText(/min ago/i)).toBeInTheDocument()
})
```

- [ ] **Step 2: Run test to verify it fails**

```bash
npx vitest run tests/components/SyncButton.test.tsx
```

- [ ] **Step 3: Implement `src/features/live/SyncButton.tsx`**

```tsx
import { useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { useSyncNightscout } from '@/hooks/useSyncNightscout'
import { formatDistanceToNow, parseISO } from 'date-fns'
import Toast from '@/shared/Toast'

interface Props {
  lastSync: string | null
}

export default function SyncButton({ lastSync }: Props) {
  const { mutate, isPending } = useSyncNightscout()
  const [toast, setToast] = useState<{ message: string; type: 'success' | 'error' } | null>(null)

  const handleSync = () => {
    mutate(undefined, {
      onSuccess: () => setToast({ message: 'Synced successfully', type: 'success' }),
      onError: () => setToast({ message: 'Sync failed — check connection', type: 'error' }),
    })
  }

  const lastSyncLabel = lastSync
    ? formatDistanceToNow(parseISO(lastSync), { addSuffix: true })
    : 'never'

  return (
    <div className="flex items-center gap-2">
      <span className="text-xs text-gray-500">{lastSyncLabel}</span>
      <button
        onClick={handleSync}
        disabled={isPending}
        className="p-1.5 rounded-lg hover:bg-surface-hover transition-colors disabled:opacity-50"
        title="Sync Now"
      >
        <RefreshCw size={16} className={`text-gray-400 ${isPending ? 'animate-spin' : ''}`} />
      </button>
      {toast && <Toast {...toast} onClose={() => setToast(null)} />}
    </div>
  )
}
```

- [ ] **Step 4: Run test to verify it passes**

```bash
npx vitest run tests/components/SyncButton.test.tsx
```

Expected: PASS (2 tests)

---

## Task 12: Assemble LivePage + E2E Verification

**Files:**
- Create: `frontend/src/pages/LivePage.tsx`
- Create: `frontend/src/hooks/useGlucoseHistory.ts`
- Create: `frontend/tests/hooks/useGlucoseHistory.test.ts`
- Modify: `frontend/tests/mocks/handlers.ts` (add glucose history handler)
- Modify: `frontend/src/hooks/useLiveStatus.ts` (add glowZone side-effect)

- [ ] **Step 1: Update `useLiveStatus.ts` to write glowZone to Zustand on each poll**

```typescript
import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import client from '@/api/client'
import type { LiveStatus } from '@/types/live'
import { glucoseToGlowZone } from '@/types/live'
import { useAppStore } from '@/store'

export function useLiveStatus() {
  const setGlowZone = useAppStore((s) => s.setGlowZone)

  const query = useQuery<LiveStatus>({
    queryKey: ['live', 'status'],
    queryFn: () => client.get('/live/status').then((r) => r.data),
    staleTime: 5_000,
    refetchInterval: 5_000,
  })

  useEffect(() => {
    if (query.data) {
      setGlowZone(glucoseToGlowZone(query.data.glucose_mg_dl))
    }
  }, [query.data, setGlowZone])

  return query
}
```

- [ ] **Step 2: Add glucose history handler to msw**

Add to `tests/mocks/handlers.ts`:
```typescript
  http.get('/api/v1/glucose/history', () =>
    HttpResponse.json([
      { timestamp: '2026-03-21T09:55:00', glucose_mg_dl: 138 },
      { timestamp: '2026-03-21T10:00:00', glucose_mg_dl: 142 },
    ])
  ),
```

- [ ] **Step 2a: Write failing test for `useGlucoseHistory`**

```typescript
// tests/hooks/useGlucoseHistory.test.ts
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { setupServer } from 'msw/node'
import { handlers } from '../mocks/handlers'
import { useGlucoseHistory } from '@/hooks/useGlucoseHistory'
import React from 'react'

const server = setupServer(...handlers)
beforeAll(() => server.listen())
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

function wrapper({ children }: { children: React.ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return React.createElement(QueryClientProvider, { client: qc }, children)
}

test('useGlucoseHistory returns reading array from API', async () => {
  const { result } = renderHook(() => useGlucoseHistory(3), { wrapper })
  await waitFor(() => { return result.current.isSuccess })
  expect(result.current.data?.length).toBe(2)
})
```

- [ ] **Step 2b: Run test to verify it fails**

```bash
npx vitest run tests/hooks/useGlucoseHistory.test.ts
```

Expected: FAIL — `Cannot find module '@/hooks/useGlucoseHistory'`

- [ ] **Step 2c: Implement `src/hooks/useGlucoseHistory.ts`**

```typescript
import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { GlucoseReading } from '@/types/glucose'

export function useGlucoseHistory(hours: number = 3) {
  return useQuery<GlucoseReading[]>({
    queryKey: ['glucose', 'history', hours],
    queryFn: () => client.get('/glucose/history', { params: { hours } }).then((r) => r.data),
    staleTime: 3_600_000,
  })
}
```

- [ ] **Step 2d: Run test to verify it passes**

```bash
npx vitest run tests/hooks/useGlucoseHistory.test.ts
```

Expected: PASS

- [ ] **Step 3: Implement `src/pages/LivePage.tsx`**

```tsx
import { useGlucoseHistory } from '@/hooks/useGlucoseHistory'
import { useLiveStatus } from '@/hooks/useLiveStatus'
import { useIOBCurve } from '@/hooks/useIOBCurve'
import { useCurrentGlucose } from '@/hooks/useCurrentGlucose'
import { useSyncStatus } from '@/hooks/useSyncStatus'
import AmbientGlow from '@/features/live/AmbientGlow'
import GlucoseHero from '@/features/live/GlucoseHero'
import GlucoseTrace from '@/features/live/GlucoseTrace'
import IBCChart from '@/features/live/IBCChart'
import SyncButton from '@/features/live/SyncButton'
import SkeletonCard from '@/shared/SkeletonCard'

export default function LivePage() {
  const { data: live, isLoading: liveLoading } = useLiveStatus()
  const { data: current } = useCurrentGlucose()
  const { data: iobCurve = [] } = useIOBCurve()
  const { data: syncStatus } = useSyncStatus()
  const { data: history = [] } = useGlucoseHistory(3)

  return (
    <div className="relative min-h-screen">
      <AmbientGlow />

      {/* Header */}
      <div className="relative z-10 flex items-center justify-between px-5 pt-4">
        <h1 className="text-sm font-bold tracking-widest text-gray-500 uppercase">Live</h1>
        <SyncButton lastSync={syncStatus?.nightscout?.last_sync ?? null} />
      </div>

      {/* Glucose hero */}
      <div className="relative z-10">
        {liveLoading ? (
          <SkeletonCard className="mx-4 mt-2" />
        ) : live ? (
          <GlucoseHero
            glucose={live.glucose_mg_dl}
            trend={live.trend}
            roc={live.roc_mg_dl_per_min}
            ageMin={current?.age_min ?? 0}
          />
        ) : null}
      </div>

      {/* Glucose trace */}
      <div className="relative z-10 mx-4 mb-4 bg-surface-card rounded-2xl border border-surface-border py-3">
        <GlucoseTrace data={history} height={160} />
      </div>

      {/* IOB/COB/Basal chart */}
      <div className="relative z-10 mx-4 mb-4">
        {live && (
          <IBCChart
            iob={live.iob_units}
            cob={live.cob_grams}
            basalRate={live.basal_rate_u_hr}
            isTempBasal={live.is_temp_basal}
            iobCurve={iobCurve}
          />
        )}
      </div>
    </div>
  )
}
```

- [ ] **Step 4: Start the backend, then the frontend dev server**

```bash
# Terminal 1 — backend
cd c:/Dev/GlucoScope-Insights
.venv/Scripts/python.exe -m uvicorn src.api.main:app --reload --port 8000

# Terminal 2 — frontend
cd frontend
npm run dev
```

- [ ] **Step 5: Verify the Live page end-to-end**

Open `http://localhost:5173/`. Verify:
- [ ] Current glucose number appears (should match Nightscout data)
- [ ] Trend arrow and RoC show
- [ ] Ambient glow background is visible behind the content
- [ ] 3-hour glucose trace renders with zone bands
- [ ] IOB/COB/Basal stacked area chart renders
- [ ] Sync button is visible; clicking it spins and then shows a toast
- [ ] Narrowing the browser window to < 768px switches from sidebar to bottom tabs

---

## Task 13: Run Full Test Suite + Commit

- [ ] **Step 1: Run all tests**

```bash
npx vitest run
```

Expected: All tests pass. Note any failures and fix before committing.

- [ ] **Step 2: TypeScript check**

```bash
npx tsc --noEmit
```

Expected: No errors.

- [ ] **Step 3: Commit**

```bash
cd c:/Dev/GlucoScope-Insights
git add frontend/
git commit -m "feat(frontend): live dashboard — scaffold, data layer, layout, glucose hero, trace, IBC chart, ambient glow, sync button"
```

---

## Verification Checklist

After completing all tasks, the following must all be true:

- [x] `npx vitest run` — 14/14 tests pass across 7 files
- [x] `npx tsc --noEmit` — zero TypeScript errors
- [ ] Live page at `http://localhost:5173/` shows real glucose data from the backend (needs end-to-end run)
- [ ] Ambient glow shifts color when glucose zone changes
- [ ] Responsive layout: sidebar on desktop (`>= 768px`), bottom tabs on mobile
- [ ] Center camera FAB is visible in the mobile bottom nav
- [ ] Sync button triggers `POST /api/v1/sync/nightscout` and shows a toast
- [ ] IOB/COB/Basal area chart renders with all three series

---

## What's Next — Plan 2

Once this plan is complete and committed, Plan 2 covers:
1. History page with D3 time-travel scrubber + context panel
2. Metrics page: 5 sub-tabs (Summary, AGP with D3, Trends, Variability, Risk)
3. Metric info bottom sheets (formula + citation)
4. Insights page: swipeable insight cards feed
5. Meals page: camera capture + carb editor scaffold
6. Settings page: sync status + coverage report
7. PWA: Vite PWA plugin, manifest, offline banner, icons
