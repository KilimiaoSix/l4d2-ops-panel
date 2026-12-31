/** Shapes of the panel's JSON API (see panel/l4d2panel/api). */
export interface SysInfo { load?: string; mem_used_mb?: number; mem_total_mb?: number; uptime_h?: number }

export interface Features {
  server_control?: boolean; docker?: boolean
  lgsm: boolean; workshop: boolean; workshop_search: boolean; console_log: boolean; perf: boolean
  sourcemod: boolean; whitelist: boolean; preset: boolean; points: boolean
}

export interface CustomPreset { count: number; spawn_min: number; spawn_max: number }

export interface Status {
  join: { address: string; command: string; port: number; engine_port: number; error: string; public_access: 'unverified' }
  boot: string; config_revision: string; onboarding_complete: boolean; game_installed: boolean
  online: boolean
  name?: string; map?: string; players?: number; max?: number; bots?: number
  srcds: boolean; degraded?: boolean
  backend?: 'lgsm' | 'docker'; server_error?: string
  sys: SysInfo
  action: { running: string | null; last: string }
  account: { user: string; role: string } | null
  features: Features
  title: string; display_host: string
  perf: { t: string; fps: string; out_kb: number } | null
  preset: string; whitelist: boolean | null; difficulty: string; ff: number | null; burn: number | null
  preset_limit: number | null; preset_custom: CustomPreset | null
}

export interface Player { userid: string; name: string; steamid: string; time: string; ping: string; loss: string; state: string }

export interface Addon { name: string; size_mb: number; maps: string[]; mission: string; protected: boolean }

export interface Job {
  state: 'running' | 'done' | 'error'; msg: string
  files?: string[]; name?: string; title?: string; done?: number; total?: number; speed?: number; cancel?: boolean
  token?: string; size_mb?: number
}

/** Docker installation is a background job; container creation does not imply RCON readiness. */
export interface InstallJob extends Job { logs?: string[] }
export interface InstallDefaults {
  game_port: number
  tick: 30 | 60 | 100 | 128
  vac: boolean
  mirror_url: string
}
export interface InstallOverview {
  available: boolean
  reason: string
  installed: boolean
  compose_file: string
  game_dir: string
  job: InstallJob | null
  defaults: InstallDefaults
}
export type InstallRequest = InstallDefaults

export interface AddonsResponse { addons: Addon[]; jobs: Record<string, Job>; zips: Record<string, Job> }

/** /api/upload: every valid VPK installed (from a .vpk or the vpks inside a .zip), invalid entries with reasons. */
export interface UploadResult { ok: true; installed: Addon[]; skipped: { name: string; reason: string }[]; out: string }

export interface WorkshopItem {
  id: string; title: string; size_mb: number; subs: number; updated: number; preview: string; tags: string[]; score: number; desc: string
}
export interface WorkshopSearch { items: WorkshopItem[]; total: number; page: number }

export interface PluginsResponse { enabled: { file: string; protected: boolean }[]; disabled: { file: string }[]; raw: string }

export interface PluginPack {
  id: string; name: string; summary: string; version: string; visible: boolean; required: boolean; default: boolean
  requires: string[]; conflicts: string[]; provides: string[]; available: boolean; installed: boolean
  state: 'not_installed' | 'restart_required' | 'active' | 'unknown' | 'incomplete'
  runtime: 'active' | 'missing' | 'unknown'
}
export interface PluginPackStatus {
  schema: 1; packs: PluginPack[]; profiles: Record<string, string[]>; game_installed: boolean
  pending: { id: string; phase: string; errors: string[] } | null; job: Job | null
}

export interface PluginConfigFile { name: string; source: 'header' | 'filename' }
export interface PluginParameter {
  name: string; value: string; default: string | null; min: string | null; max: string | null
  description: string; type: 'number' | 'text'; editable: boolean; reason: string | null
}
export interface PluginConfigDocument {
  plugin: string; file: string; revision: string; encoding: string
  parameters: PluginParameter[]; warnings: string[]; backups: { id: string; created: number }[]
}
export interface PluginRuntimeValue { name: string; value: string | null; error: string | null }
export interface PluginApplyResult extends PluginRuntimeValue {
  requested: string; status: 'applied' | 'adjusted' | 'error'
}
export type PluginConfigMode = 'save' | 'apply' | 'save_apply'
export interface PluginConfigResult {
  saved: boolean; backup_id: string | null; document: PluginConfigDocument; applied: PluginApplyResult[]
}

export interface Me { username: string; role: string; steamid: string | null; flags: string; created: number; last_login: number | null }

export interface Account {
  id: number; username: string; role: string; steamid: string | null; flags: string | null; note: string | null
  created: number; last_login: number | null
}

export interface PerfRow { t: string; humans: number; cpu: number; out_kb: number; fps: number }

export interface Out { out: string }

export type PanelValue = string | number | boolean
export interface PanelField {
  value?: PanelValue; set?: boolean; effect: 'live' | 'restart'; editable: boolean; locked_reason: string
}
export interface PanelConfiguration {
  fields: Record<string, PanelField>; revision: string; applied_revision: string; config_path: string
  supervised: boolean; boot: string; restart_pending: boolean
}
export interface PanelConfigResult {
  saved: boolean; revision: string; changed: string[]; restart_scheduled: boolean; boot: string; backup: string | null
  next_listener: { bind: string; port: number; tls: boolean }
}
export type SetupStep = 'panel' | 'game' | 'packs' | 'settings' | 'join'
export interface Onboarding {
  complete: boolean; step: SetupStep; draft: Record<string, unknown>
  checks: Record<SetupStep, { ready: boolean; reason: string }>; missing: SetupStep[]; public_access: 'unverified'
}

export interface BasicValues {
  revision: string; server_name: string; ascii_fallback: string; hostname_file: boolean
  password_set: boolean; region: number; coop_players: number; game_mode: string; pending: boolean
}
export interface BasicOverview {
  game_installed: boolean; config_error: string; multiplayer_available: boolean; engine_capacity: number
  fields: BasicValues | null; restart_required: boolean; display_host: string; game_port: number
}
export interface BasicFieldResult {
  saved?: boolean; state: 'saved' | 'applied' | 'verified' | 'unverified' | 'error' | 'restart_required'
  message?: string; value?: string | null; actual?: string | null; values?: Record<string, string | null>
}
export interface BasicResult {
  revision: string; changed: boolean; saved: boolean; restart_required: boolean
  fields: Record<string, BasicFieldResult>
}
