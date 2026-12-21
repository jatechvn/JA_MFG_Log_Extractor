import { useCallback, useEffect, useState } from 'react';
import { api, AuthState, HealthInfo, MesStatus, RemoteTargetRow, StationsPayload } from './services/api';
import { Lang, nextLang } from './i18n/translations';
import { HeaderBar, PerfMode, TabKey } from './ui/HeaderBar';
import { RemoteTab } from './ui/RemoteTab';
import { FleetTab } from './ui/FleetTab';
import { LocalBatchTab } from './ui/LocalBatchTab';
import { ReportsTab } from './ui/ReportsTab';
import { CycleTimeTab } from './ui/CycleTimeTab';
import { SettingsModal } from './ui/SettingsModal';
import { MesLoginModal } from './ui/MesLoginModal';
import { CommandPaletteModal } from './ui/CommandPaletteModal';
import { ShortcutsModal } from './ui/ShortcutsModal';
import { isEditableTarget } from './utils/shortcuts';

function detectInitialTheme(): 'light' | 'dark' {
  const saved = localStorage.getItem('ja_theme');
  if (saved === 'light' || saved === 'dark') return saved;
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function detectInitialLang(): Lang {
  const saved = localStorage.getItem('ja_lang');
  if (saved === 'vi' || saved === 'en' || saved === 'zh') return saved;
  return 'vi';
}

function detectInitialPerf(): PerfMode {
  const saved = localStorage.getItem('ja_perf');
  if (saved === 'lite' || saved === 'balanced') return saved;
  const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const lowCpu = typeof navigator.hardwareConcurrency === 'number' && navigator.hardwareConcurrency <= 2;
  return reduced || lowCpu ? 'lite' : 'balanced';
}

const VALID_TABS: TabKey[] = ['remote', 'fleet', 'local', 'reports', 'cycle'];

function detectInitialTab(): TabKey {
  try {
    const saved = localStorage.getItem('ja_active_tab');
    if (saved && VALID_TABS.includes(saved as TabKey)) return saved as TabKey;
  } catch {
    // ignore storage errors
  }
  return 'remote';
}

function loadInitialRemoteState(): { rows: RemoteTargetRow[]; activeRowId: string } {
  const fallback = { rows: [{ id: 'row-1', ip: '', sn: '' }], activeRowId: 'row-1' };
  try {
    const raw = localStorage.getItem('ja_remote_rows_v1');
    if (!raw) return fallback;
    const parsed = JSON.parse(raw);
    if (!parsed || !Array.isArray(parsed.rows) || parsed.rows.length === 0) return fallback;
    const cleanRows: RemoteTargetRow[] = parsed.rows
      .slice(0, 100)
      .filter((r: any) => r && typeof r.id === 'string' && typeof r.ip === 'string' && typeof r.sn === 'string')
      .map((r: any) => ({ id: r.id, ip: r.ip, sn: r.sn }));
    if (cleanRows.length === 0) return fallback;
    const activeId =
      typeof parsed.activeRowId === 'string' && cleanRows.some((r) => r.id === parsed.activeRowId)
        ? parsed.activeRowId
        : cleanRows[0].id;
    return { rows: cleanRows, activeRowId: activeId };
  } catch {
    return fallback;
  }
}

export function App() {
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [auth, setAuth] = useState<AuthState>({ authenticated: false, role: 'viewer', username: '' });
  const [mesStatus, setMesStatus] = useState<MesStatus | null>(null);
  const [stations, setStations] = useState<StationsPayload | null>(null);
  const [activeTab, setActiveTab] = useState<TabKey>(detectInitialTab);

  const [lang, setLang] = useState<Lang>(detectInitialLang);
  const [theme, setTheme] = useState<'light' | 'dark'>(detectInitialTheme);
  const [perf, setPerf] = useState<PerfMode>(detectInitialPerf);

  const [initialRemote] = useState(loadInitialRemoteState);
  const [rows, setRows] = useState<RemoteTargetRow[]>(initialRemote.rows);
  const [activeRowId, setActiveRowId] = useState<string>(initialRemote.activeRowId);
  const [reportTargetFolder, setReportTargetFolder] = useState<string | undefined>(undefined);

  const [paletteOpen, setPaletteOpen] = useState(false);
  const [mesOpen, setMesOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const anyModalOpen = paletteOpen || mesOpen || settingsOpen || shortcutsOpen;

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('ja_theme', theme);
  }, [theme]);

  useEffect(() => {
    document.documentElement.dataset.perf = perf;
    localStorage.setItem('ja_perf', perf);
  }, [perf]);

  useEffect(() => {
    document.documentElement.lang = lang;
    localStorage.setItem('ja_lang', lang);
  }, [lang]);

  useEffect(() => {
    try {
      localStorage.setItem('ja_active_tab', activeTab);
    } catch {
      // ignore storage errors
    }
  }, [activeTab]);

  useEffect(() => {
    try {
      localStorage.setItem('ja_remote_rows_v1', JSON.stringify({ rows, activeRowId }));
    } catch {
      // ignore storage errors
    }
  }, [rows, activeRowId]);

  useEffect(() => {
    void api.health().then((h) => {
      setHealth(h);
      setAuth({
        authenticated: Boolean(h.authenticated),
        role: h.role === 'admin' ? 'admin' : 'viewer',
        username: h.username || '',
      });
    }).catch(() => {});
    void api.stations().then(setStations).catch(() => {});
    void api.mesStatus().then(setMesStatus).catch(() => {});
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((v) => {
          const next = !v;
          if (next) {
            setMesOpen(false);
            setSettingsOpen(false);
            setShortcutsOpen(false);
          }
          return next;
        });
        return;
      }

      if (e.key === 'Escape') {
        if (anyModalOpen) {
          e.preventDefault();
          setPaletteOpen(false);
          setMesOpen(false);
          setSettingsOpen(false);
          setShortcutsOpen(false);
        }
        return;
      }

      if (e.altKey && !e.ctrlKey && !e.metaKey) {
        const digitMatch = /^Digit([1-5])$/.exec(e.code || '');
        const digitKey = digitMatch ? Number(digitMatch[1]) : (e.key >= '1' && e.key <= '5' ? Number(e.key) : 0);
        if (digitKey >= 1 && digitKey <= 5) {
          if (!anyModalOpen) {
            e.preventDefault();
            setActiveTab(VALID_TABS[digitKey - 1]);
          }
          return;
        }
        const keyLower = e.key.toLowerCase();
        if (keyLower === 'm') {
          e.preventDefault();
          setMesOpen((v) => {
            const next = !v;
            if (next) {
              setPaletteOpen(false);
              setSettingsOpen(false);
              setShortcutsOpen(false);
            }
            return next;
          });
          return;
        }
        if (e.key === ',') {
          e.preventDefault();
          setSettingsOpen((v) => {
            const next = !v;
            if (next) {
              setPaletteOpen(false);
              setMesOpen(false);
              setShortcutsOpen(false);
            }
            return next;
          });
          return;
        }
        if (keyLower === 'l') {
          e.preventDefault();
          setLang((l) => nextLang(l));
          return;
        }
        if (keyLower === 't') {
          e.preventDefault();
          setTheme((t) => (t === 'dark' ? 'light' : 'dark'));
          return;
        }
        if (keyLower === 'p') {
          e.preventDefault();
          setPerf((p) => (p === 'lite' ? 'balanced' : 'lite'));
          return;
        }
      }

      if (e.key === '?' && !e.ctrlKey && !e.metaKey && !e.altKey && !isEditableTarget(e.target)) {
        if (!paletteOpen && !mesOpen && !settingsOpen) {
          e.preventDefault();
          setShortcutsOpen((v) => !v);
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [anyModalOpen, paletteOpen, mesOpen, settingsOpen]);

  const handleOpenReportFolder = useCallback((folderName: string) => {
    setReportTargetFolder(folderName || undefined);
    setActiveTab('reports');
  }, []);

  const handleSelectHistory = useCallback((histIp: string, histSn: string) => {
    setRows((prev) => {
      const targetId = prev.some((r) => r.id === activeRowId) ? activeRowId : prev[0].id;
      return prev.map((r) =>
        r.id === targetId
          ? { ...r, ip: histIp || r.ip, sn: histSn || r.sn }
          : r,
      );
    });
    setActiveTab('remote');
    setSettingsOpen(false);
  }, [activeRowId]);

  const handleAuthChanged = useCallback((nextAuth: AuthState) => {
    setAuth(nextAuth);
    void api.mesStatus().then(setMesStatus).catch(() => {});
  }, []);

  const handleLogout = useCallback(async () => {
    try {
      await api.authLogout();
    } finally {
      handleAuthChanged({ authenticated: false, role: 'viewer', username: '' });
    }
  }, [handleAuthChanged]);

  const lanMode = Boolean(health?.lan_mode);
  const publicLan = Boolean(health?.public_lan);
  const lanUrls = health?.lan_urls || [];

  return (
    <div className="app-shell">
      <HeaderBar
        version={health?.version || '...'}
        lanMode={lanMode}
        publicLan={publicLan}
        lanUrls={lanUrls}
        auth={auth}
        mesStatus={mesStatus}
        lang={lang}
        theme={theme}
        perf={perf}
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        onChangeLang={setLang}
        onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
        onTogglePerf={() => setPerf((p) => (p === 'lite' ? 'balanced' : 'lite'))}
        onOpenPalette={() => setPaletteOpen(true)}
        onOpenMes={() => setMesOpen(true)}
        onOpenSettings={() => setSettingsOpen(true)}
        onLogout={() => void handleLogout()}
      />

      <main>
        {activeTab === 'remote' && (
          <RemoteTab
            lang={lang}
            lanMode={lanMode}
            mesStatus={mesStatus}
            stations={stations}
            rows={rows}
            activeRowId={activeRowId}
            shortcutsBlocked={anyModalOpen}
            onChangeRows={setRows}
            onChangeActiveRowId={setActiveRowId}
            onOpenMes={() => setMesOpen(true)}
            onOpenReportFolder={handleOpenReportFolder}
          />
        )}
        {activeTab === 'fleet' && (
          <FleetTab lang={lang} shortcutsBlocked={anyModalOpen} onOpenReportFolder={handleOpenReportFolder} />
        )}
        {activeTab === 'local' && (
          <LocalBatchTab lang={lang} lanMode={lanMode} onOpenReportFolder={handleOpenReportFolder} />
        )}
        {activeTab === 'reports' && (
          <ReportsTab lang={lang} lanMode={lanMode} shortcutsBlocked={anyModalOpen} initialFolder={reportTargetFolder} />
        )}
        {activeTab === 'cycle' && (
          <CycleTimeTab lang={lang} lanMode={lanMode} onOpenReportFolder={handleOpenReportFolder} />
        )}
      </main>

      <SettingsModal
        open={settingsOpen}
        lang={lang}
        auth={auth}
        lanUrls={lanUrls}
        onClose={() => setSettingsOpen(false)}
        onAuthChanged={handleAuthChanged}
        onSelectHistory={handleSelectHistory}
      />

      <MesLoginModal
        open={mesOpen}
        lang={lang}
        mesStatus={mesStatus}
        onClose={() => setMesOpen(false)}
        onStatusChanged={setMesStatus}
        onOpenAdminSettings={() => setSettingsOpen(true)}
      />

      <CommandPaletteModal
        open={paletteOpen}
        lang={lang}
        onClose={() => setPaletteOpen(false)}
        onSelectTab={setActiveTab}
        onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
        onTogglePerf={() => setPerf((p) => (p === 'lite' ? 'balanced' : 'lite'))}
        onCycleLang={() => setLang((l) => nextLang(l))}
        onOpenMes={() => setMesOpen(true)}
        onOpenSettings={() => setSettingsOpen(true)}
        onOpenShortcuts={() => setShortcutsOpen(true)}
      />

      <ShortcutsModal
        open={shortcutsOpen}
        lang={lang}
        onClose={() => setShortcutsOpen(false)}
      />
    </div>
  );
}
