import { useEffect, useState } from 'react';
import { Lang, t } from '../i18n/translations';
import { TabKey } from './HeaderBar';
import { Clock, FileText, Folder, Globe, Radar, Search, Server, Settings, Sun, X, Zap } from './Icons';

interface CommandPaletteModalProps {
  open: boolean;
  lang: Lang;
  onClose: () => void;
  onSelectTab: (tab: TabKey) => void;
  onToggleTheme: () => void;
  onTogglePerf: () => void;
  onCycleLang: () => void;
  onOpenSettings: () => void;
}

export function CommandPaletteModal({
  open,
  lang,
  onClose,
  onSelectTab,
  onToggleTheme,
  onTogglePerf,
  onCycleLang,
  onOpenSettings,
}: CommandPaletteModalProps) {
  const [query, setQuery] = useState('');

  useEffect(() => {
    if (open) setQuery('');
  }, [open]);

  if (!open) return null;

  const actions = [
    { id: 'remote', label: t(lang, 'tabRemote'), hint: 'Tab 1', Icon: Server, run: () => onSelectTab('remote') },
    { id: 'fleet', label: t(lang, 'tabFleet'), hint: 'Tab 2', Icon: Radar, run: () => onSelectTab('fleet') },
    { id: 'local', label: t(lang, 'tabLocal'), hint: 'Tab 3', Icon: Folder, run: () => onSelectTab('local') },
    { id: 'reports', label: t(lang, 'tabReports'), hint: 'Tab 4', Icon: FileText, run: () => onSelectTab('reports') },
    { id: 'cycle', label: t(lang, 'tabCycle'), hint: 'Tab 5', Icon: Clock, run: () => onSelectTab('cycle') },
    { id: 'theme', label: 'Toggle Light / Dark Theme', hint: 'UI', Icon: Sun, run: onToggleTheme },
    { id: 'perf', label: 'Toggle Lite / Smooth Mode', hint: 'Perf', Icon: Zap, run: onTogglePerf },
    { id: 'lang', label: `Switch Language (${lang.toUpperCase()})`, hint: 'VI/EN/ZH', Icon: Globe, run: onCycleLang },
    { id: 'settings', label: t(lang, 'settings'), hint: 'Config/PN', Icon: Settings, run: onOpenSettings },
  ];

  const q = query.trim().toLowerCase();
  const filtered = q
    ? actions.filter((a) => a.label.toLowerCase().includes(q) || a.hint.toLowerCase().includes(q) || a.id.includes(q))
    : actions;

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
            onChange={(e) => setQuery(e.target.value)}
            placeholder={`${t(lang, 'palette')}...`}
          />
          <button type="button" className="btn btn-sm" onClick={onClose}>
            <X size={14} />
          </button>
        </div>
        <div style={{ maxHeight: 360, overflowY: 'auto' }}>
          {filtered.length === 0 ? (
            <div className="muted" style={{ padding: 16 }}>{t(lang, 'noData')}</div>
          ) : (
            filtered.map(({ id, label, hint, Icon, run }) => (
              <button
                key={id}
                type="button"
                className="palette-item"
                onClick={() => {
                  run();
                  onClose();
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
