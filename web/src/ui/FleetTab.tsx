import { useEffect, useMemo, useRef, useState } from 'react';
import { api, ExtractResultDTO, FleetLogHitDTO, FleetScanResult, subscribeJobEvents } from '../services/api';
import { Lang, t } from '../i18n/translations';
import { smoothScrollToElement } from '../utils/smoothScroll';
import { isEditableTarget, matchesTokens } from '../utils/shortcuts';
import { Download, Play, Radar, Search, X } from './Icons';

function computeDefaultFleetKeys(res: FleetScanResult, showHidden: boolean): Set<string> {
  const def = new Set<string>();
  for (const item of res.items) {
    const list = showHidden ? item.all_time_hits : item.hits;
    if (list.length > 0) {
      def.add(`${list[0].ip}::${list[0].entry.remote_path}`);
    }
  }
  return def;
}

function computeFleetFiltered(res: FleetScanResult, showHidden: boolean, query: string) {
  const trimmed = query.trim();
  const orderedKeys: string[] = [];
  let totalCount = 0;
  let matchedCount = 0;

  const items = res.items
    .map((item) => {
      const rawList = showHidden ? item.all_time_hits : item.hits;
      totalCount += rawList.length;
      const displayHits = trimmed
        ? rawList.filter((h) =>
            matchesTokens(
              [
                item.sn,
                h.ip,
                h.host_badge,
                h.entry.stage,
                h.entry.test_result,
                h.entry.end_time_str,
                h.entry.name,
              ].join(' '),
              trimmed,
            ),
          )
        : rawList;
      matchedCount += displayHits.length;
      for (const h of displayHits) {
        orderedKeys.push(`${h.ip}::${h.entry.remote_path}`);
      }
      if (trimmed && displayHits.length === 0) return null;
      return { ...item, displayHits };
    })
    .filter((x): x is NonNullable<typeof x> => x !== null);

  return { items, totalCount, matchedCount, orderedKeys };
}

interface FleetTabProps {
  lang: Lang;
  shortcutsBlocked?: boolean;
  onOpenReportFolder: (folderName: string) => void;
}

const SCOPES = [
  { id: 'all', label: 'Active (L1–3 + JUNO)' },
  { id: 'line3', label: 'Line 3' },
  { id: 'line2', label: 'Line 2' },
  { id: 'line1', label: 'Line 1' },
  { id: 'juno', label: 'JUNO' },
  { id: 'bft', label: 'BFT (Line 6)' },
  { id: 'line4', label: 'Line 4 (Wait)' },
];

export function FleetTab({ lang, shortcutsBlocked = false, onOpenReportFolder }: FleetTabProps) {
  const [scope, setScope] = useState('all');
  const [sn, setSn] = useState('');
  const [allLogs, setAllLogs] = useState(false);
  const [diagnose, setDiagnose] = useState(false);
  const [showHidden, setShowHidden] = useState(false);

  const [jobId, setJobId] = useState<string | null>(null);
  const [progress, setProgress] = useState<{ scanned: number; total: number; matched: number; phase: string } | null>(null);
  const [scanRes, setScanRes] = useState<FleetScanResult | null>(null);
  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(new Set());
  const [resultFilter, setResultFilter] = useState('');
  const [extractRes, setExtractRes] = useState<ExtractResultDTO[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null);
  const resultsCardRef = useRef<HTMLDivElement | null>(null);
  const shouldScrollRef = useRef(false);
  const resultFilterRef = useRef<HTMLInputElement | null>(null);
  const snInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (shouldScrollRef.current && extractRes.length > 0) {
      shouldScrollRef.current = false;
      window.requestAnimationFrame(() => smoothScrollToElement(resultsCardRef.current));
    }
  }, [extractRes]);

  const downloadableFolders = useMemo(() => {
    const seen = new Set<string>();
    const out: string[] = [];
    for (const r of extractRes) {
      if (r.status === 'SUCCESS' && r.out_dir && r.out_dir !== '-' && r.unit_type !== 'DOWNLOAD-ONLY') {
        const name = r.out_dir.split(/[\\/]/).pop() || '';
        if (name && !seen.has(name)) {
          seen.add(name);
          out.push(name);
        }
      }
    }
    return out;
  }, [extractRes]);

  const handleDownloadOne = async (folderName: string) => {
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

  const handleScan = async () => {
    setError(null);
    setScanRes(null);
    setSelectedKeys(new Set());
    setResultFilter('');
    setExtractRes([]);
    setShowHidden(false);
    setProgress({ scanned: 0, total: 0, matched: 0, phase: 'scan' });
    try {
      const { job_id } = await api.fleetScan({ scope, sn, all_logs: allLogs, diagnose });
      setJobId(job_id);
      subscribeJobEvents(
        job_id,
        (ev) => {
          if (ev.type === 'progress') {
            setProgress({
              scanned: ev.data.scanned || 0,
              total: ev.data.total || 0,
              matched: ev.data.matched_hosts || 0,
              phase: ev.data.phase || 'scan',
            });
          } else if (ev.type === 'done') {
            setJobId(null);
            if (ev.data.status === 'failed') {
              setError(ev.data.error || 'Fleet scan failed');
            } else if (ev.data.result) {
              const r = ev.data.result as FleetScanResult;
              setScanRes(r);
              const def = new Set<string>();
              for (const item of r.items) {
                if (item.hits.length > 0) {
                  def.add(`${item.hits[0].ip}::${item.hits[0].entry.remote_path}`);
                }
              }
              setSelectedKeys(def);
            }
          }
        },
        () => setJobId(null),
      );
    } catch (e: any) {
      setError(e.message);
      setJobId(null);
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

  const runExtract = async (downloadOnly: boolean) => {
    if (!scanRes) return;
    const picked: FleetLogHitDTO[] = [];
    for (const item of scanRes.items) {
      const list = showHidden ? item.all_time_hits : item.hits;
      for (const h of list) {
        if (selectedKeys.has(`${h.ip}::${h.entry.remote_path}`)) picked.push(h);
      }
    }
    if (picked.length === 0) {
      setError(t(lang, 'errSelectLogPkg'));
      return;
    }
    setError(null);
    try {
      const { job_id } = await api.fleetExtract({ hits: picked, download_only: downloadOnly, diagnose });
      setJobId(job_id);
      subscribeJobEvents(
        job_id,
        (ev) => {
          if (ev.type === 'done') {
            setJobId(null);
            if (ev.data.status === 'failed') setError(ev.data.error);
            else {
              const nextRes = ev.data.result?.results || [];
              if (nextRes.length > 0) shouldScrollRef.current = true;
              setExtractRes(nextRes);
            }
          }
        },
        () => setJobId(null),
      );
    } catch (e: any) {
      setError(e.message);
    }
  };

  const filteredFleet = useMemo(
    () => (scanRes ? computeFleetFiltered(scanRes, showHidden, resultFilter) : null),
    [scanRes, showHidden, resultFilter],
  );

  const handleResultFilterChange = (nextQuery: string) => {
    setResultFilter(nextQuery);
    if (!scanRes) return;
    if (!nextQuery.trim()) {
      setSelectedKeys(computeDefaultFleetKeys(scanRes, showHidden));
      return;
    }
    const { orderedKeys } = computeFleetFiltered(scanRes, showHidden, nextQuery);
    setSelectedKeys(orderedKeys.length > 0 ? new Set([orderedKeys[0]]) : new Set());
  };

  const handleToggleShowHidden = () => {
    const nextHidden = !showHidden;
    setShowHidden(nextHidden);
    if (scanRes && resultFilter.trim()) {
      const { orderedKeys } = computeFleetFiltered(scanRes, nextHidden, resultFilter);
      setSelectedKeys(orderedKeys.length > 0 ? new Set([orderedKeys[0]]) : new Set());
    }
  };

  const selectAllVisible = () => {
    if (!filteredFleet) return;
    setSelectedKeys(new Set(filteredFleet.orderedKeys));
  };

  const shortcutHandlersRef = useRef({
    scan: () => {},
    extract: () => {},
    downloadAll: () => {},
    focusFilter: () => {},
  });

  shortcutHandlersRef.current = {
    scan: () => {
      if (!jobId) void handleScan();
    },
    extract: () => {
      if (scanRes && !jobId && selectedKeys.size > 0) void runExtract(false);
    },
    downloadAll: () => {
      if (downloadableFolders.length > 0 && downloadingKey === null) void handleDownloadAll();
    },
    focusFilter: () => {
      if (scanRes && resultFilterRef.current) {
        resultFilterRef.current.focus();
        resultFilterRef.current.select();
      } else {
        snInputRef.current?.focus();
      }
    },
  };

  useEffect(() => {
    if (shortcutsBlocked) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
        e.preventDefault();
        shortcutHandlersRef.current.scan();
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

  const pct = progress && progress.total > 0 ? Math.round((progress.scanned / progress.total) * 100) : 0;

  return (
    <div className="stack">
      <div className="glass-card stack">
        <div className="grid-2">
          <div>
            <label className="field-label">{t(lang, 'scopeLabel')}</label>
            <div className="row">
              {SCOPES.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  className={`btn btn-sm ${scope === s.id ? 'btn-active' : ''}`}
                  onClick={() => setScope(s.id)}
                >
                  {s.label}
                </button>
              ))}
              <input
                className="input mono"
                style={{ width: 140, padding: '5px 8px' }}
                value={scope}
                onChange={(e) => setScope(e.target.value)}
                placeholder="172-195"
              />
            </div>
          </div>
          <div>
            <label className="field-label">{t(lang, 'snLabel')}</label>
            <div className="row" style={{ flexWrap: 'nowrap' }}>
              <input
                ref={snInputRef}
                className="input mono"
                value={sn}
                onChange={(e) => setSn(e.target.value)}
                placeholder="1VAD4YB005, SGFVN..."
                onKeyDown={(e) => e.key === 'Enter' && handleScan()}
              />
              <button
                className="btn btn-primary"
                title={`${t(lang, 'search')} (Ctrl+Enter)`}
                onClick={handleScan}
                disabled={Boolean(jobId)}
              >
                <Radar size={15} />
                <span>{t(lang, 'search')}</span>
              </button>
            </div>
          </div>
        </div>
        <div className="row">
          <label className="row muted" style={{ cursor: 'pointer', gap: 4 }}>
            <input type="checkbox" checked={allLogs} onChange={(e) => setAllLogs(e.target.checked)} />
            <span>All stages & statuses</span>
          </label>
          <label className="row muted" style={{ cursor: 'pointer', gap: 4 }}>
            <input type="checkbox" checked={diagnose} onChange={(e) => setDiagnose(e.target.checked)} />
            <span>{t(lang, 'diagnoseLabel')}</span>
          </label>
        </div>

        {error && <div className="alert alert-err"><span>{error}</span><button className="btn btn-sm" onClick={() => setError(null)}>×</button></div>}

        {jobId && progress && (
          <div className="sub-card stack" style={{ gap: 6 }}>
            <div className="row-between">
              <span className="mono" style={{ fontSize: '0.8rem' }}>
                [{progress.phase.toUpperCase()}] {progress.scanned}/{progress.total || '?'} hosts ({progress.matched} matched)
              </span>
              <button className="btn btn-sm btn-danger" onClick={() => api.cancelJob(jobId)}>{t(lang, 'cancel')}</button>
            </div>
            <div className="progress-track">
              <div className="progress-fill" style={{ width: `${pct || 20}%` }} />
            </div>
          </div>
        )}
      </div>

      {scanRes && (
        <>
          <div className="grid-4">
            <div className="kpi-card"><div className="kpi-label">Total Hosts</div><div className="kpi-value">{scanRes.total_hosts}</div></div>
            <div className="kpi-card"><div className="kpi-label">Matched</div><div className="kpi-value" style={{ color: 'var(--ok-fg)' }}>{scanRes.matched_hosts.length}</div></div>
            <div className="kpi-card"><div className="kpi-label">Empty / Unreachable</div><div className="kpi-value">{scanRes.empty_hosts.length} / <span style={{ color: 'var(--warn-fg)' }}>{Object.keys(scanRes.unreachable_hosts).length}</span></div></div>
            <div className="kpi-card"><div className="kpi-label">Elapsed</div><div className="kpi-value">{scanRes.elapsed_sec}s</div></div>
          </div>

          <div className="glass-card stack">
            <div className="row-between">
              <div className="row">
                <strong className="mono">{scanRes.scope_desc}</strong>
                <button type="button" className="btn btn-sm" onClick={selectAllVisible}>
                  {t(lang, 'selectAll')}
                </button>
                <button type="button" className="btn btn-sm" onClick={() => setSelectedKeys(new Set())}>
                  {t(lang, 'clearSel')}
                </button>
                {scanRes.items.some((i) => i.hidden_count > 0) && (
                  <button className={`btn btn-sm ${showHidden ? 'btn-active' : ''}`} onClick={handleToggleShowHidden}>
                    {showHidden ? t(lang, 'hideHidden') : `${t(lang, 'showHidden')} (+${scanRes.items.reduce((a, b) => a + b.hidden_count, 0)})`}
                  </button>
                )}
              </div>
              <div className="row">
                <button className="btn btn-sm" onClick={() => runExtract(true)} disabled={Boolean(jobId)}>
                  <Download size={14} /><span>{t(lang, 'downloadRaw')}</span>
                </button>
                <button
                  className="btn btn-primary btn-sm"
                  title={`${t(lang, 'extractSelected')} (Alt+Enter)`}
                  onClick={() => runExtract(false)}
                  disabled={Boolean(jobId)}
                >
                  <Play size={14} /><span>{t(lang, 'extractSelected')} ({selectedKeys.size})</span>
                </button>
              </div>
            </div>

            {filteredFleet && (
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
                        if (!jobId && selectedKeys.size > 0) void runExtract(false);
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
                <span className={`pill mono ${resultFilter.trim() && filteredFleet.matchedCount === 0 ? 'pill-warn' : 'pill-info'}`}>
                  {filteredFleet.matchedCount} / {filteredFleet.totalCount}
                </span>
                {resultFilter.trim() && filteredFleet.matchedCount > 0 && (
                  <span className="pill pill-muted mono" style={{ fontSize: '0.7rem' }}>
                    {t(lang, 'filterEnterHint')}
                  </span>
                )}
              </div>
            )}

            {filteredFleet && resultFilter.trim() && filteredFleet.items.length === 0 && (
              <div className="muted" style={{ padding: '12px 4px', textAlign: 'center', fontSize: '0.84rem' }}>
                {t(lang, 'filterNoMatches')}
              </div>
            )}

            {(filteredFleet?.items || []).map((item) => {
              const list = item.displayHits;
              return (
                <div key={item.sn} className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr><th style={{ width: 34 }} /><th>Station</th><th>Stage</th><th>Result</th><th>End (MES)</th><th>Package ({item.sn})</th></tr>
                    </thead>
                    <tbody>
                      {list.length === 0 ? (
                        <tr><td colSpan={6} className="muted">{t(lang, 'noData')}</td></tr>
                      ) : (
                        list.map((h) => {
                          const key = `${h.ip}::${h.entry.remote_path}`;
                          return (
                            <tr key={key} onClick={() => toggleKey(key)} style={{ cursor: 'pointer' }}>
                              <td><input type="checkbox" checked={selectedKeys.has(key)} onChange={() => toggleKey(key)} onClick={(e) => e.stopPropagation()} /></td>
                              <td><span className="pill pill-info mono">{h.host_badge}</span></td>
                              <td className="mono">{h.entry.stage}</td>
                              <td><span className={`pill ${h.entry.test_result === 'PASS' ? 'pill-ok' : 'pill-err'}`}>{h.entry.test_result}</span></td>
                              <td className="mono" style={{ fontSize: '0.76rem' }}>{h.entry.end_time_str}</td>
                              <td className="mono" style={{ fontSize: '0.76rem' }}>{h.entry.name}</td>
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
              );
            })}
          </div>
        </>
      )}

      {extractRes.length > 0 && (
        <div ref={resultsCardRef} className="glass-card stack">
          <div className="row-between">
            <h4 className="section-title" style={{ margin: 0 }}>
              {t(lang, 'extractionResults')} ({extractRes.length})
            </h4>
            {downloadableFolders.length > 0 && (
              <button
                type="button"
                className="btn btn-sm btn-primary"
                title={`${t(lang, 'downloadAllZip')} (Alt+D)`}
                disabled={downloadingKey !== null}
                onClick={() => void handleDownloadAll()}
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
              <thead><tr><th>SN</th><th>Host</th><th>Type</th><th>Status</th><th>Output</th></tr></thead>
              <tbody>
                {extractRes.map((r, i) => {
                  const canDl = r.status === 'SUCCESS' && r.out_dir !== '-' && r.unit_type !== 'DOWNLOAD-ONLY';
                  const folderName = canDl ? (r.out_dir.split(/[\\/]/).pop() || '') : '';
                  return (
                    <tr key={i}>
                      <td className="mono">{r.sn}</td>
                      <td className="mono">{r.source_target}</td>
                      <td>{r.unit_type}</td>
                      <td><span className={`pill ${r.status === 'SUCCESS' ? 'pill-ok' : 'pill-err'}`}>{r.status}</span></td>
                      <td className="mono" style={{ fontSize: '0.76rem' }}>
                        {canDl && folderName ? (
                          <div className="row" style={{ gap: 6, flexWrap: 'nowrap' }}>
                            <button type="button" className="btn btn-sm" onClick={() => onOpenReportFolder(folderName)}>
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
                        ) : r.error || r.out_dir}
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
  );
}
