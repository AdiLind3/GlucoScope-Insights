export interface SyncSourceStatus {
  last_sync: string | null
  rows_synced: number | null
}

export interface SyncStatus {
  nightscout: SyncSourceStatus
  tandem: SyncSourceStatus
}
