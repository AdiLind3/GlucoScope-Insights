# GlucoVision Frontend Design Spec
**Date**: 2026-03-21
**Status**: Approved
**Phase**: 4 (Live Dashboard + PWA) — Architecture covers all phases

---

## Context

GlucoVision has completed Phase 1 (data ingestion) and Phase 2 (analytics engine). All backend APIs are live and returning real data from Nightscout. The next major milestone is a production-grade frontend that replaces Nightscout as the primary monitoring interface for T1D users.

The goal is a React PWA that is more intuitive than Nightscout, works offline-first, and includes clinical-grade visualizations with "wow" effects that make glucose data feel alive and actionable rather than raw and overwhelming.

---

## Decisions Summary

| Decision | Choice | Rationale |
|---|---|---|
| Theme | Pure dark + adaptive ambient glow | OLED-friendly; background color signals glucose zone |
| Navigation | Bottom tabs (mobile) + sidebar (desktop) | Native feel on each platform; breakpoint at 768px |
| Graph style | Clinical zone chart | Colored bands per zone; familiar to Nightscout users |
| Camera access | Center FAB in tab bar + swipe-left gesture | Two entry points maximize meal logging adoption |
| Metrics nav | Sub-tabs inside Metrics page (5 sub-routes) | Mirrors Nightscout/Tidepool report structure |
| IOB/COB display | Stacked area chart (IOB decay + COB absorption + basal) | No arbitrary max value; shows clinical interplay |
| Wow effects | All 4 (ambient glow, IOB/COB chart, insight cards, time-travel scrubber) | MVP demos approved |
| Chart library | Recharts (standard) + D3.js v7 (AGP + scrubber) | Right tool per chart type |
| State | TanStack Query v5 (server) + Zustand (UI) | TTLs match backend Redis; no prop drilling |
| PWA | Vite PWA plugin (Workbox) | Zero manual service worker code |

---

## Section 1: Tech Stack

| Layer | Library | Version |
|---|---|---|
| Framework | React + TypeScript | 18.x |
| Build | Vite | 5.x |
| Styling | Tailwind CSS + shadcn/ui | 3.x |
| Charts (standard) | Recharts | 2.x |
| Charts (custom) | D3.js | 7.x |
| Server state | TanStack Query | 5.x |
| UI state | Zustand | 4.x |
| Animations | Framer Motion | 11.x |
| Routing | React Router | 6.x |
| PWA | Vite PWA plugin (Workbox) | latest |
| HTTP | Axios | 1.x |
| Testing | Vitest + React Testing Library | latest |

---

## Section 2: Pages & Routing

### Routes

| Route | Page | Nav label | Available now |
|---|---|---|---|
| `/` | Live Dashboard | Live | Yes |
| `/history` | History + Time-Travel | History | Yes |
| `/metrics` | Metrics (sub-tabs) | Metrics | Yes |
| `/metrics/summary` | Key metric cards | — | Yes |
| `/metrics/agp` | 14-day AGP report | — | Yes |
| `/metrics/trends` | Time-of-day patterns | — | Yes |
| `/metrics/variability` | MAGE, MODD, CONGA, CV | — | Yes |
| `/metrics/risk` | GRI, LBGI, HBGI, ADRR | — | Yes |
| `/insights` | Insight Cards Feed | Insights | Yes |
| `/meals` | Meal Logger | (FAB) | Scaffolded; camera in Phase 4 |
| `/settings` | Settings & Sync | (gear icon) | Yes |

### Responsive Navigation

- **Mobile (`< 768px`)**: Bottom tab bar with 5 slots. Center slot is a raised glowing camera FAB (Log Meal). Tabs: Live, History, [camera], Metrics, Insights. Settings reachable via gear icon in top header.
- **Desktop (`>= 768px`)**: Persistent left sidebar (240px wide) showing all 6 routes with icons and labels.
- **Swipe gesture**: On the Live screen, swiping left reveals the Meal Logger as a full-screen Framer Motion overlay. Dot indicators show current position.
- **`useLayout()` hook**: Single hook provides `isMobile: boolean` via context — no component reads `window.innerWidth` directly.
- **Lazy loading**: Every page is a `React.lazy()` chunk. D3 AGP code only loads when user navigates to `/metrics/agp`.

---

## Section 3: Data Layer

### TanStack Query Hooks

All hooks live in `frontend/src/hooks/`. Components never call Axios directly.

| Hook | Endpoint | staleTime | refetchInterval |
|---|---|---|---|
| `useLiveStatus()` | `GET /live/status` | 5s | 5s |
| `useIOBCurve()` | `GET /live/iob-curve` | 5s | 5s |
| `useGlucoseHistory(hours)` | `GET /glucose/history` | 1h | off |
| `useDailyStats(date)` | `GET /glucose/daily-stats` | 24h | off |
| `useMetricsSummary(days)` | `GET /metrics/summary` | 1h | off |
| `useAGP(days)` | `GET /metrics/agp` | 24h | off |
| `usePatterns(days)` | `GET /metrics/patterns` | 24h | off |
| `useDailyTotals(days)` | `GET /metrics/daily-totals` | 24h | off |
| `useSyncStatus()` | `GET /sync/status` | 60s | off |
| `useSyncNightscout()` | `POST /sync/nightscout` | mutation | — |

`useSyncNightscout()` on success invalidates all TanStack Query caches (`live:*`, `metrics:*`, `history:*`), triggering background refetches across the app.

### Zustand Store (`src/store.ts`)

```typescript
interface AppStore {
  selectedDays: 7 | 14 | 30 | 90;        // shared time range picker, persisted to localStorage
  glowZone: 'in-range' | 'high' | 'very-high' | 'low' | 'very-low'; // drives AmbientGlow
  scrubberPosition: Date | null;          // time-travel scrubber
  isOffline: boolean;                     // from navigator.onLine + service worker
}
```

`glowZone` is derived from `useLiveStatus()` on every 5s poll and written to Zustand. `AmbientGlow.tsx` reads it and animates with Framer Motion — no prop drilling anywhere.

### WebSocket Prep

`useLiveStatus()` is an abstraction over polling. When the backend adds WebSocket support in Phase 4, only the hook internals change — zero component changes needed.

---

## Section 4: Component Architecture

```
frontend/src/
├── pages/
│   ├── LivePage.tsx
│   ├── HistoryPage.tsx
│   ├── MetricsPage.tsx          ← sub-tab router + shared time range picker
│   ├── metrics/
│   │   ├── SummaryTab.tsx
│   │   ├── AGPTab.tsx
│   │   ├── TrendsTab.tsx
│   │   ├── VariabilityTab.tsx
│   │   └── RiskTab.tsx
│   ├── InsightsPage.tsx
│   ├── MealLoggerPage.tsx
│   └── SettingsPage.tsx
├── features/
│   ├── live/
│   │   ├── AmbientGlow.tsx        ← fixed full-screen layer, reads glowZone from Zustand
│   │   ├── GlucoseHero.tsx        ← large BG number, trend arrow, RoC
│   │   ├── GlucoseTrace.tsx       ← Recharts line chart, zone bands, bolus/meal markers
│   │   ├── IBCChart.tsx           ← IOB decay + COB absorption + basal stacked area
│   │   └── SyncButton.tsx         ← POST /sync/nightscout, shows last sync timestamp
│   ├── history/
│   │   ├── HistoryChart.tsx       ← Recharts + bolus/meal/basal markers
│   │   └── ScrubberOverlay.tsx    ← D3 brush overlay + context panel
│   ├── metrics/
│   │   ├── MetricCard.tsx         ← value, trend arrow, info button
│   │   ├── MetricInfoSheet.tsx    ← formula, clinical range, source citation
│   │   ├── TIRStackBar.tsx        ← Recharts stacked bar (5 zones)
│   │   ├── AGPChart.tsx           ← D3 percentile bands (p10/p25/p50/p75/p90)
│   │   ├── VariabilityChart.tsx   ← Recharts line over 30 days
│   │   └── RiskGauge.tsx          ← Recharts RadialBar for GRI/LBGI/HBGI
│   ├── insights/
│   │   ├── InsightCard.tsx        ← Framer Motion drag, swipe-to-dismiss
│   │   └── InsightsFeed.tsx       ← stacked card deck, sourced from /metrics/patterns
│   └── meals/
│       ├── CameraCapture.tsx      ← navigator.mediaDevices + canvas preview
│       └── CarbEditor.tsx         ← detected foods list, editable quantities
└── shared/
    ├── Layout.tsx                 ← switches between sidebar and bottom-tabs layout
    ├── BottomNav.tsx              ← 5 tabs + center camera FAB (raised, glowing)
    ├── Sidebar.tsx                ← desktop persistent nav
    ├── TimeRangePicker.tsx        ← 7d/14d/30d/90d pill selector
    ├── SkeletonCard.tsx           ← loading placeholder
    ├── Toast.tsx                  ← success/error notifications
    └── BottomSheet.tsx            ← mobile modal (metric info, meal details)
```

Pages compose feature blocks and own no business logic. Feature components receive data only through hooks.

---

## Section 5: The 4 Wow Effects

### 1. Ambient Glow Background

`AmbientGlow.tsx` sits as a fixed full-screen layer behind all content on the Live page. Reads `glowZone` from Zustand, animates between 5 gradient states with Framer Motion:

| Zone | Gradient color | Opacity | Pulse speed |
|---|---|---|---|
| in-range | #059669 (emerald) | 15% | 4s slow |
| high | #F59E0B (amber) | 18% | 2.5s medium |
| very-high | #EA580C (orange) | 20% | 2s medium |
| low | #DC2626 (red) | 20% | 1.5s fast |
| very-low | #991B1B (dark red) | 25% | 1s rapid |

Zone changes trigger a 600ms cross-fade. Pulse speed increases as glucose moves further out of range.

### 2. IOB / COB / Basal Stacked Area Chart

`IBCChart.tsx` renders three overlaid curves on a shared 3-hour forward-looking time axis:
- **IOB decay** (blue area): exponential decay from `/live/iob-curve` data
- **COB absorption** (amber area): triangular absorption model
- **Basal rate** (purple dashed line): flat or stepped for temp basals

Clinically meaningful: users can see if COB will outlast IOB (predicting a late high) or if IOB exceeds COB (predicting a late low). No arbitrary max value required.

Stat chips above the chart show current IOB, COB, and basal values with estimated time-to-zero.

### 3. Insight Cards Feed

`InsightsFeed.tsx` renders pattern detections from `GET /metrics/patterns` as a stacked deck of draggable cards. Each `InsightCard.tsx` uses Framer Motion `drag="x"`:
- Swipe right: dismiss (stored in localStorage, not re-shown for 24h)
- Swipe left: "remind me later" (re-surfaces after 24h)
- Tap: expands to full bottom sheet with evidence data and suggested action

Cards stack with Y-offset and scale so users can see more cards behind.

### 4. Time-Travel Scrubber

`ScrubberOverlay.tsx` places a D3 brush overlay on the History chart. Dragging the scrubber:
- Moves a vertical crosshair across the chart
- Writes `scrubberPosition` to Zustand
- Shows a context panel below the glucose value with:
  - Glucose at that timestamp
  - IOB at that timestamp (see reconstruction method below)
  - COB at that timestamp (see reconstruction method below)
  - Basal rate (scheduled or temp) at that time
  - Nearby bolus and meal events within a 10-minute window (highlighted dots)

**IOB/COB historical reconstruction**: The client reconstructs historical IOB and COB using the same oref0 exponential decay parameters the backend uses in `src/services/iob_cob.py`:
- IOB: exponential decay with DIA = 4h, peak at 75 min (`calculate_iob()` logic in TypeScript)
- COB: triangular absorption over 3h for standard carbs

The bolus and meal events needed for this are already in memory from `GET /glucose/history` (which includes bolus_events). No additional API calls are made during scrubbing — all reconstruction is pure client-side math using the cached event history.

---

## Section 6: PWA

Built with **Vite PWA plugin** (Workbox). Zero manual service worker code.

### manifest.json

```json
{
  "name": "GlucoVision",
  "short_name": "GlucoVision",
  "display": "standalone",
  "orientation": "portrait-primary",
  "background_color": "#0A0A0F",
  "theme_color": "#059669",
  "shortcuts": [
    { "name": "Live View", "url": "/" },
    { "name": "Log Meal", "url": "/meals" },
    { "name": "Metrics", "url": "/metrics" }
  ],
  "share_target": {
    "action": "/meals",
    "method": "POST",
    "enctype": "multipart/form-data",
    "params": { "files": [{ "name": "photo", "accept": ["image/*"] }] }
  }
}
```

### Caching Strategy

| Asset | Strategy | Behavior |
|---|---|---|
| JS / CSS / fonts | Cache-first (precached at install) | Instant load, works fully offline |
| `GET /api/*` | Network-first, 30s timeout, cache fallback | Shows stale data if offline rather than blank |
| `POST /api/*` | Network-only | Never cache mutations |
| Images | Cache-first, 7-day max-age | Meal photos persist |

### Offline UX

When offline: service worker returns last cached API responses. Subtle banner: "Offline — showing last sync from X min ago." Sync button is disabled. Glucose trace and all metrics remain visible.

### Push Notifications (Phase 4 — separate spec)

Push notification infrastructure (VAPID keys, `POST /notifications/subscribe` backend endpoint, `PushManager.subscribe()` frontend flow, Settings UI toggle) is deferred to a dedicated Phase 4 spec. The service worker scaffolded here will be ready to register a push handler once that spec is implemented. No push notification code is planned in this frontend build.

---

## Section 7: Folder Structure

```
frontend/
├── index.html
├── vite.config.ts
├── tailwind.config.ts
├── tsconfig.json
├── public/
│   ├── manifest.json
│   ├── icons/                    ← PWA icons (192px, 512px)
│   └── sw.js                     ← auto-generated by Vite PWA plugin
└── src/
    ├── main.tsx                  ← React root, TanStack Query provider
    ├── router.tsx                ← React Router v6 + lazy page imports
    ├── store.ts                  ← Zustand store
    ├── api/
    │   └── client.ts             ← Axios instance (baseURL, interceptors)
    ├── hooks/                    ← TanStack Query hooks (one per domain)
    ├── types/                    ← TypeScript interfaces (glucose, metrics, live, sync)
    ├── pages/                    ← Page components (compose features, no logic)
    ├── features/                 ← Domain feature components
    └── shared/                   ← Layout, nav, reusable UI
```

---

## Build Sequence

Recommended order to build the frontend incrementally:

1. **Scaffold**: Vite + React + TypeScript + Tailwind + shadcn/ui + routing
2. **API layer**: Axios client, all TanStack Query hooks, TypeScript types
3. **Layout**: `Layout.tsx`, `BottomNav.tsx`, `Sidebar.tsx`, `useLayout()` hook
4. **Live page**: `GlucoseHero`, `GlucoseTrace`, `IBCChart`, `SyncButton`, `AmbientGlow`
5. **History page**: `HistoryChart`, `ScrubberOverlay` (D3)
6. **Metrics page**: Sub-tab routing, `MetricCard`, `TIRStackBar`, `AGPChart` (D3), all metric tabs
7. **Insights page**: `InsightCard`, `InsightsFeed`
8. **Meals scaffold**: Camera UI shell (full carb AI in Phase 4)
9. **Settings page**: Sync status, coverage report
10. **PWA**: Vite PWA plugin, manifest, offline banner, icons
11. **Polish**: Framer Motion transitions, skeleton loaders, toast notifications

---

## Verification

After scaffold + Live page:
```bash
cd frontend
npm run dev
# Open http://localhost:5173
# Verify: BG number updates every 5s, ambient glow responds to zone, sync button triggers POST
```

After Metrics page:
```bash
# Navigate to /metrics/agp
# Verify: 14-day AGP renders with 5 percentile curves, time range picker changes data
```

Full PWA check:
```bash
npm run build && npm run preview
# Open Chrome DevTools > Lighthouse > PWA audit — target 100 score
# Enable offline in DevTools Network > verify offline banner appears, data still visible
```
