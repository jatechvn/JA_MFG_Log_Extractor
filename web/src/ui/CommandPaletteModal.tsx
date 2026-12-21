import { useEffect, useState } from 'react';
import { Lang, t } from '../i18n/translations';
import { TabKey } from './HeaderBar';
import { Clock, Cloud, FileText, Folder, Globe, Keyboard, Radar, Search, Server, Settings, Sun, X, Zap } from './Icons';

interface CommandPaletteModalProps {
  open: boolean;
  lang: Lang;
  onClose: () => void;
  onSelectTab: (tab: TabKey) => void;
  onToggleTheme: () => void;
  onTogglePerf: () => void;
  onCycleLang: () => void;
  onOpenMes: () => void;
  onOpenSettings: () => void;
  onOpenShortcuts: () => void;
}

export function CommandPaletteModal({
  open,
  lang,
  onClose,
  onSelectTab,
  onToggleTheme,
  onTogglePerf,
  onCycleLang,
  onOpenMes,
  onOpenSettings,
  onOpenShortcuts,
}: CommandPaletteModalProps) {
  const [query, setQuery] = useState('');
  const [activeIdx, setActiveIdx] = useState(0);

  useEffect(() => {
    if (open) {
      setQuery('');
      setActiveIdx(0);
    }
  }, [open]);

  if (!open) return null;

  const actions = [
    { id: 'remote', label: t(lang, 'tabRemote'), hint: 'Alt+1', Icon: Server, run: () => onSelectTab('remote') },
    { id: 'fleet', label: t(lang, 'tabFleet'), hint: 'Alt+2', Icon: Radar, run: () => onSelectTab('fleet') },
    { id: 'local', label: t(lang, 'tabLocal'), hint: 'Alt+3', Icon: Folder, run: () => onSelectTab('local') },
    { id: 'reports', label: t(lang, 'tabReports'), hint: 'Alt+4', Icon: FileText, run: () => onSelectTab('reports') },
    { id: 'cycle', label: t(lang, 'tabCycle'), hint: 'Alt+5', Icon: Clock, run: () => onSelectTab('cycle') },
    { id: 'mes', label: t(lang, 'mesTitle'), hint: 'Alt+M', Icon: Cloud, run: onOpenMes },
    { id: 'theme', label: t(lang, 'scToggleThemeLabel'), hint: 'Alt+T', Icon: Sun, run: onToggleTheme },
    { id: 'perf', label: t(lang, 'scTogglePerfLabel'), hint: 'Alt+P', Icon: Zap, run: onTogglePerf },
    { id: 'lang', label: `${t(lang, 'scSwitchLangLabel')} (${lang.toUpperCase()})`, hint: 'Alt+L', Icon: Globe, run: onCycleLang },
    { id: 'settings', label: t(lang, 'settings'), hint: 'Alt+,', Icon: Settings, run: onOpenSettings },
    { id: 'shortcuts', label: t(lang, 'shortcutsTitle'), hint: '?', Icon: Keyboard, run: onOpenShortcuts },
  ];

  const q = query.trim().toLowerCase();
  const filtered = q
    ? actions.filter((a) => a.label.toLowerCase().includes(q) || a.hint.toLowerCase().includes(q) || a.id.includes(q))
    : actions;

  const safeIdx = filtered.length > 0 ? Math.min(activeIdx, filtered.length - 1) : 0;

  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (filtered.length > 0) setActiveIdx((prev) => (prev + 1) % filtered.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (filtered.length > 0) setActiveIdx((prev) => (prev - 1 + filtered.length) % filtered.length);
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const target = filtered[safeIdx];
      if (target) {
        onClose();
        target.run();
      }
    }
  };

  return (
    <div className="palette-overlay" onClick={onClose}>
      <div className="palette-card" onClick={(e) => e.stopPropagation()}>
        <div className="row" style={{ padding: '10px 14px', borderBottom: '1px solid var(--card-border)', flexWrap: 'nowrap' }}>
          <Search size={15} />
          <input
            autoFocus
            className="input"
            style={{ border: 'none', padding: '4px 6px', background: 'transparent' }}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActiveIdx(0);
            }}
            onKeyDown={handleInputKeyDown}
            placeholder={`${t(lang, 'palette')}...`}
          />
          <button type="button" className="btn btn-sm" onClick={onClose} title={`${t(lang, 'close')} (Esc)`}>
            <X size={14} />
          </button>
        </div>
        <div style={{ maxHeight: 360, overflowY: 'auto' }}>
          {filtered.length === 0 ? (
            <div className="muted" style={{ padding: 16 }}>{t(lang, 'noData')}</div>
          ) : (
            filtered.map(({ id, label, hint, Icon, run }, idx) => (
              <button
                key={id}
                type="button"
                className={`palette-item ${idx === safeIdx ? 'active' : ''}`}
                onMouseEnter={() => setActiveIdx(idx)}
                onClick={() => {
                  onClose();
                  run();
                }}
              >
                <span className="row" style={{ gap: 10 }}>
                  <Icon size={15} />
                  <span>{label}</span>
                </span>
                <span className="kbd-tag">{hint}</span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
