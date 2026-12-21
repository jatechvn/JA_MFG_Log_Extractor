import { useCallback, useLayoutEffect, useRef, useState } from 'react';
import type { AuthState, MesStatus } from '../services/api';
import { Clock, Cloud, FileText, Folder, Globe, LogOut, Moon, Radar, Search, Server, Settings, ShieldCheck, Sun, Zap } from './Icons';
import { Lang, nextLang, t } from '../i18n/translations';

export type TabKey = 'remote' | 'fleet' | 'local' | 'reports' | 'cycle';
export type PerfMode = 'balanced' | 'lite';

interface HeaderBarProps {
  version: string;
  lanMode: boolean;
  publicLan: boolean;
  lanUrls: string[];
  auth: AuthState;
  mesStatus: MesStatus | null;
  lang: Lang;
  theme: 'light' | 'dark';
  perf: PerfMode;
  activeTab: TabKey;
  onSelectTab: (tab: TabKey) => void;
  onChangeLang: (lang: Lang) => void;
  onToggleTheme: () => void;
  onTogglePerf: () => void;
  onOpenPalette: () => void;
  onOpenMes: () => void;
  onOpenSettings: () => void;
  onLogout: () => void;
}

const TABS: Array<{ id: TabKey; labelKey: 'tabRemote' | 'tabFleet' | 'tabLocal' | 'tabReports' | 'tabCycle'; Icon: typeof Server }> = [
  { id: 'remote', labelKey: 'tabRemote', Icon: Server },
  { id: 'fleet', labelKey: 'tabFleet', Icon: Radar },
  { id: 'local', labelKey: 'tabLocal', Icon: Folder },
  { id: 'reports', labelKey: 'tabReports', Icon: FileText },
  { id: 'cycle', labelKey: 'tabCycle', Icon: Clock },
];

export function HeaderBar({
  version,
  lanMode,
  publicLan,
  lanUrls,
  auth,
  mesStatus,
  lang,
  theme,
  perf,
  activeTab,
  onSelectTab,
  onChangeLang,
  onToggleTheme,
  onTogglePerf,
  onOpenPalette,
  onOpenMes,
  onOpenSettings,
  onLogout,
}: HeaderBarProps) {
  const [pillPos, setPillPos] = useState({ left: 0, width: 0, ready: false });
  const [copiedLan, setCopiedLan] = useState(false);
  const tabRefs = useRef<Record<TabKey, HTMLButtonElement | null>>({
    remote: null,
    fleet: null,
    local: null,
    reports: null,
    cycle: null,
  });

  const measure = useCallback(() => {
    const btn = tabRefs.current[activeTab];
    if (!btn) return;
    setPillPos({ left: btn.offsetLeft, width: btn.offsetWidth, ready: true });
  }, [activeTab]);

  useLayoutEffect(() => {
    measure();
    let rafId = 0;
    const onResize = () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      rafId = window.requestAnimationFrame(() => {
        rafId = 0;
        measure();
      });
    };
    window.addEventListener('resize', onResize);
    return () => {
      window.removeEventListener('resize', onResize);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [measure, lang]);

  const primaryLan = lanUrls[0]?.replace(/^https?:\/\//, '').replace(/\/$/, '') || '';

  return (
    <header className="top-header">
      <div className="top-header-inner">
        <div
          className="brand-group"
          role="button"
          tabIndex={0}
          aria-label="MFG Log Extractor"
          onClick={() => onSelectTab('remote')}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') onSelectTab('remote');
          }}
        >
          <img src="/logo.png" alt="JA" className="brand-mark" />
          <div className="brand-text brand-expand-label">
            <div className="brand-title">
              <span>MFG Log Extractor</span>
              <span className="pill pill-info mono" style={{ padding: '1px 6px', fontSize: '0.67rem' }}>
                v{version}
              </span>
            </div>
            <div className="brand-sub">
              {publicLan && primaryLan ? (
                <button
                  type="button"
                  className="pill pill-ok mono brand-lan-pill"
                  title={`Click to copy: ${lanUrls.join(', ')}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    void navigator.clipboard?.writeText(lanUrls[0]).then(() => {
                      setCopiedLan(true);
                      setTimeout(() => setCopiedLan(false), 1600);
                    });
                  }}
                >
                  {copiedLan ? t(lang, 'copied') : `LAN • ${primaryLan}`}
                </button>
              ) : (
                <span className={`pill ${lanMode ? 'pill-warn' : 'pill-ok'}`} style={{ padding: '1px 6px', fontSize: '0.67rem' }}>
                  {lanMode ? t(lang, 'lanBadge') : t(lang, 'localBadge')}
                </span>
              )}
            </div>
          </div>
        </div>

        <nav className="nav-tabs-wrapper" aria-label="Main navigation">
          {pillPos.ready && (
            <div
              className="nav-pill-indicator"
              style={{ width: `${pillPos.width}px`, transform: `translateX(${pillPos.left}px)` }}
            />
          )}
          {TABS.map(({ id, labelKey, Icon }, idx) => {
            const label = t(lang, labelKey);
            return (
              <button
                key={id}
                ref={(el) => { tabRefs.current[id] = el; }}
                className={`nav-tab-btn ${activeTab === id ? 'active' : ''}`}
                onClick={() => onSelectTab(id)}
                title={`${label} (Alt+${idx + 1})`}
                aria-label={label}
                type="button"
              >
                <Icon size={15} />
                <span className="nav-tab-label">{label}</span>
              </button>
            );
          })}
        </nav>

        <div className="header-actions">
          <button
            className="btn btn-sm expand-btn"
            onClick={onOpenPalette}
            title={`${t(lang, 'palette')} (Ctrl+K)`}
            aria-label={t(lang, 'palette')}
            type="button"
          >
            <Search size={14} />
            <span className="expand-label">
              <span className="kbd-tag">Ctrl+K</span>
            </span>
          </button>
          <button
            className={`btn btn-sm expand-btn ${perf === 'lite' ? 'btn-active' : ''}`}
            onClick={onTogglePerf}
            title={`${perf === 'lite' ? t(lang, 'liteOn') : t(lang, 'liteOff')} (Alt+P)`}
            aria-label="Toggle Lite Performance Mode"
            type="button"
          >
            <Zap size={14} />
            <span className="expand-label">{perf === 'lite' ? t(lang, 'liteOn') : t(lang, 'liteOff')}</span>
          </button>
          <button
            className="btn btn-sm expand-btn"
            onClick={() => onChangeLang(nextLang(lang))}
            title={`Language: ${lang.toUpperCase()} (Alt+L)`}
            aria-label={`Language: ${lang.toUpperCase()}`}
            type="button"
          >
            <Globe size={14} />
            <span className="expand-label mono">{lang.toUpperCase()}</span>
          </button>
          <button
            className="btn btn-sm"
            onClick={onToggleTheme}
            title="Toggle Theme (Alt+T)"
            aria-label="Toggle Theme"
            type="button"
          >
            {theme === 'dark' ? <Sun size={14} /> : <Moon size={14} />}
          </button>
          <button
            className={`btn btn-sm expand-btn ${mesStatus?.logged_in ? 'btn-active' : ''}`}
            onClick={onOpenMes}
            title={
              mesStatus?.logged_in
                ? `${t(lang, 'mesLoggedIn')}: ${mesStatus.account || mesStatus.username} (Alt+M)`
                : `${t(lang, 'mesLogin')} (Alt+M)`
            }
            aria-label={t(lang, 'mesTitle')}
            type="button"
          >
            <Cloud size={14} />
            <span className="expand-label mono">
              {mesStatus?.logged_in
                ? `MES • ${(mesStatus.account || mesStatus.username || 'OK').slice(0, 12)}`
                : 'MES'}
            </span>
          </button>
          {auth.authenticated && (
            <>
              <button
                className="btn btn-sm btn-active expand-btn"
                onClick={onOpenSettings}
                title={`${t(lang, 'adminBadge')}: ${auth.username}`}
                aria-label={`${t(lang, 'adminBadge')}: ${auth.username}`}
                type="button"
              >
                <ShieldCheck size={14} />
                <span className="expand-label mono">{auth.username}</span>
              </button>
              <button
                className="btn btn-sm btn-danger"
                onClick={onLogout}
                title={t(lang, 'adminLogout')}
                aria-label={t(lang, 'adminLogout')}
                type="button"
              >
                <LogOut size={14} />
              </button>
            </>
          )}
          <button
            className="btn btn-sm"
            onClick={onOpenSettings}
            title={`${t(lang, 'settings')} (Alt+,)`}
            aria-label={t(lang, 'settings')}
            type="button"
          >
            <Settings size={14} />
          </button>
        </div>
      </div>
    </header>
  );
}
