import { useMemo, useState } from 'react';
import { api, ExtractResultDTO, subscribeJobEvents } from '../services/api';
import { Lang, t } from '../i18n/translations';
import { Folder, Play } from './Icons';

interface CycleTimeTabProps {
  lang: Lang;
  lanMode: boolean;
  onOpenReportFolder: (folderName: string) => void;
}

type SortKey = 'sn' | 'unit_type' | 'status' | 'seconds';

function extractSeconds(r: ExtractResultDTO): number | null {
  const raw = r.metadata?.cycle_time_seconds;
  if (typeof raw === 'number' && Number.isFinite(raw)) return raw;
  const parsed = Number(raw);
  return Number.isFinite(parsed) && raw !== undefined && raw !== null && raw !== '' ? parsed : null;
}

export function CycleTimeTab({ lang, lanMode, onOpenReportFolder }: CycleTimeTabProps) {
  const [target, setTarget] = useState('');
  const [targetSn, setTargetSn] = useState('');
  const [outputDir, setOutputDir] = useState('');
  const [diagnose, setDiagnose] = useState(false);
  const [allLogs, setAllLogs] = useState(true);

  const [jobId, setJobId] = useState<string | null>(null);
  const [jobMsg, setJobMsg] = useState('');
  const [csvPath, setCsvPath] = useState('');
  const [results, setResults] = useState<ExtractResultDTO[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [sortKey, setSortKey] = useState<SortKey>('seconds');
  const [sortDesc, setSortDesc] = useState(true);

  const browse = async (setter: (v: string) => void, title: string) => {
    try {
      const { path } = await api.pickPath('folder', title);
      if (path) setter(path);
    } catch (e: any) {
      setError(e.message || String(e));
    }
  };

  const handleRun = async () => {
    if (!target.trim()) return;
    setError(null);
    setResults([]);
    setCsvPath('');
    setJobMsg('Starting...');
    try {
      const { job_id } = await api.cycleTimeRun({
        target: target.trim(),
        target_sn: targetSn.trim() || undefined,
        output_dir: outputDir.trim() || undefined,
        diagnose,
        all_logs: allLogs,
      });
      setJobId(job_id);
      subscribeJobEvents(
        job_id,
        (ev) => {
          if (ev.type === 'progress') {
            setJobMsg(ev.data.message || 'Analyzing...');
          } else if (ev.type === 'done') {
            setJobId(null);
            setJobMsg('');
            if (ev.data.status === 'failed') {
              setError(ev.data.error || 'Cycle-Time analysis failed');
            } else {
              setResults(ev.data.result?.results || []);
              setCsvPath(ev.data.result?.csv_path || '');
            }
          }
        },
        () => setJobId(null),
      );
    } catch (e: any) {
      setError(e.message || String(e));
      setJobId(null);
    }
  };

  const stats = useMemo(() => {
    const total = results.length;
    const passCount = results.filter((r) => r.status === 'SUCCESS').length;
    const failCount = total - passCount;
    const secs = results.map(extractSeconds).filter((s): s is number => s !== null);
    const maxSec = secs.length > 0 ? Math.max(...secs) : null;
    const avgSec = secs.length > 0 ? secs.reduce((a, b) => a + b, 0) / secs.length : null;
    return { total, passCount, failCount, maxSec, avgSec };
  }, [results]);

  const sortedResults = useMemo(() => {
    const list = [...results];
    list.sort((a, b) => {
      let cmp = 0;
      if (sortKey === 'seconds') {
        cmp = (extractSeconds(a) ?? -1) - (extractSeconds(b) ?? -1);
      } else {
        cmp = String(a[sortKey] || '').localeCompare(String(b[sortKey] || ''));
      }
      return sortDesc ? -cmp : cmp;
    });
    return list;
  }, [results, sortKey, sortDesc]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) setSortDesc((v) => !v);
    else {
      setSortKey(key);
      setSortDesc(key === 'seconds');
    }
  };

  return (
    <div className="stack">
      <div className="glass-card stack">
        <div className="grid-2">
          <div>
            <label className="field-label">Log Directory / Archive</label>
            <div className="row" style={{ flexWrap: 'nowrap' }}>
              <input
                className="input mono"
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                placeholder="D:\logs\..."
                onKeyDown={(e) => e.key === 'Enter' && void handleRun()}
              />
              {!lanMode && (
                <button type="button" className="btn btn-sm" onClick={() => void browse(setTarget, 'Select log folder')}>
                  <Folder size={14} />
                  <span>{t(lang, 'browse')}</span>
                </button>
              )}
            </div>
          </div>
          <div>
            <label className="field-label">Target SN (optional)</label>
            <input
              className="input mono"
              value={targetSn}
              onChange={(e) => setTargetSn(e.target.value)}
              placeholder="(auto-detect)"
            />
          </div>
          <div>
            <label className="field-label">{t(lang, 'outputLabel')}</label>
            <div className="row" style={{ flexWrap: 'nowrap' }}>
              <input
                className="input mono"
                value={outputDir}
                onChange={(e) => setOutputDir(e.target.value)}
                placeholder="(default reports/)"
              />
              {!lanMode && (
                <button type="button" className="btn btn-sm" onClick={() => void browse(setOutputDir, 'Select output folder')}>
                  {t(lang, 'browse')}
                </button>
              )}
            </div>
          </div>
          <div className="row" style={{ alignItems: 'flex-end', paddingBottom: 4 }}>
            <label className="row muted" style={{ cursor: 'pointer', gap: 4 }}>
              <input type="checkbox" checked={allLogs} onChange={(e) => setAllLogs(e.target.checked)} />
              <span>All logs</span>
            </label>
            <label className="row muted" style={{ cursor: 'pointer', gap: 4 }}>
              <input type="checkbox" checked={diagnose} onChange={(e) => setDiagnose(e.target.checked)} />
              <span>{t(lang, 'diagnoseLabel')}</span>
            </label>
            <button
              type="button"
              className="btn btn-primary"
              style={{ marginLeft: 'auto' }}
              onClick={() => void handleRun()}
              disabled={!target.trim() || Boolean(jobId)}
            >
              <Play size={14} />
              <span>{t(lang, 'run')}</span>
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
              <div className="progress-fill" style={{ width: '45%' }} />
            </div>
          </div>
        )}
      </div>

      {results.length > 0 && (
        <>
          <div className="grid-4">
            <div className="kpi-card">
              <div className="kpi-label">Total</div>
              <div className="kpi-value">{stats.total}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">PASS</div>
              <div className="kpi-value" style={{ color: 'var(--ok-fg)' }}>{stats.passCount}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">FAIL</div>
              <div className="kpi-value" style={{ color: 'var(--err-fg)' }}>{stats.failCount}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Max / Avg (s)</div>
              <div className="kpi-value" style={{ fontSize: '1.15rem' }}>
                {stats.maxSec !== null ? `${stats.maxSec.toFixed(1)} / ${stats.avgSec?.toFixed(1)}` : 'N/A'}
              </div>
            </div>
          </div>

          {csvPath && (
            <div className="alert alert-info">
              <span className="mono" style={{ fontSize: '0.78rem' }}>CSV: {csvPath}</span>
              {!lanMode && (
                <button type="button" className="btn btn-sm" onClick={() => void api.openExplorer(csvPath)}>
                  <Folder size={14} />
                  <span>{t(lang, 'openExplorer')}</span>
                </button>
              )}
            </div>
          )}

          <div className="glass-card stack">
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('sn')}>
                      SN {sortKey === 'sn' ? (sortDesc ? '▾' : '▴') : ''}
                    </th>
                    <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('unit_type')}>
                      Type {sortKey === 'unit_type' ? (sortDesc ? '▾' : '▴') : ''}
                    </th>
                    <th>Cycle Time</th>
                    <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('seconds')}>
                      Seconds {sortKey === 'seconds' ? (sortDesc ? '▾' : '▴') : ''}
                    </th>
                    <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('status')}>
                      Status {sortKey === 'status' ? (sortDesc ? '▾' : '▴') : ''}
                    </th>
                    <th>Output</th>
                  </tr>
                </thead>
                <tbody>
                  {sortedResults.map((r, idx) => {
                    const sec = extractSeconds(r);
                    const folderName = r.out_dir && r.out_dir !== '-' ? r.out_dir.split(/[\\/]/).pop() || '' : '';
                    return (
                      <tr key={idx}>
                        <td className="mono">{r.sn}</td>
                        <td>{r.unit_type}</td>
                        <td className="mono">{r.cycle_time}</td>
                        <td className="mono">{sec !== null ? sec.toFixed(1) : '-'}</td>
                        <td>
                          <span className={`pill ${r.status === 'SUCCESS' ? 'pill-ok' : 'pill-err'}`}>{r.status}</span>
                        </td>
                        <td className="mono" style={{ fontSize: '0.76rem' }}>
                          {folderName ? (
                            <button type="button" className="btn btn-sm" onClick={() => onOpenReportFolder(folderName)}>
                              {folderName}
                            </button>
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
        </>
      )}
    </div>
  );
}
