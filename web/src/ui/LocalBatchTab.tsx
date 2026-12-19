import { useEffect, useMemo, useRef, useState } from 'react';
import { api, BatchPreviewItem, ExtractResultDTO, subscribeJobEvents, VerifySampleResponse } from '../services/api';
import { Lang, t } from '../i18n/translations';
import { smoothScrollToElement } from '../utils/smoothScroll';
import { Download, Folder, Play, Search } from './Icons';

interface LocalBatchTabProps {
  lang: Lang;
  lanMode: boolean;
  onOpenReportFolder: (folderName: string) => void;
}

export function LocalBatchTab({ lang, lanMode, onOpenReportFolder }: LocalBatchTabProps) {
  const [mode, setMode] = useState<'single' | 'folder' | 'csv'>('single');
  const [source, setSource] = useState('');
  const [targetSn, setTargetSn] = useState('');
  const [outputDir, setOutputDir] = useState('');
  const [sampleDir, setSampleDir] = useState('');
  const [diagnose, setDiagnose] = useState(false);
  const [dedupLatest, setDedupLatest] = useState(true);
  const [allLogs, setAllLogs] = useState(false);
  const [workers, setWorkers] = useState(4);

  const [preview, setPreview] = useState<BatchPreviewItem[]>([]);
  const [jobId, setJobId] = useState<string | null>(null);
  const [jobMsg, setJobMsg] = useState('');
  const [jobPct, setJobPct] = useState(0);
  const [results, setResults] = useState<ExtractResultDTO[]>([]);
  const [verification, setVerification] = useState<VerifySampleResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null);
  const resultsCardRef = useRef<HTMLDivElement | null>(null);
  const shouldScrollRef = useRef(false);

  useEffect(() => {
    if (shouldScrollRef.current && results.length > 0) {
      shouldScrollRef.current = false;
      window.requestAnimationFrame(() => smoothScrollToElement(resultsCardRef.current));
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
    setError(null);
    setDownloadingKey(folderName);
    try {
      await api.downloadReportZip(folderName, outputDir.trim());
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
      await api.downloadReportsBatchZip(downloadableFolders, outputDir.trim());
    } catch (e: any) {
      setError(e.message || String(e));
    } finally {
      setDownloadingKey(null);
    }
  };

  const browse = async (pickMode: 'folder' | 'file' | 'csv', setter: (v: string) => void, title: string) => {
    try {
      const { path } = await api.pickPath(pickMode, title);
      if (path) setter(path);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleScanPreview = async () => {
    setError(null);
    try {
      const res = await api.batchScan({
        mode: mode === 'csv' ? 'csv' : 'folder',
        source,
        output_dir: outputDir || undefined,
        all_logs: allLogs,
        dedup_latest: dedupLatest,
      });
      setPreview(res.items);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleRun = async () => {
    setError(null);
    setResults([]);
    setVerification(null);
    setJobPct(10);
    setJobMsg('Starting...');

    try {
      if (mode === 'single') {
        const { job_id } = await api.localExtract({
          input_dir: source,
          target_sn: targetSn || undefined,
          output_dir: outputDir || undefined,
          diagnose,
          verify_sample: sampleDir || undefined,
        });
        setJobId(job_id);
        subscribeJobEvents(
          job_id,
          (ev) => {
            if (ev.type === 'progress') {
              setJobMsg(ev.data.message || 'Processing...');
              setJobPct(55);
            } else if (ev.type === 'done') {
              setJobId(null);
              if (ev.data.status === 'failed') setError(ev.data.error);
              else {
                if (ev.data.result?.result) {
                  shouldScrollRef.current = true;
                  setResults([ev.data.result.result]);
                }
                if (ev.data.result?.verification) setVerification(ev.data.result.verification);
                setJobPct(100);
                setJobMsg('');
              }
            }
          },
          () => setJobId(null),
        );
      } else {
        let items = preview;
        if (items.length === 0) {
          const scanned = await api.batchScan({
            mode: mode === 'csv' ? 'csv' : 'folder',
            source,
            output_dir: outputDir || undefined,
            all_logs: allLogs,
            dedup_latest: dedupLatest,
          });
          items = scanned.items;
          setPreview(items);
        }
        const { job_id } = await api.batchRun({ items, max_workers: workers, diagnose, all_logs: allLogs });
        setJobId(job_id);
        subscribeJobEvents(
          job_id,
          (ev) => {
            if (ev.type === 'progress') {
              const total = ev.data.total || 1;
              const comp = ev.data.completed || 0;
              setJobPct(Math.round((comp / total) * 100));
              setJobMsg(`${comp}/${total}: ${ev.data.result?.sn || ''}`);
            } else if (ev.type === 'done') {
              setJobId(null);
              if (ev.data.status === 'failed') setError(ev.data.error);
              else {
                const nextRes = ev.data.result?.results || [];
                if (nextRes.length > 0) shouldScrollRef.current = true;
                setResults(nextRes);
                setJobPct(100);
                setJobMsg('');
              }
            }
          },
          () => setJobId(null),
        );
      }
    } catch (e: any) {
      setError(e.message);
      setJobId(null);
    }
  };

  return (
    <div className="stack">
      <div className="glass-card stack">
        <div className="row">
          {(['single', 'folder', 'csv'] as const).map((m) => (
            <button key={m} className={`btn btn-sm ${mode === m ? 'btn-active' : ''}`} onClick={() => { setMode(m); setPreview([]); }}>
              {m === 'single' ? 'Single Unit' : m === 'folder' ? 'Batch Folder' : 'Batch CSV'}
            </button>
          ))}
        </div>

        <div className="grid-2">
          <div>
            <label className="field-label">{mode === 'csv' ? 'CSV File Path' : 'Log Folder / Archive (.zip/.tar.gz)'}</label>
            <div className="row" style={{ flexWrap: 'nowrap' }}>
              <input className="input mono" value={source} onChange={(e) => setSource(e.target.value)} placeholder="D:\logs\..." />
              {!lanMode && (
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => browse(mode === 'csv' ? 'csv' : 'folder', setSource, 'Select log source')}
                >
                  <Folder size={14} /><span>{t(lang, 'browse')}</span>
                </button>
              )}
            </div>
          </div>

          {mode === 'single' ? (
            <div>
              <label className="field-label">Target SN (optional = auto-detect)</label>
              <input className="input mono" value={targetSn} onChange={(e) => setTargetSn(e.target.value)} placeholder="1VAD4YB005" />
            </div>
          ) : (
            <div>
              <label className="field-label">Workers</label>
              <input type="number" className="input mono" min={1} max={8} value={workers} onChange={(e) => setWorkers(Number(e.target.value) || 4)} />
            </div>
          )}

          <div>
            <label className="field-label">{t(lang, 'outputLabel')}</label>
            <div className="row" style={{ flexWrap: 'nowrap' }}>
              <input className="input mono" value={outputDir} onChange={(e) => setOutputDir(e.target.value)} placeholder="(default reports/)" />
              {!lanMode && (
                <button type="button" className="btn btn-sm" onClick={() => browse('folder', setOutputDir, 'Select output folder')}>
                  {t(lang, 'browse')}
                </button>
              )}
            </div>
          </div>

          {mode === 'single' && (
            <div>
              <label className="field-label">{t(lang, 'sampleLabel')} (optional)</label>
              <div className="row" style={{ flexWrap: 'nowrap' }}>
                <input className="input mono" value={sampleDir} onChange={(e) => setSampleDir(e.target.value)} placeholder="D:\samples\..." />
                {!lanMode && (
                  <button type="button" className="btn btn-sm" onClick={() => browse('folder', setSampleDir, 'Select golden sample')}>
                    {t(lang, 'browse')}
                  </button>
                )}
              </div>
            </div>
          )}
        </div>

        <div className="row-between">
          <div className="row">
            <label className="row muted" style={{ cursor: 'pointer', gap: 4 }}>
              <input type="checkbox" checked={diagnose} onChange={(e) => setDiagnose(e.target.checked)} />
              <span>{t(lang, 'diagnoseLabel')}</span>
            </label>
            {mode !== 'single' && (
              <>
                <label className="row muted" style={{ cursor: 'pointer', gap: 4 }}>
                  <input type="checkbox" checked={dedupLatest} onChange={(e) => setDedupLatest(e.target.checked)} />
                  <span>{t(lang, 'dedupLabel')}</span>
                </label>
                <label className="row muted" style={{ cursor: 'pointer', gap: 4 }}>
                  <input type="checkbox" checked={allLogs} onChange={(e) => setAllLogs(e.target.checked)} />
                  <span>All logs</span>
                </label>
              </>
            )}
          </div>
          <div className="row">
            {mode !== 'single' && (
              <button className="btn btn-sm" onClick={handleScanPreview} disabled={!source || Boolean(jobId)}>
                <Search size={14} /><span>Preview</span>
              </button>
            )}
            <button className="btn btn-primary" onClick={handleRun} disabled={!source || Boolean(jobId)}>
              <Play size={14} /><span>{t(lang, 'run')}</span>
            </button>
          </div>
        </div>

        {error && <div className="alert alert-err"><span>{error}</span><button className="btn btn-sm" onClick={() => setError(null)}>×</button></div>}

        {jobId && (
          <div className="sub-card stack" style={{ gap: 6 }}>
            <div className="row-between">
              <span className="mono" style={{ fontSize: '0.8rem' }}>{jobMsg}</span>
              <button className="btn btn-sm btn-danger" onClick={() => api.cancelJob(jobId)}>{t(lang, 'cancel')}</button>
            </div>
            <div className="progress-track"><div className="progress-fill" style={{ width: `${jobPct}%` }} /></div>
          </div>
        )}
      </div>

      {preview.length > 0 && results.length === 0 && (
        <div className="glass-card stack">
          <h4 className="section-title" style={{ margin: 0 }}>Preview ({preview.length})</h4>
          <div className="table-wrap" style={{ maxHeight: 280 }}>
            <table className="data-table">
              <thead><tr><th>#</th><th>Type</th><th>SN</th><th>Source</th></tr></thead>
              <tbody>
                {preview.map((it, i) => (
                  <tr key={i}>
                    <td>{i + 1}</td>
                    <td><span className={`pill ${it.is_remote ? 'pill-warn' : 'pill-info'}`}>{it.is_remote ? 'REMOTE' : 'LOCAL'}</span></td>
                    <td className="mono">{it.sn || '(auto)'}</td>
                    <td className="mono" style={{ fontSize: '0.75rem' }}>{it.source}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {verification && (
        <div className="glass-card stack">
          <div className="row-between">
            <h4 className="section-title" style={{ margin: 0 }}>Golden Sample Verification</h4>
            <span className={`pill ${verification.all_matched ? 'pill-ok' : 'pill-err'}`}>
              {verification.all_matched ? `100% MATCH (${verification.matched_files}/${verification.total_files})` : `DIFF FOUND (${verification.matched_files}/${verification.total_files})`}
            </span>
          </div>
          {verification.files.map((f) => (
            <div key={f.file} className="sub-card stack" style={{ gap: 6 }}>
              <div className="row-between">
                <strong className="mono">{f.file}{f.matched_file && f.matched_file !== f.file ? ` → ${f.matched_file}` : ''}</strong>
                <span className={`pill ${f.match ? 'pill-ok' : 'pill-err'}`}>{f.match ? 'MATCH' : f.reason || 'DIFF'}</span>
              </div>
              {f.diff_lines.length > 0 && (
                <pre className="code-viewer" style={{ maxHeight: 220 }}>
                  {f.diff_lines.map((ln, idx) => (
                    <span key={idx} className={ln.startsWith('+') ? 'diff-add' : ln.startsWith('-') ? 'diff-del' : ln.startsWith('@@') ? 'diff-hdr' : ''}>
                      {ln}{'\n'}
                    </span>
                  ))}
                </pre>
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
              <thead><tr><th>SN</th><th>Type</th><th>Ctrl</th><th>Cycle Time</th><th>Status</th><th>Output</th></tr></thead>
              <tbody>
                {results.map((r, idx) => {
                  const canDl = r.status === 'SUCCESS' && r.out_dir !== '-' && r.unit_type !== 'DOWNLOAD-ONLY';
                  const folderName = canDl ? (r.out_dir.split(/[\\/]/).pop() || '') : '';
                  return (
                    <tr key={idx}>
                      <td className="mono">{r.sn}</td>
                      <td>{r.unit_type}</td>
                      <td className="mono">{r.controller}</td>
                      <td className="mono">{r.cycle_time}</td>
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
