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
  http.get('/api/v1/glucose/history', () =>
    HttpResponse.json([
      { timestamp: '2026-03-21T09:55:00', glucose_mg_dl: 138 },
      { timestamp: '2026-03-21T10:00:00', glucose_mg_dl: 142 },
    ])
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
