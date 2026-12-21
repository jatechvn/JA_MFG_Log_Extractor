import { Lang, t } from '../i18n/translations';
import { SHORTCUT_GROUPS } from '../utils/shortcuts';
import { Keyboard, X } from './Icons';

interface ShortcutsModalProps {
  open: boolean;
  lang: Lang;
  onClose: () => void;
}

export function ShortcutsModal({ open, lang, onClose }: ShortcutsModalProps) {
  if (!open) return null;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="modal-card"
        style={{ maxWidth: 720 }}
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label={t(lang, 'shortcutsTitle')}
      >
        <div className="modal-header">
          <div className="row" style={{ gap: 8 }}>
            <Keyboard size={18} />
            <strong>{t(lang, 'shortcutsTitle')}</strong>
          </div>
          <button
            type="button"
            className="btn btn-sm btn-icon"
            onClick={onClose}
            aria-label={t(lang, 'close')}
            title={`${t(lang, 'close')} (Esc)`}
          >
            <X size={14} />
          </button>
        </div>
        <div className="modal-body">
          <div className="shortcuts-grid">
            {SHORTCUT_GROUPS.map((group) => (
              <div key={group.titleKey} className="shortcuts-group">
                <div className="field-label" style={{ marginTop: 0 }}>{t(lang, group.titleKey)}</div>
                <div className="stack" style={{ gap: 6 }}>
                  {group.items.map((item) => (
                    <div key={`${group.titleKey}-${item.labelKey}`} className="shortcut-row">
                      <span className="shortcut-desc">{t(lang, item.labelKey)}</span>
                      <span className="shortcut-keys">
                        {item.keys.map((k, idx) => (
                          <span key={`${k}-${idx}`} className="row" style={{ gap: 3, flexWrap: 'nowrap' }}>
                            {idx > 0 && item.keys.length === 2 && (k === 'Alt+F' ? <span className="muted">/</span> : <span className="muted">+</span>)}
                            <kbd className="kbd-tag">{k}</kbd>
                          </span>
                        ))}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
