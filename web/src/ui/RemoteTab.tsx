import { Dispatch, SetStateAction, useEffect, useMemo, useRef, useState } from 'react';
import {
  api,
  ExtractResultDTO,
  MesStatus,
  RemoteBatchSearchResponse,
  RemoteLogEntryDTO,
  RemoteTargetRow,
  StationsPayload,
  subscribeJobEvents,
} from '../services/api';
import { Lang, t } from '../i18n/translations';
import { applyStationPick, previewIpList, previewSnList } from '../utils/rangeParser';
import { smoothScrollToElement } from '../utils/smoothScroll';
import { isEditableTarget, matchesTokens } from '../utils/shortcuts';
import { StationMapGrid, StationMapKind, StationPickMode } from './StationMapGrid';
import { Clipboard, Cloud, Download, Minus, Play, Plus, Search, Trash2, X } from './Icons';

const REMOTE_PREFS_KEY = 'ja_remote_prefs_v1';
const REMOTE_RESULTS_KEY = 'ja_remote_results_v1';
const STATION_MAP_KIND_KEY = 'ja_station_map_kind_v1';
const MAX_SESSION_JSON_BYTES = 512 * 1024;

function loadStationMapKind(): StationMapKind {
  try {
    return localStorage.getItem(STATION_MAP_KIND_KEY) === 'bft' ? 'bft' : 'ctp';
  } catch {
    return 'ctp';
  }
}

const RECENT_LIMIT_OPTIONS = [5, 10, 15, 20, 30] as const;

interface RemotePrefs {
  stagePreset: 'default' | 'all';
  statusFilter: 'pass' | 'fail' | 'all';
  diagnose: boolean;
  keepZip: boolean;
  recentLimit: number;
}

function loadRemotePrefs(): RemotePrefs {
  const fallback: RemotePrefs = {
    stagePreset: 'default',
    statusFilter: 'pass',
    diagnose: false,
    keepZip: false,
    recentLimit: 10,
  };
  try {
    const raw = localStorage.getItem(REMOTE_PREFS_KEY);
    if (!raw) return fallback;
    const p = JSON.parse(raw);
    const parsedLimit = Number(p?.recentLimit);
    return {
      stagePreset: p?.stagePreset === 'all' ? 'all' : 'default',
      statusFilter: p?.statusFilter === 'fail' || p?.statusFilter === 'all' ? p.statusFilter : 'pass',
      diagnose: Boolean(p?.diagnose),
      keepZip: Boolean(p?.keepZip),
      recentLimit: RECENT_LIMIT_OPTIONS.includes(parsedLimit as any) ? parsedLimit : 10,
    };
  } catch {
    return fallback;
  }
}

interface RemoteSavedResults {
  batchRes: RemoteBatchSearchResponse | null;
  selectedKeys: string[];
  results: ExtractResultDTO[];
}

function loadRemoteResults(): RemoteSavedResults {
  const fallback: RemoteSavedResults = { batchRes: null, selectedKeys: [], results: [] };
  try {
    const raw = sessionStorage.getItem(REMOTE_RESULTS_KEY);
    if (!raw) return fallback;
    const p = JSON.parse(raw);
    return {
      batchRes: p?.batchRes && Array.isArray(p.batchRes.hosts) ? p.batchRes : null,
      selectedKeys: Array.isArray(p?.selectedKeys) ? p.selectedKeys.filter((k: any) => typeof k === 'string') : [],
      results: Array.isArray(p?.results) ? p.results : [],
    };
  } catch {
    return fallback;
  }
}

function computeDefaultSelectedKeys(res: RemoteBatchSearchResponse, showHidden: boolean): Set<string> {
  const defaults = new Set<string>();
  for (const blk of res.hosts) {
    for (const item of blk.items) {
      const list = showHidden ? item.all_time_entries : item.entries;
      if (list.length > 0) {
        defaults.add(`${blk.host}::${item.sn}::${list[0].remote_path}`);
      }
    }
  }
  return defaults;
}

function computeRemoteFiltered(res: RemoteBatchSearchResponse, showHidden: boolean, query: string) {
  const trimmed = query.trim();
  const orderedKeys: string[] = [];
  let totalCount = 0;
  let matchedCount = 0;

  const hosts = res.hosts
    .map((blk) => {
      if (blk.error) {
        const keepErr = !trimmed || matchesTokens(`${blk.host} ${blk.station?.line || ''} ${blk.station?.octet || ''} ${blk.error}`, trimmed);
        return keepErr ? blk : null;
      }
      const items = blk.items
        .map((item) => {
          const rawList = showHidden ? item.all_time_entries : item.entries;
          totalCount += rawList.length;
          const mesInfo = blk.mes_info?.[item.sn];
          const entries = trimmed
            ? rawList.filter((e) =>
                matchesTokens(
                  [
                    blk.host,
                    blk.station?.line || '',
                    blk.station?.octet || '',
                    item.sn === '*' ? '' : item.sn,
                    item.found_in_path,
                    mesInfo?.test_host || '',
                    mesInfo?.process_code || '',
                    e.stage,
                    e.test_result,
                    e.end_time_str,
                    e.name,
                  ].join(' '),
                  trimmed,
                ),
              )
            : rawList;
          matchedCount += entries.length;
          for (const e of entries) {
            orderedKeys.push(`${blk.host}::${item.sn}::${e.remote_path}`);
          }
          if (trimmed && entries.length === 0) return null;
          return { ...item, displayEntries: entries };
        })
        .filter((x): x is NonNullable<typeof x> => x !== null);
      if (trimmed && items.length === 0) return null;
      return { ...blk, items };
    })
    .filter((x): x is NonNullable<typeof x> => x !== null);

  return { hosts, totalCount, matchedCount, orderedKeys };
}

interface RemoteTabProps {
  lang: Lang;
  lanMode: boolean;
  mesStatus: MesStatus | null;
  stations: StationsPayload | null;
  rows: RemoteTargetRow[];
  activeRowId: string;
  shortcutsBlocked?: boolean;
  onChangeRows: Dispatch<SetStateAction<RemoteTargetRow[]>>;
  onChangeActiveRowId: (id: string) => void;
  onOpenMes: () => void;
  onOpenReportFolder: (folderName: string) => void;
}

export function RemoteTab({
  lang,
  lanMode,
  mesStatus,
  stations,
  rows,
  activeRowId,
  shortcutsBlocked = false,
  onChangeRows,
  onChangeActiveRowId,
  onOpenMes,
  onOpenReportFolder,
}: RemoteTabProps) {
  const nextIdRef = useRef(2);
  const [initPrefs] = useState(loadRemotePrefs);
  const [initSavedRes] = useState(loadRemoteResults);
  const [stagePreset, setStagePreset] = useState<'default' | 'all'>(initPrefs.stagePreset);
  const [statusFilter, setStatusFilter] = useState<'pass' | 'fail' | 'all'>(initPrefs.statusFilter);
  const [diagnose, setDiagnose] = useState(initPrefs.diagnose);
  const [keepZip, setKeepZip] = useState(initPrefs.keepZip);
  const [recentLimit, setRecentLimit] = useState(initPrefs.recentLimit);
  const [mapKind, setMapKind] = useState<StationMapKind>(loadStationMapKind);
  const [showHidden, setShowHidden] = useState(false);

  const [batchRes, setBatchRes] = useState<RemoteBatchSearchResponse | null>(initSavedRes.batchRes);
  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(() => new Set(initSavedRes.selectedKeys));
  const [resultFilter, setResultFilter] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [mesLookingUp, setMesLookingUp] = useState(false);
  const [lookingUpRowIds, setLookingUpRowIds] = useState<Set<string>>(new Set());
  const lookupSeqRef = useRef(0);
  const resultsCardRef = useRef<HTMLDivElement | null>(null);
  const shouldScrollResultsRef = useRef(false);
  const resultFilterRef = useRef<HTMLInputElement | null>(null);
  const ipInputRefs = useRef<Record<string, HTMLInputElement | null>>({});
  const snInputRefs = useRef<Record<string, HTMLInputElement | null>>({});
  const pendingFocusRowIdRef = useRef<string | null>(null);
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null);

  const [jobId, setJobId] = useState<string | null>(null);
  const [jobPhase, setJobPhase] = useState<'search' | 'extract' | null>(null);
  const [jobMsg, setJobMsg] = useState<string>('');
  const [jobPct, setJobPct] = useState<number | null>(null);
  const [results, setResults] = useState<ExtractResultDTO[]>(initSavedRes.results);

  useEffect(() => {
    if (shouldScrollResultsRef.current && results.length > 0) {
      shouldScrollResultsRef.current = false;
      window.requestAnimationFrame(() => {
        smoothScrollToElement(resultsCardRef.current);
      });
    }
  }, [results]);

  const downloadableFolders = useMemo(() => {
    const seen = new Set<string>();
    const out: string[] = [];
    for (const r of results) {
      if (r.status === 'SUCCESS' && r.out_dir && r.out_dir !== '-' && r.unit_type !== 'DOWNLOAD-ONLY') {
        const name = r.out_dir.split(/[\\/]/).pop() || '';
        if (name && !seen.has(name)) {
          seen.add(name);
          out.push(name);
        }
      }
    }
    return out;
  }, [results]);

  const handleDownloadOne = async (folderName: string) => {
    if (!folderName) return;
    setError(null);
    setDownloadingKey(folderName);
    try {
      await api.downloadReportZip(folderName);
    } catch (e: any) {
      setError(e.message || String(e));
    } finally {
      setDownloadingKey(null);
    }
  };

  const handleDownloadAll = async () => {
    if (downloadableFolders.length === 0) return;
    setError(null);
    setDownloadingKey('__ALL__');
    try {
      await api.downloadReportsBatchZip(downloadableFolders);
    } catch (e: any) {
      setError(e.message || String(e));
    } finally {
      setDownloadingKey(null);
    }
  };

  useEffect(() => {
    try {
      localStorage.setItem(
        REMOTE_PREFS_KEY,
        JSON.stringify({ stagePreset, statusFilter, diagnose, keepZip, recentLimit }),
      );
    } catch {
      // ignore storage errors
    }
  }, [stagePreset, statusFilter, diagnose, keepZip, recentLimit]);

  useEffect(() => {
    try {
      if (!batchRes && results.length === 0) {
        sessionStorage.removeItem(REMOTE_RESULTS_KEY);
        return;
      }
      const serialized = JSON.stringify({
        batchRes,
        selectedKeys: Array.from(selectedKeys),
        results,
      });
      if (serialized.length <= MAX_SESSION_JSON_BYTES) {
        sessionStorage.setItem(REMOTE_RESULTS_KEY, serialized);
      }
    } catch {
      // ignore storage errors
    }
  }, [batchRes, selectedKeys, results]);

  useEffect(() => {
    try {
      localStorage.setItem(STATION_MAP_KIND_KEY, mapKind);
    } catch {
      // ignore storage errors
    }
  }, [mapKind]);

  const ipPrefix = stations?.ip_prefix || '172.19';
  const octet3 = stations?.octet3 || '116';

  const rowPreviews = useMemo(
    () =>
      rows.map((r) => ({
        id: r.id,
        ipPrev: previewIpList(r.ip, ipPrefix, octet3),
        snPrev: previewSnList(r.sn),
      })),
    [rows, ipPrefix, octet3],
  );

  const { activeIps, otherIps } = useMemo(() => {
    const aSet = new Set<string>();
    const oSet = new Set<string>();
    for (const rp of rowPreviews) {
      for (const ip of rp.ipPrev.ips) {
        if (rp.id === activeRowId) aSet.add(ip);
        else oSet.add(ip);
      }
    }
    return { activeIps: aSet, otherIps: oSet };
  }, [rowPreviews, activeRowId]);

  const { ctpSelectedCount, bftSelectedCount } = useMemo(() => {
    const ctpIps = new Set<string>();
    const bftIps = new Set<string>();
    if (stations) {
      for (const ln of stations.lines) {
        for (const pair of ln.rows) {
          for (const slot of pair) {
            if (slot) ctpIps.add(`${stations.ip_prefix}.${stations.octet3}.${slot[0]}`);
          }
        }
      }
      for (const ln of stations.bft_lines || []) {
        for (const pair of ln.rows) {
          for (const slot of pair) {
            if (slot) bftIps.add(`${stations.ip_prefix}.${stations.octet3}.${slot[0]}`);
          }
        }
      }
    }
    const allSelected = new Set<string>([...activeIps, ...otherIps]);
    let ctpCount = 0;
    let bftCount = 0;
    for (const ip of allSelected) {
      if (ctpIps.has(ip)) ctpCount += 1;
      else if (bftIps.has(ip)) bftCount += 1;
    }
    return { ctpSelectedCount: ctpCount, bftSelectedCount: bftCount };
  }, [stations, activeIps, otherIps]);

  const updateRow = (id: string, patch: Partial<Pick<RemoteTargetRow, 'ip' | 'sn'>>) => {
    onChangeRows((prev) => prev.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  };

  const addRowAfter = (afterId?: string, focusNew = false) => {
    const newId = `row-${Date.now()}-${nextIdRef.current++}`;
    const newRow: RemoteTargetRow = { id: newId, ip: '', sn: '' };
    if (focusNew) pendingFocusRowIdRef.current = newId;
    onChangeRows((prev) => {
      const idx = afterId ? prev.findIndex((r) => r.id === afterId) : prev.length - 1;
      const next = [...prev];
      next.splice(idx >= 0 ? idx + 1 : next.length, 0, newRow);
      return next;
    });
    onChangeActiveRowId(newId);
  };

  useEffect(() => {
    const pendingId = pendingFocusRowIdRef.current;
    if (!pendingId) return;
    const target = mesStatus?.logged_in ? snInputRefs.current[pendingId] : ipInputRefs.current[pendingId];
    if (target) {
      pendingFocusRowIdRef.current = null;
      target.focus();
    }
  }, [rows, mesStatus?.logged_in]);

  const removeRow = (id: string) => {
    onChangeRows((prev) => {
      if (prev.length <= 1) return prev;
      const idx = prev.findIndex((r) => r.id === id);
      const next = prev.filter((r) => r.id !== id);
      if (activeRowId === id && next.length > 0) {
        const fallback = next[Math.min(idx, next.length - 1)];
        onChangeActiveRowId(fallback.id);
      }
      return next;
    });
  };

  const handleSelectStation = (short2: string, mode: StationPickMode) => {
    const targetId = rows.some((r) => r.id === activeRowId) ? activeRowId : rows[0].id;
    const curRow = rows.find((r) => r.id === targetId);
    if (!curRow) return;
    updateRow(targetId, { ip: applyStationPick(curRow.ip, short2, mode) });
    onChangeActiveRowId(targetId);
  };

  const handleClearAll = () => {
    lookupSeqRef.current += 1;
    setLookingUpRowIds(new Set());
    setMesLookingUp(false);
    onChangeRows([{ id: 'row-1', ip: '', sn: '' }]);
    onChangeActiveRowId('row-1');
    setBatchRes(null);
    setSelectedKeys(new Set());
    setResultFilter('');
    setResults([]);
    setError(null);
    setShowHidden(false);
    try {
      sessionStorage.removeItem(REMOTE_RESULTS_KEY);
    } catch {
      // ignore storage errors
    }
  };

  const handlePasteClipboard = async () => {
    try {
      const c = await api.clipboard();
      const targetId = rows.some((r) => r.id === activeRowId) ? activeRowId : rows[0].id;
      const curRow = rows.find((r) => r.id === targetId);
      if (!curRow) return;

      // Support pasting multiple "IP<tab/,>SN" lines from Excel
      const lines = (c.text || '')
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter(Boolean);
      if (lines.length >= 2 && lines.every((l) => l.includes('\t') || l.includes(','))) {
        const parsedRows: RemoteTargetRow[] = lines.map((line) => {
          const sep = line.includes('\t') ? '\t' : ',';
          const parts = line.split(sep);
          const ipPart = (parts[0] || '').trim();
          const snPart = parts.slice(1).join(', ').trim();
          return { id: `row-${Date.now()}-${nextIdRef.current++}`, ip: ipPart, sn: snPart };
        });
        onChangeRows(parsedRows);
        onChangeActiveRowId(parsedRows[0].id);
        return;
      }

      const patch: Partial<Pick<RemoteTargetRow, 'ip' | 'sn'>> = {};
      if (c.detected_ip) patch.ip = c.detected_ip;
      if (c.detected_sn) patch.sn = c.detected_sn;
      else if (c.text && !c.detected_ip && !curRow.sn) patch.sn = c.text.trim();
      if (Object.keys(patch).length > 0) updateRow(targetId, patch);
    } catch (e: any) {
      setError(e.message || String(e));
    }
  };

  const handleMesLookup = async () => {
    const pendingRows = rows.filter((r) => r.sn.trim() && !r.ip.trim());
    const targetRows = pendingRows.length > 0 ? pendingRows : rows.filter((r) => r.sn.trim());
    if (targetRows.length === 0) {
      setError(t(lang, 'errEnterSnForMes'));
      return;
    }

    const seq = ++lookupSeqRef.current;
    const snapshots = targetRows.map((r) => ({ id: r.id, ip: r.ip.trim(), sn: r.sn.trim() }));
    const reqStages = stagePreset === 'all' ? 'all' : undefined;
    const reqStatus = statusFilter === 'all' ? 'all' : statusFilter;
    const reqAllLogs = stagePreset === 'all' && statusFilter === 'all';
    const reqDiagnose = diagnose;

    setError(null);
    setMesLookingUp(true);
    setLookingUpRowIds(new Set(snapshots.map((s) => s.id)));
    try {
      const errMsgs: string[] = [];
      const resolvedByRowId = new Map<
        string,
        { snapIp: string; snapSn: string; replacements: RemoteTargetRow[] }
      >();

      await Promise.all(
        snapshots.map(async (snap) => {
          const res = await api.mesResolve({
            sns: snap.sn,
            stages: reqStages,
            status_filter: reqStatus,
            all_logs: reqAllLogs,
            diagnose: reqDiagnose,
          });
          const byIp = new Map<string, string[]>();
          const failedSns: string[] = [];
          for (const item of res.items) {
            if (item.ok && item.ip) {
              const list = byIp.get(item.ip) || [];
              list.push(item.sn);
              byIp.set(item.ip, list);
            } else {
              failedSns.push(item.sn);
              errMsgs.push(`${item.sn}: ${item.error || t(lang, 'mesNotFoundIp')}`);
            }
          }
          if (byIp.size === 0) {
            return;
          }
          const replacements: RemoteTargetRow[] = [];
          let first = true;
          for (const [ip, snList] of byIp.entries()) {
            replacements.push({
              id: first ? snap.id : `row-${Date.now()}-${nextIdRef.current++}`,
              ip,
              sn: snList.join(', '),
            });
            first = false;
          }
          if (failedSns.length > 0) {
            replacements.push({
              id: `row-${Date.now()}-${nextIdRef.current++}`,
              ip: '',
              sn: failedSns.join(', '),
            });
          }
          resolvedByRowId.set(snap.id, {
            snapIp: snap.ip,
            snapSn: snap.sn,
            replacements,
          });
        }),
      );

      if (seq !== lookupSeqRef.current) return;

      if (resolvedByRowId.size > 0) {
        onChangeRows((currentRows) => {
          const next: RemoteTargetRow[] = [];
          for (const curRow of currentRows) {
            const entry = resolvedByRowId.get(curRow.id);
            if (!entry) {
              next.push(curRow);
              continue;
            }
            // Không ghi đè nếu người dùng đã sửa ô IP hoặc SN trong lúc chờ MES
            if (curRow.ip.trim() !== entry.snapIp || curRow.sn.trim() !== entry.snapSn) {
              next.push(curRow);
              continue;
            }
            next.push(...entry.replacements);
          }
          return next;
        });
      }
      if (errMsgs.length > 0) setError(`MES: ${errMsgs.join(' | ')}`);
    } catch (e: any) {
      if (seq === lookupSeqRef.current) {
        setError(e.message || String(e));
      }
    } finally {
      if (seq === lookupSeqRef.current) {
        setMesLookingUp(false);
        setLookingUpRowIds(new Set());
      }
    }
  };

  const handleSearch = async () => {
    setError(null);
    setResults([]);
    setBatchRes(null);
    setSelectedKeys(new Set());
    setResultFilter('');
    setShowHidden(false);
    setJobPct(10);
    setJobPhase('search');
    setJobMsg('Starting...');

    try {
      const targets = rows.map((r) => ({ row_id: r.id, ip: r.ip.trim(), sn: r.sn.trim() }));
      const { job_id } = await api.remoteBatchSearch({
        targets,
        stages: stagePreset === 'all' ? 'all' : undefined,
        status_filter: statusFilter === 'all' ? 'all' : statusFilter,
        all_logs: stagePreset === 'all' && statusFilter === 'all',
        diagnose,
        recent_limit: recentLimit,
      });
      setJobId(job_id);
      subscribeJobEvents(
        job_id,
        (ev) => {
          if (ev.type === 'progress') {
            const total = ev.data.total || 1;
            const scanned = ev.data.scanned || 0;
            const phase = ev.data.phase;
            const pct =
              phase === 'mes_resolve'
                ? Math.max(8, Math.round((scanned / total) * 40))
                : Math.max(40, Math.round(40 + (scanned / total) * 60));
            setJobPct(pct);
            setJobMsg(ev.data.message || `Scanning ${scanned}/${total}...`);
          } else if (ev.type === 'done') {
            setJobId(null);
            setJobPhase(null);
            setJobPct(null);
            if (ev.data.status === 'failed') {
              setError(ev.data.error || 'Search failed');
            } else if (ev.data.result) {
              const res = ev.data.result as RemoteBatchSearchResponse;
              setBatchRes(res);
              const defaults = new Set<string>();
              for (const blk of res.hosts) {
                for (const item of blk.items) {
                  if (item.entries.length > 0) {
                    defaults.add(`${blk.host}::${item.sn}::${item.entries[0].remote_path}`);
                  }
                }
              }
              setSelectedKeys(defaults);
              setJobMsg('');
            }
          }
        },
        () => {
          setJobId(null);
          setJobPhase(null);
        },
      );
    } catch (e: any) {
      setError(e.message || String(e));
      setJobId(null);
      setJobPhase(null);
      setJobPct(null);
    }
  };

  const toggleKey = (key: string) => {
    setSelectedKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const filteredRemote = useMemo(
    () => (batchRes ? computeRemoteFiltered(batchRes, showHidden, resultFilter) : null),
    [batchRes, showHidden, resultFilter],
  );

  const handleResultFilterChange = (nextQuery: string) => {
    setResultFilter(nextQuery);
    if (!batchRes) return;
    if (!nextQuery.trim()) {
      setSelectedKeys(computeDefaultSelectedKeys(batchRes, showHidden));
      return;
    }
    const { orderedKeys } = computeRemoteFiltered(batchRes, showHidden, nextQuery);
    setSelectedKeys(orderedKeys.length > 0 ? new Set([orderedKeys[0]]) : new Set());
  };

  const handleToggleShowHidden = () => {
    const nextHidden = !showHidden;
    setShowHidden(nextHidden);
    if (batchRes && resultFilter.trim()) {
      const { orderedKeys } = computeRemoteFiltered(batchRes, nextHidden, resultFilter);
      setSelectedKeys(orderedKeys.length > 0 ? new Set([orderedKeys[0]]) : new Set());
    }
  };

  const selectAllVisible = () => {
    if (!filteredRemote) return;
    setSelectedKeys(new Set(filteredRemote.orderedKeys));
  };

  const runAction = async (downloadOnly: boolean) => {
    if (!batchRes) return;
    const hostSelections: Array<{ ip: string; selections: Array<{ sn: string; entries: RemoteLogEntryDTO[] }> }> = [];
    for (const blk of batchRes.hosts) {
      const sels: Array<{ sn: string; entries: RemoteLogEntryDTO[] }> = [];
      for (const item of blk.items) {
        const list = showHidden ? item.all_time_entries : item.entries;
        const picked = list.filter((e) => selectedKeys.has(`${blk.host}::${item.sn}::${e.remote_path}`));
        if (picked.length > 0) sels.push({ sn: item.sn, entries: picked });
      }
      if (sels.length > 0) {
        hostSelections.push({ ip: blk.host, selections: sels });
      }
    }
    if (hostSelections.length === 0) {
      setError(t(lang, 'errSelectLogPkg'));
      return;
    }
    setError(null);
    setJobPct(null);
    setJobPhase('extract');
    setJobMsg('Starting...');
    try {
      const { job_id } = await api.remoteExtract({
        host_selections: hostSelections,
        download_only: downloadOnly,
        keep_raw_zip: keepZip,
        diagnose,
      });
      setJobId(job_id);
      subscribeJobEvents(
        job_id,
        (ev) => {
          if (ev.type === 'progress') {
            setJobMsg(ev.data.message || `${ev.data.phase}: ${ev.data.name || ''}`);
          } else if (ev.type === 'transfer') {
            const total = ev.data.total || 0;
            const pct = total > 0 ? Math.min(100, Math.round((ev.data.transferred / total) * 100)) : 100;
            setJobPct(pct);
            setJobMsg(`${ev.data.host ? `[${ev.data.host}] ` : ''}${ev.data.label} (${pct}%)`);
          } else if (ev.type === 'done') {
            setJobId(null);
            setJobPhase(null);
            setJobPct(null);
            if (ev.data.status === 'failed') {
              setError(ev.data.error || 'Job failed');
            } else {
              const nextRes = ev.data.result?.results || [];
              if (nextRes.length > 0) shouldScrollResultsRef.current = true;
              setResults(nextRes);
              setJobMsg('');
            }
          }
        },
        () => {
          setJobId(null);
          setJobPhase(null);
        },
      );
    } catch (e: any) {
      setError(e.message || String(e));
      setJobPhase(null);
    }
  };

  const totalHidden = batchRes
    ? batchRes.hosts.reduce((acc, blk) => acc + blk.items.reduce((a, b) => a + b.hidden_count, 0), 0)
    : 0;

  const hasDataToClear =
    rows.length > 1 ||
    rows.some((r) => r.ip.trim() !== '' || r.sn.trim() !== '') ||
    Boolean(batchRes) ||
    results.length > 0 ||
    Boolean(error);

  const shortcutHandlersRef = useRef({
    search: () => {},
    extract: () => {},
    downloadAll: () => {},
    mesLookup: () => {},
    addRow: () => {},
    clearAll: () => {},
    pasteClipboard: () => {},
    focusFilter: () => {},
  });

  shortcutHandlersRef.current = {
    search: () => {
      if (!jobId && !mesLookingUp) void handleSearch();
    },
    extract: () => {
      if (batchRes && !jobId && selectedKeys.size > 0) void runAction(false);
    },
    downloadAll: () => {
      if (downloadableFolders.length > 0 && downloadingKey === null) void handleDownloadAll();
    },
    mesLookup: () => {
      if (mesStatus?.logged_in && !jobId && !mesLookingUp) void handleMesLookup();
    },
    addRow: () => addRowAfter(activeRowId, true),
    clearAll: () => {
      if (!jobId && !mesLookingUp && hasDataToClear) handleClearAll();
    },
    pasteClipboard: () => {
      if (!lanMode && !jobId) void handlePasteClipboard();
    },
    focusFilter: () => {
      if (batchRes && resultFilterRef.current) {
        resultFilterRef.current.focus();
        resultFilterRef.current.select();
      } else {
        const snEl = snInputRefs.current[activeRowId] || (rows[0] ? snInputRefs.current[rows[0].id] : null);
        snEl?.focus();
      }
    },
  };

  useEffect(() => {
    if (shortcutsBlocked) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
        e.preventDefault();
        shortcutHandlersRef.current.search();
        return;
      }
      if (e.altKey && !e.ctrlKey && !e.metaKey) {
        if (e.key === 'Enter') {
          e.preventDefault();
          shortcutHandlersRef.current.extract();
          return;
        }
        const keyLower = e.key.toLowerCase();
        if (keyLower === 'f') {
          e.preventDefault();
          shortcutHandlersRef.current.focusFilter();
        } else if (keyLower === 'd') {
          e.preventDefault();
          shortcutHandlersRef.current.downloadAll();
        } else if (keyLower === 'i') {
          e.preventDefault();
          shortcutHandlersRef.current.mesLookup();
        } else if (keyLower === 'n') {
          e.preventDefault();
          shortcutHandlersRef.current.addRow();
        } else if (keyLower === 'x') {
          e.preventDefault();
          shortcutHandlersRef.current.clearAll();
        } else if (keyLower === 'v') {
          e.preventDefault();
          shortcutHandlersRef.current.pasteClipboard();
        }
        return;
      }
      if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !isEditableTarget(e.target)) {
        e.preventDefault();
        shortcutHandlersRef.current.focusFilter();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [shortcutsBlocked]);

  return (
    <div className="remote-layout">
      <div className="glass-card stack">
        <div className="row-between" style={{ gap: 6 }}>
          <h3 className="section-title" style={{ margin: 0 }}>
            {mapKind === 'bft' ? t(lang, 'bftMapTitle') : t(lang, 'stationMap')}
          </h3>
          <span className="pill pill-info mono">
            {stations
              ? mapKind === 'bft'
                ? `${stations.bft_active_stations ?? 0}/${stations.bft_total_stations ?? 0}`
                : `${stations.active_stations}/${stations.total_stations}`
              : '...'}
          </span>
        </div>
        <div className="map-switcher" role="tablist" aria-label={t(lang, 'stationMap')}>
          <button
            type="button"
            role="tab"
            aria-selected={mapKind === 'ctp'}
            className={`map-switch-btn ${mapKind === 'ctp' ? 'active' : ''}`}
            onClick={() => setMapKind('ctp')}
          >
            <span>{t(lang, 'mapTabCtp')}</span>
            {ctpSelectedCount > 0 && <span className="map-switch-dot">{ctpSelectedCount}</span>}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mapKind === 'bft'}
            className={`map-switch-btn ${mapKind === 'bft' ? 'active' : ''}`}
            onClick={() => setMapKind('bft')}
          >
            <span>{t(lang, 'mapTabBft')}</span>
            {bftSelectedCount > 0 && <span className="map-switch-dot">{bftSelectedCount}</span>}
          </button>
        </div>
        <StationMapGrid
          lang={lang}
          mapKind={mapKind}
          stations={stations}
          activeIps={activeIps}
          otherIps={otherIps}
          onSelectStation={handleSelectStation}
        />
        <div className="muted" style={{ fontSize: '0.72rem' }}>{t(lang, 'mapHint')}</div>
        {mapKind === 'bft' ? (
          <div className="row muted" style={{ fontSize: '0.73rem', flexWrap: 'wrap' }}>
            <span className="pill st-cyan">{t(lang, 'bftLegendActive')}</span>
            <span className="pill st-dim">{t(lang, 'bftLegendGap')}</span>
            <span className="pill pill-muted mono">172.19.116.11–.55</span>
          </div>
        ) : (
          <div className="row muted" style={{ fontSize: '0.73rem', flexWrap: 'wrap' }}>
            <span className="pill st-green">Active</span>
            <span className="pill st-amber">Line 1/2</span>
            <span className="pill st-pink">Special</span>
            <span className="pill st-blue">JUNO / Reserved</span>
            <span className="pill st-dim">Wait / Inactive</span>
          </div>
        )}
      </div>

      <div className="stack">
        <div className="glass-card stack">
          <div className="row-between">
            <div className="row">
              <span className="field-label" style={{ margin: 0 }}>IP – SN Targets ({rows.length})</span>
              <span className="pill pill-info mono">
                {activeIps.size + otherIps.size} IPs
              </span>
            </div>
            <div className="row">
              <button
                type="button"
                className="btn btn-sm"
                onClick={handleClearAll}
                disabled={!hasDataToClear || Boolean(jobId)}
                title={`${t(lang, 'clearInputs')} (Alt+X)`}
              >
                <Trash2 size={14} />
                <span>{t(lang, 'clearInputs')}</span>
              </button>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => addRowAfter(undefined, true)}
                title={`${t(lang, 'addRow')} (Alt+N)`}
              >
                <Plus size={14} />
                <span>{t(lang, 'addRow')}</span>
              </button>
            </div>
          </div>

          <div className="target-rows-list">
            {rows.map((row, idx) => {
              const rp = rowPreviews[idx];
              const isActive = row.id === activeRowId;
              return (
                <div
                  key={row.id}
                  className={`target-row ${isActive ? 'active' : ''}`}
                  onClick={() => onChangeActiveRowId(row.id)}
                >
                  <button
                    type="button"
                    className="target-row-idx"
                    title={`Row #${idx + 1}`}
                    onClick={() => onChangeActiveRowId(row.id)}
                  >
                    #{idx + 1}
                  </button>

                  <div className="target-field-wrap">
                    <input
                      ref={(el) => { ipInputRefs.current[row.id] = el; }}
                      className="input mono"
                      style={{ padding: '7px 10px' }}
                      value={row.ip}
                      onFocus={() => onChangeActiveRowId(row.id)}
                      onChange={(e) => updateRow(row.id, { ip: e.target.value })}
                      placeholder={
                        mesStatus?.logged_in
                          ? t(lang, 'mesAutoIpPlaceholder')
                          : t(lang, 'ipRangePlaceholder')
                      }
                      onKeyDown={(e) => e.key === 'Enter' && void handleSearch()}
                    />
                    {lookingUpRowIds.has(row.id) ? (
                      <div className="target-preview-line" style={{ color: 'var(--accent, #2563eb)' }}>
                        {t(lang, 'mesLookingUpRow')}
                      </div>
                    ) : row.ip.trim() ? (
                      <div className={`target-preview-line ${rp?.ipPrev.error ? 'err' : ''}`}>
                        {rp?.ipPrev.error
                          ? rp.ipPrev.error
                          : `${rp?.ipPrev.ips.length || 0} IP: ${(rp?.ipPrev.ips || []).map((ip) => `.${ip.split('.').pop()}`).slice(0, 8).join(', ')}${(rp?.ipPrev.ips.length || 0) > 8 ? ' ...' : ''}`}
                      </div>
                    ) : row.sn.trim() ? (
                      mesStatus?.logged_in ? (
                        <div className="target-preview-line" style={{ color: 'var(--ok-fg, #059669)' }}>
                          {`MES Auto-IP: ${statusFilter === 'all' ? t(lang, 'mesLatestAll') : `${statusFilter.toUpperCase()} ${t(lang, 'mesLatestStatusSuffix')}`} • ${stagePreset === 'default' ? 'rbod_fin2/jbod_cto' : 'All Stages'}`}
                        </div>
                      ) : (
                        <button
                          type="button"
                          className="target-preview-line"
                          style={{ background: 'none', border: 0, padding: 0, cursor: 'pointer', textAlign: 'left' }}
                          onClick={(e) => {
                            e.stopPropagation();
                            onOpenMes();
                          }}
                        >
                          {t(lang, 'mesNeedLoginHint')}
                        </button>
                      )
                    ) : null}
                  </div>

                  <div className="target-field-wrap">
                    <input
                      ref={(el) => { snInputRefs.current[row.id] = el; }}
                      className="input mono"
                      style={{ padding: '7px 10px' }}
                      value={row.sn}
                      onFocus={() => onChangeActiveRowId(row.id)}
                      onChange={(e) => updateRow(row.id, { sn: e.target.value })}
                      placeholder={
                        row.ip.trim()
                          ? t(lang, 'snBlankRecentPlaceholder')
                          : t(lang, 'snRangePlaceholder')
                      }
                      onKeyDown={(e) => e.key === 'Enter' && void handleSearch()}
                    />
                    {row.sn.trim() ? (
                      <div className={`target-preview-line ${rp?.snPrev.error ? 'err' : ''}`}>
                        {rp?.snPrev.error
                          ? rp.snPrev.error
                          : `${rp?.snPrev.sns.length || 0} SN: ${(rp?.snPrev.sns || []).slice(0, 4).join(', ')}${(rp?.snPrev.sns.length || 0) > 4 ? ' ...' : ''}`}
                      </div>
                    ) : row.ip.trim() ? (
                      <div className="target-preview-line" style={{ color: 'var(--accent, #2563eb)' }}>
                        {`Recent Scan: ${recentLimit} ${t(lang, 'recentScanBadge')}`}
                      </div>
                    ) : null}
                  </div>

                  <div className="target-row-btns">
                    <button
                      type="button"
                      className="btn btn-sm btn-icon"
                      title={t(lang, 'addRow')}
                      onClick={(e) => {
                        e.stopPropagation();
                        addRowAfter(row.id);
                      }}
                    >
                      <Plus size={14} />
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm btn-icon"
                      title={t(lang, 'removeRow')}
                      disabled={rows.length <= 1}
                      onClick={(e) => {
                        e.stopPropagation();
                        removeRow(row.id);
                      }}
                    >
                      <Minus size={14} />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="row-between">
            <div className="row">
              <button
                type="button"
                className={`btn btn-sm ${stagePreset === 'default' ? 'btn-active' : ''}`}
                onClick={() => setStagePreset('default')}
              >
                rbod_fin2 / jbod_cto
              </button>
              <button
                type="button"
                className={`btn btn-sm ${stagePreset === 'all' ? 'btn-active' : ''}`}
                onClick={() => setStagePreset('all')}
              >
                All Stages
              </button>
              <select
                className="select"
                style={{ width: 'auto', padding: '4px 8px', fontSize: '0.78rem' }}
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as any)}
              >
                <option value="pass">PASS</option>
                <option value="fail">FAIL</option>
                <option value="all">ALL Status</option>
              </select>
              <select
                className="select mono"
                style={{ width: 'auto', padding: '4px 8px', fontSize: '0.78rem' }}
                value={recentLimit}
                title={`${t(lang, 'recentLimitLabel')}: ${recentLimit} ${t(lang, 'recentScanBadge')}`}
                onChange={(e) => setRecentLimit(Number(e.target.value) || 10)}
              >
                {RECENT_LIMIT_OPTIONS.map((n) => (
                  <option key={n} value={n}>
                    {`${t(lang, 'recentLimitLabel')}: ${n}`}
                  </option>
                ))}
              </select>
              <label className="row muted" style={{ cursor: 'pointer', gap: 4 }}>
                <input type="checkbox" checked={diagnose} onChange={(e) => setDiagnose(e.target.checked)} />
                <span>{t(lang, 'diagnoseLabel')}</span>
              </label>
              <label className="row muted" style={{ cursor: 'pointer', gap: 4 }}>
                <input type="checkbox" checked={keepZip} onChange={(e) => setKeepZip(e.target.checked)} />
                <span>{t(lang, 'keepZipLabel')}</span>
              </label>
            </div>
            <div className="row">
              {mesStatus?.logged_in && (
                <button
                  type="button"
                  className="btn btn-sm"
                  title={`${t(lang, 'mesLookupBtn')} (Alt+I)`}
                  onClick={() => void handleMesLookup()}
                  disabled={Boolean(jobId) || mesLookingUp}
                >
                  <Cloud size={14} />
                  <span>{mesLookingUp ? '...' : t(lang, 'mesLookupBtn')}</span>
                </button>
              )}
              {!lanMode && (
                <button
                  type="button"
                  className="btn btn-sm"
                  title={`${t(lang, 'clipboard')} (Alt+V)`}
                  onClick={() => void handlePasteClipboard()}
                >
                  <Clipboard size={14} />
                  <span>{t(lang, 'clipboard')}</span>
                </button>
              )}
              <button
                type="button"
                className="btn btn-primary"
                title={`${t(lang, 'search')} (Ctrl+Enter)`}
                onClick={() => void handleSearch()}
                disabled={Boolean(jobId) || mesLookingUp}
              >
                <Search size={14} />
                <span>{jobPhase === 'search' ? '...' : t(lang, 'search')}</span>
              </button>
            </div>
          </div>

          {error && (
            <div className="alert alert-err">
              <span>{error}</span>
              <button type="button" className="btn btn-sm" onClick={() => setError(null)}>×</button>
            </div>
          )}

          {jobId && (
            <div className="sub-card stack" style={{ gap: 6 }}>
              <div className="row-between">
                <span className="mono" style={{ fontSize: '0.8rem' }}>{jobMsg}</span>
                <button type="button" className="btn btn-sm btn-danger" onClick={() => void api.cancelJob(jobId)}>
                  {t(lang, 'cancel')}
                </button>
              </div>
              <div className="progress-track">
                <div className="progress-fill" style={{ width: `${jobPct ?? 35}%` }} />
              </div>
            </div>
          )}
        </div>

        {batchRes && (
          <div className="glass-card stack">
            <div className="row-between">
              <div className="row">
                <span className="pill pill-info mono">{batchRes.total_hosts} hosts</span>
                <span className="pill pill-ok mono">{batchRes.ok_hosts} OK</span>
                {batchRes.failed_hosts > 0 && (
                  <span className="pill pill-err mono">{batchRes.failed_hosts} Error</span>
                )}
                <button type="button" className="btn btn-sm" onClick={selectAllVisible}>
                  {t(lang, 'selectAll')}
                </button>
                <button type="button" className="btn btn-sm" onClick={() => setSelectedKeys(new Set())}>
                  {t(lang, 'clearSel')}
                </button>
                {totalHidden > 0 && (
                  <button
                    type="button"
                    className={`btn btn-sm ${showHidden ? 'btn-active' : ''}`}
                    onClick={handleToggleShowHidden}
                  >
                    {showHidden ? t(lang, 'hideHidden') : `${t(lang, 'showHidden')} (+${totalHidden})`}
                  </button>
                )}
              </div>
              <div className="row">
                <button type="button" className="btn btn-sm" onClick={() => void runAction(true)} disabled={Boolean(jobId)}>
                  <Download size={14} />
                  <span>{t(lang, 'downloadRaw')}</span>
                </button>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  title={`${t(lang, 'extractSelected')} (Alt+Enter)`}
                  onClick={() => void runAction(false)}
                  disabled={Boolean(jobId)}
                >
                  <Play size={14} />
                  <span>{t(lang, 'extractSelected')} ({selectedKeys.size})</span>
                </button>
              </div>
            </div>

            {filteredRemote && (
              <div className="result-filter-bar">
                <div className="result-filter-input-wrap">
                  <Search size={14} className="result-filter-icon" />
                  <input
                    ref={resultFilterRef}
                    type="text"
                    className="input mono result-filter-input"
                    value={resultFilter}
                    onChange={(e) => handleResultFilterChange(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        if (!jobId && selectedKeys.size > 0) void runAction(false);
                      } else if (e.key === 'Escape') {
                        e.preventDefault();
                        e.stopPropagation();
                        if (resultFilter) handleResultFilterChange('');
                        else e.currentTarget.blur();
                      }
                    }}
                    placeholder={t(lang, 'resultFilterPlaceholder')}
                    aria-label={t(lang, 'resultFilterPlaceholder')}
                  />
                  {resultFilter && (
                    <button
                      type="button"
                      className="result-filter-clear"
                      title={`${t(lang, 'filterClear')} (Esc)`}
                      aria-label={t(lang, 'filterClear')}
                      onClick={() => {
                        handleResultFilterChange('');
                        resultFilterRef.current?.focus();
                      }}
                    >
                      <X size={13} />
                    </button>
                  )}
                </div>
                <span className={`pill mono ${resultFilter.trim() && filteredRemote.matchedCount === 0 ? 'pill-warn' : 'pill-info'}`}>
                  {filteredRemote.matchedCount} / {filteredRemote.totalCount}
                </span>
                {resultFilter.trim() && filteredRemote.matchedCount > 0 && (
                  <span className="pill pill-muted mono" style={{ fontSize: '0.7rem' }}>
                    {t(lang, 'filterEnterHint')}
                  </span>
                )}
              </div>
            )}

            {batchRes.mes_errors && batchRes.mes_errors.length > 0 && (
              <div className="alert alert-err" style={{ margin: 0, flexDirection: 'column', alignItems: 'flex-start', gap: 4 }}>
                <strong>{t(lang, 'mesUnresolvedHeader')} ({batchRes.mes_errors.length} SN):</strong>
                {batchRes.mes_errors.map((me, i) => (
                  <span key={`${me.sn}-${i}`} className="mono" style={{ fontSize: '0.76rem' }}>
                    {me.sn}: {me.error}
                  </span>
                ))}
              </div>
            )}

            {filteredRemote && resultFilter.trim() && filteredRemote.hosts.length === 0 && (
              <div className="muted" style={{ padding: '12px 4px', textAlign: 'center', fontSize: '0.84rem' }}>
                {t(lang, 'filterNoMatches')}
              </div>
            )}

            {(filteredRemote?.hosts || []).map((blk) => (
              <div key={blk.host} className="sub-card stack" style={{ gap: 8 }}>
                <div className="row-between">
                  <div className="row">
                    <strong className="mono">{blk.host}:{blk.port}</strong>
                    {blk.station && <span className="pill pill-info">{blk.station.line} • .{blk.station.octet}</span>}
                    {!blk.error && (
                      <>
                        <span className="pill pill-muted mono">{blk.remote_os.toUpperCase()}</span>
                        <span className={`pill ${blk.used_bridge ? 'pill-warn' : 'pill-ok'}`}>
                          {blk.used_bridge ? 'Bridge' : 'Direct'}
                        </span>
                      </>
                    )}
                  </div>
                  {blk.error && <span className="pill pill-err">ERROR</span>}
                </div>

                {blk.error ? (
                  <div className="alert alert-err" style={{ margin: 0 }}>
                    <span>{blk.error}</span>
                  </div>
                ) : (
                  blk.items.map((item) => {
                    const list = 'displayEntries' in item
                      ? (item as typeof item & { displayEntries: RemoteLogEntryDTO[] }).displayEntries
                      : (showHidden ? item.all_time_entries : item.entries);
                    const mesInfo = blk.mes_info?.[item.sn];
                    return (
                      <div key={`${blk.host}-${item.sn}`} className="stack" style={{ gap: 5 }}>
                        <div className="row-between">
                          <div className="row" style={{ flexWrap: 'wrap' }}>
                            {item.sn === '*' ? (
                              <span className="pill pill-info" style={{ fontSize: '0.74rem' }}>
                                {t(lang, 'recentGroupTitle')} ({list.length})
                              </span>
                            ) : (
                              <strong className="mono" style={{ fontSize: '0.84rem' }}>{item.sn}</strong>
                            )}
                            {mesInfo && mesInfo.test_host && (
                              <span
                                className={`pill ${mesInfo.latest_other_note ? 'pill-warn' : 'pill-info'} mono`}
                                style={{ fontSize: '0.71rem' }}
                                title={[
                                  mesInfo.matched_criteria || '',
                                  mesInfo.test_end_date || '',
                                  mesInfo.fallback_note || '',
                                  mesInfo.latest_other_note || '',
                                ].filter(Boolean).join(' — ')}
                              >
                                MES: {mesInfo.test_host}
                                {mesInfo.process_code ? ` • ${mesInfo.process_code}` : ''}
                                {mesInfo.test_result ? ` • ${mesInfo.test_result}` : ''}
                                {mesInfo.latest_other_note ? ' ⚠' : ''}
                              </span>
                            )}
                            <span className="muted mono" style={{ fontSize: '0.75rem' }}>{item.found_in_path}</span>
                          </div>
                          {item.used_fallback && <span className="pill pill-warn">{item.fallback_reason}</span>}
                        </div>
                        <div className="table-wrap">
                          <table className="data-table">
                            <thead>
                              <tr>
                                <th style={{ width: 34 }} />
                                <th>Stage</th>
                                <th>Result</th>
                                <th>End (MES)</th>
                                <th>Package Name</th>
                              </tr>
                            </thead>
                            <tbody>
                              {list.length === 0 ? (
                                <tr><td colSpan={5} className="muted">{t(lang, 'noData')}</td></tr>
                              ) : (
                                list.map((e) => {
                                  const key = `${blk.host}::${item.sn}::${e.remote_path}`;
                                  return (
                                    <tr key={key} onClick={() => toggleKey(key)} style={{ cursor: 'pointer' }}>
                                      <td>
                                        <input
                                          type="checkbox"
                                          checked={selectedKeys.has(key)}
                                          onChange={() => toggleKey(key)}
                                          onClick={(ev) => ev.stopPropagation()}
                                        />
                                      </td>
                                      <td><span className="pill pill-info mono">{e.stage}</span></td>
                                      <td>
                                        <span className={`pill ${e.test_result === 'PASS' ? 'pill-ok' : e.test_result === 'FAIL' ? 'pill-err' : 'pill-muted'}`}>
                                          {e.test_result}
                                        </span>
                                      </td>
                                      <td className="mono" style={{ fontSize: '0.76rem' }}>{e.end_time_str}</td>
                                      <td className="mono" style={{ fontSize: '0.76rem' }}>{e.name}</td>
                                    </tr>
                                  );
                                })
                              )}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            ))}
          </div>
        )}

        {results.length > 0 && (
          <div ref={resultsCardRef} className="glass-card stack">
            <div className="row-between">
              <h4 className="section-title" style={{ margin: 0 }}>
                {t(lang, 'extractionResults')} ({results.length})
              </h4>
              {downloadableFolders.length > 0 && (
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  title={`${t(lang, 'downloadAllZip')} (Alt+D)`}
                  onClick={() => void handleDownloadAll()}
                  disabled={downloadingKey !== null}
                >
                  <Download size={14} />
                  <span>
                    {downloadingKey === '__ALL__'
                      ? t(lang, 'downloading')
                      : `${t(lang, 'downloadAllZip')} (${downloadableFolders.length})`}
                  </span>
                </button>
              )}
            </div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>SN</th><th>Host</th><th>Type</th><th>Ctrl</th><th>Cycle</th><th>Status</th><th>Output</th></tr>
                </thead>
                <tbody>
                  {results.map((r, idx) => {
                    const canDl = r.status === 'SUCCESS' && r.out_dir !== '-' && r.unit_type !== 'DOWNLOAD-ONLY';
                    const folderName = canDl ? (r.out_dir.split(/[\\/]/).pop() || '') : '';
                    return (
                      <tr key={idx}>
                        <td className="mono">{r.sn}</td>
                        <td className="mono" style={{ fontSize: '0.76rem' }}>{r.source_target}</td>
                        <td>{r.unit_type}</td>
                        <td className="mono">{r.controller}</td>
                        <td className="mono">{r.cycle_time}</td>
                        <td><span className={`pill ${r.status === 'SUCCESS' ? 'pill-ok' : 'pill-err'}`}>{r.status}</span></td>
                        <td className="mono" style={{ fontSize: '0.76rem' }}>
                          {canDl && folderName ? (
                            <div className="row" style={{ gap: 6, flexWrap: 'nowrap' }}>
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => onOpenReportFolder(folderName)}
                              >
                                {folderName}
                              </button>
                              <button
                                type="button"
                                className="btn btn-sm btn-icon"
                                title={t(lang, 'quickDownloadZip')}
                                aria-label={t(lang, 'quickDownloadZip')}
                                disabled={downloadingKey !== null}
                                onClick={() => void handleDownloadOne(folderName)}
                              >
                                <Download size={14} />
                              </button>
                            </div>
                          ) : (
                            r.error || r.out_dir
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
