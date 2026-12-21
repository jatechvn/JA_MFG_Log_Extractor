export interface AuthState {
  authenticated: boolean;
  role: 'admin' | 'viewer';
  username: string;
}

export interface MesStatus {
  logged_in: boolean;
  account: string;
  username: string;
  login_method: 'SSO' | 'CLOUDMES' | 'BROWSER' | string;
  cope_code: string;
  remember_password: boolean;
  auto_login: boolean;
  has_saved_password: boolean;
  last_verified_at: string;
  can_manage: boolean;
}

export interface MesResolveItem {
  sn: string;
  canonical_sn: string;
  ok: boolean;
  test_host: string;
  ip: string;
  process_code: string;
  test_result: string;
  test_end_date: string;
  product_no: string;
  zip_file_name: string;
  source: string;
  fallback_note: string;
  matched_criteria?: string;
  latest_other_note?: string;
  error: string;
}

export interface MesErrorItem {
  sn: string;
  row_ids: string[];
  error: string;
  test_host?: string;
  process_code?: string;
  test_result?: string;
}

export interface MesResolveResponse {
  items: MesResolveItem[];
  ok_count: number;
  error_count: number;
  applied_stages: string[];
  applied_status: string;
}

export interface HealthInfo {
  ok: boolean;
  app: string;
  version: string;
  lan_mode: boolean;
  public_lan: boolean;
  client_is_local: boolean;
  lan_urls: string[];
  authenticated: boolean;
  role: 'admin' | 'viewer';
  username: string;
  reports_dir: string;
  downloads_dir: string;
}

export type StationSlot = [number, string] | null;

export interface StationLine {
  name: string;
  code?: string;
  line_group?: string;
  map_group?: 'ctp' | 'bft';
  waiting?: boolean;
  standalone?: boolean;
  baseline_octet?: number;
  active_Summary: string;
  row_labels?: string[];
  absent_notes?: Record<string, string>;
  rows: Array<[StationSlot, StationSlot]>;
}

export interface StationsPayload {
  ip_prefix: string;
  octet3: string;
  total_stations: number;
  active_stations: number;
  lines: StationLine[];
  bft_total_stations?: number;
  bft_active_stations?: number;
  bft_lines?: StationLine[];
}

export interface CatalogItem {
  pn: string;
  aliases: string[];
  unit_type: string;
  family: string;
  reports: string[];
  description: string;
}

export interface RemoteLogEntryDTO {
  name: string;
  remote_path: string;
  mtime_epoch: number;
  entry_type: 'dir' | 'file';
  test_result: string;
  stage: string;
  start_time_epoch: number | null;
  start_time_str: string;
  end_time_str: string;
  mtime_str: string;
}

export interface RemoteSearchItem {
  sn: string;
  found_in_path: string;
  entries: RemoteLogEntryDTO[];
  all_time_entries: RemoteLogEntryDTO[];
  hidden_count: number;
  used_fallback: boolean;
  fallback_reason: string;
}

export interface RemoteTargetRow {
  id: string;
  ip: string;
  sn: string;
}

export interface RemoteHostSearchBlock {
  host: string;
  port: number;
  row_ids: string[];
  remote_os: string;
  used_bridge: boolean;
  station: { line: string; octet: number; full_ip: string } | null;
  mes_info?: Record<string, MesResolveItem>;
  error: string;
  items: RemoteSearchItem[];
}

export interface RemoteBatchSearchResponse {
  total_hosts: number;
  ok_hosts: number;
  failed_hosts: number;
  applied_stages: string[];
  applied_status: string;
  recent_limit?: number;
  hosts: RemoteHostSearchBlock[];
  mes_errors?: MesErrorItem[];
}

export interface RemoteSearchResponse {
  host: string;
  port: number;
  remote_os: string;
  used_bridge: boolean;
  station: { line: string; octet: number; full_ip: string } | null;
  applied_stages: string[];
  applied_status: string;
  items: RemoteSearchItem[];
}

export interface FleetLogHitDTO {
  ip: string;
  line_label: string;
  host_badge: string;
  sn: string;
  found_remote_path: string;
  entry: RemoteLogEntryDTO;
}

export interface FleetScanResult {
  scope_desc: string;
  total_hosts: number;
  matched_hosts: string[];
  empty_hosts: string[];
  unreachable_hosts: Record<string, string>;
  used_bridge: boolean;
  elapsed_sec: number;
  items: Array<{
    sn: string;
    hits: FleetLogHitDTO[];
    all_time_hits: FleetLogHitDTO[];
    hidden_count: number;
    used_fallback: boolean;
    fallback_reason: string;
  }>;
}

export interface ExtractResultDTO {
  sn: string;
  source_target: string;
  unit_type: string;
  controller: string;
  status: string;
  error: string;
  warnings: string[];
  out_dir: string;
  paths: string[];
  cycle_time: string;
  metadata: Record<string, any>;
}

export interface ReportFileInfo {
  name: string;
  size: number;
  mtime: number;
  ext: string;
}

export interface ReportFolderInfo {
  name: string;
  path: string;
  file_count: number;
  mtime: number;
  files: ReportFileInfo[];
}

export interface ReportsListResponse {
  base_dir: string;
  folders: ReportFolderInfo[];
  root_files: ReportFileInfo[];
}

export interface ReportReadResponse {
  folder: string;
  file: string;
  path: string;
  size: number;
  lines: number;
  sha256: string;
  truncated: boolean;
  content: string;
}

export interface VerifyFileResult {
  file: string;
  matched_file: string | null;
  match: boolean;
  missing: boolean;
  gen_size: number;
  sample_size: number;
  gen_lines: number;
  sample_lines: number;
  sha256: string;
  sample_sha256: string;
  line_ending_only_diff: boolean;
  diff_lines: string[];
  reason: string;
}

export interface VerifySampleResponse {
  all_matched: boolean;
  generated_dir: string;
  sample_dir: string;
  total_files: number;
  matched_files: number;
  files: VerifyFileResult[];
}

export interface BatchPreviewItem {
  source: string;
  sn: string;
  output_base: string;
  is_remote: boolean;
}

export interface JobEvent {
  type: 'status' | 'progress' | 'transfer' | 'done';
  ts: number;
  data: any;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function reqJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, {
    credentials: 'same-origin',
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
  });
  let data: any = null;
  try {
    data = await resp.json();
  } catch {
    data = {};
  }
  if (!resp.ok) {
    throw new ApiError(resp.status, data?.error || `HTTP ${resp.status}`);
  }
  return data as T;
}

function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function reqBlobDownload(url: string, fallbackName: string, init?: RequestInit): Promise<string> {
  const resp = await fetch(url, {
    credentials: 'same-origin',
    ...init,
    headers: {
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...(init?.headers || {}),
    },
  });
  if (!resp.ok) {
    let errMsg = `HTTP ${resp.status}`;
    try {
      const data = await resp.json();
      if (data?.error) errMsg = data.error;
    } catch {
      // ignore non-json error body
    }
    throw new ApiError(resp.status, errMsg);
  }
  const cd = resp.headers.get('Content-Disposition') || '';
  const m = cd.match(/filename="?([^";]+)"?/i);
  const fname = resp.headers.get('X-Download-Filename') || (m ? m[1] : fallbackName);
  const blob = await resp.blob();
  triggerBlobDownload(blob, fname);
  return fname;
}

export const api = {
  health: () => reqJson<HealthInfo>('/api/health'),
  authMe: () => reqJson<AuthState>('/api/auth/me'),
  authLogin: (username: string, password: string) =>
    reqJson<AuthState & { ok: boolean }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  authLogout: () =>
    reqJson<AuthState & { ok: boolean }>('/api/auth/logout', {
      method: 'POST',
      body: '{}',
    }),
  mesStatus: (verify = false) =>
    reqJson<MesStatus>(`/api/mes/status${verify ? '?verify=1' : ''}`),
  mesCaptcha: () =>
    reqJson<{ key: string; image: string }>('/api/mes/captcha'),
  mesLogin: (body: {
    username: string;
    password: string;
    login_method: 'SSO' | 'CLOUDMES';
    cope_code?: string;
    remember_password: boolean;
    auto_login: boolean;
    captcha_key?: string;
    captcha_code?: string;
  }) =>
    reqJson<MesStatus & { ok: boolean; error?: string; requires_captcha?: boolean }>('/api/mes/login', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  mesLogout: (clearSavedPassword = false) =>
    reqJson<MesStatus & { ok: boolean }>('/api/mes/logout', {
      method: 'POST',
      body: JSON.stringify({ clear_saved_password: clearSavedPassword }),
    }),
  mesBrowserSync: (body: { wait_sec?: number; launch_browser?: boolean } = {}) =>
    reqJson<MesStatus & { ok: boolean }>('/api/mes/browser-sync', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  mesResolve: (body: {
    sns: string | string[];
    stages?: string;
    status_filter?: string;
    all_logs?: boolean;
    diagnose?: boolean;
  }) =>
    reqJson<MesResolveResponse>('/api/mes/resolve', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  stations: () => reqJson<StationsPayload>('/api/system/stations'),
  catalog: () => reqJson<{ count: number; items: CatalogItem[] }>('/api/system/catalog'),
  getConfig: () => reqJson<{ config_path: string; settings: Record<string, any> }>('/api/system/config'),
  updateConfig: (settings: Record<string, any>) =>
    reqJson<{ ok: boolean; settings: Record<string, any> }>('/api/system/config', {
      method: 'PUT',
      body: JSON.stringify({ settings }),
    }),
  history: () =>
    reqJson<{
      history: {
        recent_ips: string[];
        recent_sns: string[];
        last_target_path: string;
        updated_at: string;
      };
    }>('/api/system/history'),
  pickPath: (mode: 'folder' | 'file' | 'csv', title: string) =>
    reqJson<{ path: string }>('/api/system/pick-path', {
      method: 'POST',
      body: JSON.stringify({ mode, title }),
    }),
  clipboard: () =>
    reqJson<{ text: string; detected_ip: string | null; detected_sn: string | null }>('/api/system/clipboard'),
  listReports: (q = '', baseDir = '') => {
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (baseDir) params.set('base_dir', baseDir);
    const qs = params.toString();
    return reqJson<ReportsListResponse>(`/api/reports${qs ? `?${qs}` : ''}`);
  },
  readReport: (folder: string, file: string, baseDir = '') => {
    const params = new URLSearchParams({ folder, file });
    if (baseDir) params.set('base_dir', baseDir);
    return reqJson<ReportReadResponse>(`/api/reports/read?${params.toString()}`);
  },
  downloadReportZip: (folder: string, baseDir = '') => {
    const params = new URLSearchParams({ folder });
    if (baseDir) params.set('base_dir', baseDir);
    return reqBlobDownload(`/api/reports/download?${params.toString()}`, `${folder}.zip`);
  },
  downloadReportsBatchZip: (folders: string[], baseDir = '') =>
    reqBlobDownload('/api/reports/download-batch', 'JA_Reports.zip', {
      method: 'POST',
      body: JSON.stringify({ folders, ...(baseDir ? { base_dir: baseDir } : {}) }),
    }),
  openExplorer: (path: string) =>
    reqJson<{ ok: boolean; path: string }>('/api/reports/open-explorer', {
      method: 'POST',
      body: JSON.stringify({ path }),
    }),
  verifySample: (generated_dir: string, sample_dir: string) =>
    reqJson<VerifySampleResponse>('/api/reports/verify-sample', {
      method: 'POST',
      body: JSON.stringify({ generated_dir, sample_dir }),
    }),
  localExtract: (body: { input_dir: string; target_sn?: string; output_dir?: string; diagnose?: boolean; verify_sample?: string }) =>
    reqJson<{ job_id: string }>('/api/local/extract', { method: 'POST', body: JSON.stringify(body) }),
  batchScan: (body: { mode: 'folder' | 'csv'; source: string; output_dir?: string; all_logs?: boolean; dedup_latest?: boolean; status_filter?: string }) =>
    reqJson<{ count: number; items: BatchPreviewItem[] }>('/api/batch/scan', { method: 'POST', body: JSON.stringify(body) }),
  batchRun: (body: { items: BatchPreviewItem[]; max_workers?: number; diagnose?: boolean; download_only?: boolean; keep_raw_zip?: boolean; all_logs?: boolean }) =>
    reqJson<{ job_id: string }>('/api/batch/run', { method: 'POST', body: JSON.stringify(body) }),
  cycleTimeRun: (body: { target: string; target_sn?: string; output_dir?: string; diagnose?: boolean; all_logs?: boolean }) =>
    reqJson<{ job_id: string }>('/api/cycle-time/run', { method: 'POST', body: JSON.stringify(body) }),
  remoteSearch: (body: Record<string, any>) =>
    reqJson<RemoteSearchResponse>('/api/remote/search', { method: 'POST', body: JSON.stringify(body) }),
  remoteBatchSearch: (body: Record<string, any>) =>
    reqJson<{ job_id: string }>('/api/remote/batch-search', { method: 'POST', body: JSON.stringify(body) }),
  remoteExtract: (body: Record<string, any>) =>
    reqJson<{ job_id: string }>('/api/remote/extract', { method: 'POST', body: JSON.stringify(body) }),
  fleetScan: (body: Record<string, any>) =>
    reqJson<{ job_id: string }>('/api/fleet/scan', { method: 'POST', body: JSON.stringify(body) }),
  fleetExtract: (body: Record<string, any>) =>
    reqJson<{ job_id: string }>('/api/fleet/extract', { method: 'POST', body: JSON.stringify(body) }),
  cancelJob: (jobId: string) =>
    reqJson<{ ok: boolean; job_id: string }>(`/api/jobs/${jobId}/cancel`, { method: 'POST', body: '{}' }),
};

export function subscribeJobEvents(
  jobId: string,
  onEvent: (ev: JobEvent) => void,
  onError?: () => void,
): () => void {
  const es = new EventSource(`/api/jobs/${jobId}/events`);
  const handler = (raw: MessageEvent) => {
    try {
      const ev = JSON.parse(raw.data) as JobEvent;
      onEvent(ev);
      if (ev.type === 'done') {
        es.close();
      }
    } catch {
      // ignore malformed event
    }
  };
  es.addEventListener('status', handler as EventListener);
  es.addEventListener('progress', handler as EventListener);
  es.addEventListener('transfer', handler as EventListener);
  es.addEventListener('done', handler as EventListener);
  es.onerror = () => {
    if (onError) onError();
    es.close();
  };
  return () => es.close();
}
