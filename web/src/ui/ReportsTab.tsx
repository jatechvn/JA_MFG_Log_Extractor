import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  api,
  ReportFolderInfo,
  ReportReadResponse,
  VerifySampleResponse,
} from '../services/api';
import { Lang, t } from '../i18n/translations';
import {
  applySearchHighlight,
  detectLogKind,
  isErrorLine,
  tokenizeLogLine,
} from '../utils/logHighlighter';
import { isEditableTarget } from '../utils/shortcuts';
import { CheckCircle, FileText, Folder, RefreshCw, Search } from './Icons';

const DEFAULT_VISIBLE_LINES = 3000;
const CHUNK_STEP_LINES = 3000;

interface ReportsTabProps {
  lang: Lang;
  lanMode: boolean;
  shortcutsBlocked?: boolean;
  initialFolder?: string;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function ReportsTab({ lang, lanMode, shortcutsBlocked = false, initialFolder }: ReportsTabProps) {
  const [query, setQuery] = useState('');
  const [baseDir, setBaseDir] = useState('');
  const [folders, setFolders] = useState<ReportFolderInfo[]>([]);
  const [rootFiles, setRootFiles] = useState<Array<{ name: string; size: number; mtime: number; ext: string }>>([]);
  const [currentBaseDir, setCurrentBaseDir] = useState('');
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [loadingList, setLoadingList] = useState(false);

  const [selectedFolder, setSelectedFolder] = useState<string>('');
  const [selectedFile, setSelectedFile] = useState<string>('');
  const [report, setReport] = useState<ReportReadResponse | null>(null);
  const [loadingFile, setLoadingFile] = useState(false);
  const [inFileFilter, setInFileFilter] = useState('');
  const [copied, setCopied] = useState(false);
  const [syntaxOn, setSyntaxOn] = useState(true);
  const [wordWrap, setWordWrap] = useState(false);
  const [visibleLimit, setVisibleLimit] = useState(DEFAULT_VISIBLE_LINES);

  const [showDiff, setShowDiff] = useState(false);
  const [diffGenDir, setDiffGenDir] = useState('');
  const [diffSampleDir, setDiffSampleDir] = useState('');
  const [diffLoading, setDiffLoading] = useState(false);
  const [diffResult, setDiffResult] = useState<VerifySampleResponse | null>(null);

  const [error, setError] = useState<string | null>(null);
  const reportSearchRef = useRef<HTMLInputElement | null>(null);
  const inFileFilterRef = useRef<HTMLInputElement | null>(null);

  const loadList = useCallback(
    async (qStr: string, dirStr: string) => {
      setLoadingList(true);
      setError(null);
      try {
        const res = await api.listReports(qStr.trim(), dirStr.trim());
        setFolders(res.folders);
        setRootFiles(res.root_files || []);
        setCurrentBaseDir(res.base_dir);
        return res;
      } catch (e: any) {
        setError(e.message || String(e));
        return null;
      } finally {
        setLoadingList(false);
      }
    },
    [],
  );

  const openFile = useCallback(
    async (folder: string, file: string, dirStr = baseDir) => {
      setSelectedFolder(folder);
      setSelectedFile(file);
      setLoadingFile(true);
      setError(null);
      setCopied(false);
      try {
        const data = await api.readReport(folder, file, dirStr.trim());
        setReport(data);
        setInFileFilter('');
      } catch (e: any) {
        setError(e.message || String(e));
        setReport(null);
      } finally {
        setLoadingFile(false);
      }
    },
    [baseDir],
  );

  useEffect(() => {
    void loadList('', '').then((res) => {
      if (!res) return;
      if (initialFolder) {
        const match = res.folders.find((f) => f.name === initialFolder);
        if (match) {
          setExpanded(new Set([match.name]));
          setDiffGenDir(match.path);
          if (match.files.length > 0) {
            void openFile(match.name, match.files[0].name, '');
          }
          return;
        }
      }
      if (res.folders.length > 0) {
        const first = res.folders[0];
        setExpanded(new Set([first.name]));
        setDiffGenDir(first.path);
        if (first.files.length > 0) {
          void openFile(first.name, first.files[0].name, '');
        }
      }
    });
  }, [initialFolder]); // eslint-disable-line react-hooks/exhaustive-deps

  const toggleFolder = (folder: ReportFolderInfo) => {
    setDiffGenDir(folder.path);
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(folder.name)) next.delete(folder.name);
      else next.add(folder.name);
      return next;
    });
  };

  const indexedLines = useMemo(() => {
    if (!report) return [] as Array<{ num: number; text: string }>;
    const all = report.content.split(/\r?\n/);
    const needle = inFileFilter.trim().toLowerCase();
    const out: Array<{ num: number; text: string }> = [];
    for (let i = 0; i < all.length; i += 1) {
      if (!needle || all[i].toLowerCase().includes(needle)) {
        out.push({ num: i + 1, text: all[i] });
      }
    }
    return out;
  }, [report, inFileFilter]);

  useEffect(() => {
    setVisibleLimit(DEFAULT_VISIBLE_LINES);
  }, [report?.path, inFileFilter]);

  const filteredContent = useMemo(() => {
    if (!report) return '';
    if (!inFileFilter.trim()) return report.content;
    return indexedLines.map((item) => item.text).join('\n');
  }, [report, inFileFilter, indexedLines]);

  const logKind = useMemo(() => detectLogKind(report?.file || ''), [report?.file]);
  const isErrSummary = useMemo(
    () => (report?.file || '').toUpperCase().includes('ERROR_SUMMARY'),
    [report?.file],
  );
  const visibleLines = useMemo(
    () => (indexedLines.length > 5000 ? indexedLines.slice(0, visibleLimit) : indexedLines),
    [indexedLines, visibleLimit],
  );
  const hasMoreLines = indexedLines.length > visibleLines.length;

  const handleCopy = async () => {
    if (!report) return;
    try {
      await navigator.clipboard.writeText(filteredContent || report.content);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setError(t(lang, 'errClipboardCopy'));
    }
  };

  const handleOpenExplorer = async (targetPath: string) => {
    try {
      await api.openExplorer(targetPath);
    } catch (e: any) {
      setError(e.message || String(e));
    }
  };

  const browse = async (setter: (v: string) => void, title: string) => {
    try {
      const { path } = await api.pickPath('folder', title);
      if (path) setter(path);
    } catch (e: any) {
      setError(e.message || String(e));
    }
  };

  const handleVerifyDiff = async () => {
    if (!diffGenDir.trim() || !diffSampleDir.trim()) {
      setError(t(lang, 'errDiffFoldersRequired'));
      return;
    }
    setError(null);
    setDiffLoading(true);
    try {
      const res = await api.verifySample(diffGenDir.trim(), diffSampleDir.trim());
      setDiffResult(res);
    } catch (e: any) {
      setError(e.message || String(e));
    } finally {
      setDiffLoading(false);
    }
  };

  const shortcutHandlersRef = useRef({
    focusFilter: () => {},
    refresh: () => {},
  });
  shortcutHandlersRef.current = {
    focusFilter: () => {
      if (report && inFileFilterRef.current) {
        inFileFilterRef.current.focus();
        inFileFilterRef.current.select();
      } else {
        reportSearchRef.current?.focus();
      }
    },
    refresh: () => {
      if (!loadingList) void loadList(query, baseDir);
    },
  };

  useEffect(() => {
    if (shortcutsBlocked) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && !e.ctrlKey && !e.metaKey) {
        const keyLower = e.key.toLowerCase();
        if (keyLower === 'f') {
          e.preventDefault();
          shortcutHandlersRef.current.focusFilter();
        } else if (keyLower === 'r') {
          e.preventDefault();
          shortcutHandlersRef.current.refresh();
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
    <div className="stack">
      <div className="glass-card stack" style={{ gap: 10 }}>
        <div className="row-between">
          <div className="row" style={{ flex: 1, minWidth: 260 }}>
            <input
              ref={reportSearchRef}
              className="input mono"
              style={{ maxWidth: 280 }}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t(lang, 'searchReportPlaceholder')}
              onKeyDown={(e) => e.key === 'Enter' && void loadList(query, baseDir)}
            />
            <input
              className="input mono"
              style={{ maxWidth: 320 }}
              value={baseDir}
              onChange={(e) => setBaseDir(e.target.value)}
              placeholder={`(default: ${currentBaseDir || 'reports/'})`}
              onKeyDown={(e) => e.key === 'Enter' && void loadList(query, baseDir)}
            />
            {!lanMode && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => void browse((p) => { setBaseDir(p); void loadList(query, p); }, 'Select reports directory')}
              >
                <Folder size={14} />
                <span>{t(lang, 'browse')}</span>
              </button>
            )}
            <button
              type="button"
              className="btn btn-sm btn-primary"
              title={`${t(lang, 'refresh')} (Alt+R)`}
              onClick={() => void loadList(query, baseDir)}
              disabled={loadingList}
            >
              <RefreshCw size={14} />
              <span>{t(lang, 'refresh')}</span>
            </button>
          </div>
          <button
            type="button"
            className={`btn btn-sm ${showDiff ? 'btn-active' : ''}`}
            onClick={() => setShowDiff((v) => !v)}
          >
            <CheckCircle size={14} />
            <span>{t(lang, 'verifySample')}</span>
          </button>
        </div>

        {showDiff && (
          <div className="sub-card stack" style={{ gap: 10 }}>
            <div className="grid-2">
              <div>
                <label className="field-label">Generated Folder</label>
                <div className="row" style={{ flexWrap: 'nowrap' }}>
                  <input
                    className="input mono"
                    value={diffGenDir}
                    onChange={(e) => setDiffGenDir(e.target.value)}
                    placeholder="reports\SN_..."
                  />
                  {!lanMode && (
                    <button type="button" className="btn btn-sm" onClick={() => void browse(setDiffGenDir, 'Select generated folder')}>
                      {t(lang, 'browse')}
                    </button>
                  )}
                </div>
              </div>
              <div>
                <label className="field-label">{t(lang, 'sampleLabel')}</label>
                <div className="row" style={{ flexWrap: 'nowrap' }}>
                  <input
                    className="input mono"
                    value={diffSampleDir}
                    onChange={(e) => setDiffSampleDir(e.target.value)}
                    placeholder="D:\samples\..."
                  />
                  {!lanMode && (
                    <button type="button" className="btn btn-sm" onClick={() => void browse(setDiffSampleDir, 'Select golden sample')}>
                      {t(lang, 'browse')}
                    </button>
                  )}
                </div>
              </div>
            </div>
            <div className="row-between">
              <div className="muted" style={{ fontSize: '0.78rem' }}>
                {diffResult && (
                  <span className={`pill ${diffResult.all_matched ? 'pill-ok' : 'pill-err'}`}>
                    {diffResult.all_matched
                      ? `100% MATCH (${diffResult.matched_files}/${diffResult.total_files})`
                      : `DIFF FOUND (${diffResult.matched_files}/${diffResult.total_files})`}
                  </span>
                )}
              </div>
              <button type="button" className="btn btn-sm btn-primary" onClick={() => void handleVerifyDiff()} disabled={diffLoading}>
                <Search size={14} />
                <span>{diffLoading ? '...' : t(lang, 'verifySample')}</span>
              </button>
            </div>

            {diffResult && (
              <div className="stack" style={{ gap: 8 }}>
                {diffResult.files.map((f) => (
                  <div key={f.file} className="sub-card stack" style={{ gap: 6, background: 'var(--card-bg-solid)' }}>
                    <div className="row-between">
                      <div className="row">
                        <strong className="mono" style={{ fontSize: '0.8rem' }}>
                          {f.file}
                          {f.matched_file && f.matched_file !== f.file ? ` → ${f.matched_file}` : ''}
                        </strong>
                        {f.sha256 && <span className="pill pill-muted mono">{f.sha256.slice(0, 12)}</span>}
                        {f.line_ending_only_diff && <span className="pill pill-warn">CRLF/LF only</span>}
                      </div>
                      <span className={`pill ${f.match ? 'pill-ok' : 'pill-err'}`}>
                        {f.match ? 'MATCH' : f.missing ? 'MISSING' : f.reason || 'DIFF'}
                      </span>
                    </div>
                    {f.diff_lines.length > 0 && (
                      <pre className="code-viewer" style={{ maxHeight: 240 }}>
                        {f.diff_lines.map((ln, idx) => (
                          <span
                            key={idx}
                            className={
                              ln.startsWith('+')
                                ? 'diff-add'
                                : ln.startsWith('-')
                                  ? 'diff-del'
                                  : ln.startsWith('@@')
                                    ? 'diff-hdr'
                                    : ''
                            }
                          >
                            {ln}
                            {'\n'}
                          </span>
                        ))}
                      </pre>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {error && (
          <div className="alert alert-err">
            <span>{error}</span>
            <button type="button" className="btn btn-sm" onClick={() => setError(null)}>×</button>
          </div>
        )}
      </div>

      <div className="reports-layout">
        <div className="glass-card stack" style={{ gap: 8 }}>
          <div className="row-between">
            <strong style={{ fontSize: '0.84rem' }}>Folders ({folders.length})</strong>
            <span className="muted mono" style={{ fontSize: '0.72rem' }}>
              {rootFiles.length > 0 ? `+${rootFiles.length} root` : ''}
            </span>
          </div>
          <div className="report-tree">
            {folders.length === 0 && rootFiles.length === 0 && (
              <div className="muted" style={{ padding: 12 }}>{t(lang, 'noData')}</div>
            )}
            {folders.map((folder) => {
              const isOpen = expanded.has(folder.name);
              return (
                <div key={folder.name} className="stack" style={{ gap: 2 }}>
                  <button type="button" className="report-folder-btn" onClick={() => toggleFolder(folder)}>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {isOpen ? '▾ ' : '▸ '}
                      {folder.name}
                    </span>
                    <span className="pill pill-muted">{folder.file_count}</span>
                  </button>
                  {isOpen && (
                    <div className="stack" style={{ gap: 1 }}>
                      {folder.files.map((f) => {
                        const active = selectedFolder === folder.name && selectedFile === f.name;
                        return (
                          <button
                            key={f.name}
                            type="button"
                            className={`report-file-btn ${active ? 'active' : ''}`}
                            onClick={() => void openFile(folder.name, f.name)}
                          >
                            <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                              {f.name}
                            </span>
                            <span className="muted" style={{ fontSize: '0.68rem', marginLeft: 6 }}>
                              {formatBytes(f.size)}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}
            {rootFiles.length > 0 && (
              <div className="stack" style={{ gap: 2, marginTop: 6 }}>
                <div className="field-label" style={{ margin: '4px 0 2px' }}>Root Files</div>
                {rootFiles.map((f) => {
                  const active = selectedFolder === '' && selectedFile === f.name;
                  return (
                    <button
                      key={f.name}
                      type="button"
                      className={`report-file-btn ${active ? 'active' : ''}`}
                      style={{ paddingLeft: 8 }}
                      onClick={() => void openFile('', f.name)}
                    >
                      <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{f.name}</span>
                      <span className="muted" style={{ fontSize: '0.68rem' }}>{formatBytes(f.size)}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        <div className="glass-card stack" style={{ gap: 10 }}>
          {!report && !loadingFile ? (
            <div className="muted row" style={{ padding: 20 }}>
              <FileText size={16} />
              <span>{t(lang, 'selectReportHint')}</span>
            </div>
          ) : loadingFile ? (
            <div className="muted" style={{ padding: 20 }}>{t(lang, 'loadingContent')}</div>
          ) : report ? (
            <>
              <div className="row-between">
                <div className="row">
                  <strong className="mono">{report.folder ? `${report.folder}/` : ''}{report.file}</strong>
                  <span className="pill pill-info mono">{report.lines} lines</span>
                  <span className="pill pill-muted mono">{formatBytes(report.size)}</span>
                  <span className="pill pill-muted mono" title={report.sha256}>
                    SHA256: {report.sha256.slice(0, 12)}
                  </span>
                  {report.truncated && <span className="pill pill-warn">Truncated (&gt;5MB)</span>}
                </div>
                <div className="row">
                  <button
                    type="button"
                    className={`btn btn-sm ${syntaxOn ? 'btn-active' : ''}`}
                    onClick={() => setSyntaxOn((v) => !v)}
                  >
                    {syntaxOn ? t(lang, 'syntaxColor') : t(lang, 'syntaxPlain')}
                  </button>
                  <button
                    type="button"
                    className={`btn btn-sm ${wordWrap ? 'btn-active' : ''}`}
                    onClick={() => setWordWrap((v) => !v)}
                  >
                    {t(lang, 'wordWrap')}
                  </button>
                  <button type="button" className="btn btn-sm" onClick={() => void handleCopy()}>
                    {copied ? t(lang, 'copied') : t(lang, 'copy')}
                  </button>
                  {!lanMode && (
                    <button type="button" className="btn btn-sm" onClick={() => void handleOpenExplorer(report.path)}>
                      <Folder size={14} />
                      <span>{t(lang, 'openExplorer')}</span>
                    </button>
                  )}
                </div>
              </div>

              <input
                ref={inFileFilterRef}
                className="input mono"
                value={inFileFilter}
                onChange={(e) => setInFileFilter(e.target.value)}
                placeholder={t(lang, 'filterLinesPlaceholder')}
              />

              {syntaxOn ? (
                <div className={`log-viewer ${wordWrap ? 'wrap' : ''}`}>
                  {visibleLines.map((item) => {
                    const baseTokens = tokenizeLogLine(item.text, logKind, item.num);
                    const tokens = inFileFilter.trim()
                      ? applySearchHighlight(baseTokens, inFileFilter)
                      : baseTokens;
                    const errRow = isErrorLine(item.text, isErrSummary);
                    return (
                      <div key={item.num} className={`log-line ${errRow ? 'err-row' : ''}`}>
                        <span className="log-ln">{item.num}</span>
                        <span className="log-code">
                          {tokens.map((tok, tIdx) =>
                            tok.cls ? (
                              <span key={tIdx} className={tok.cls}>{tok.text}</span>
                            ) : (
                              tok.text
                            ),
                          )}
                        </span>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <pre className={`code-viewer ${wordWrap ? 'wrap' : ''}`}>{filteredContent}</pre>
              )}

              {hasMoreLines && (
                <div className="row-between sub-card" style={{ padding: '6px 12px' }}>
                  <span className="muted mono" style={{ fontSize: '0.75rem' }}>
                    {visibleLines.length.toLocaleString()} / {indexedLines.length.toLocaleString()} lines
                  </span>
                  <div className="row">
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => setVisibleLimit((v) => v + CHUNK_STEP_LINES)}
                    >
                      {t(lang, 'showMoreLines')}
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm btn-active"
                      onClick={() => setVisibleLimit(indexedLines.length)}
                    >
                      {t(lang, 'showAllLines')}
                    </button>
                  </div>
                </div>
              )}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
