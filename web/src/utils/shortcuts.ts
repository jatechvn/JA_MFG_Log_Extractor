import type { DictKey } from '../i18n/translations';

export function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true;
  if (target.isContentEditable) return true;
  return target.closest('[contenteditable="true"]') !== null;
}

export function matchesTokens(haystack: string, query: string): boolean {
  const trimmed = query.trim().toLowerCase();
  if (!trimmed) return true;
  const lower = haystack.toLowerCase();
  const tokens = trimmed.split(/\s+/);
  for (let i = 0; i < tokens.length; i += 1) {
    if (tokens[i] && !lower.includes(tokens[i])) return false;
  }
  return true;
}

export interface ShortcutItem {
  keys: string[];
  labelKey: DictKey;
}

export interface ShortcutGroup {
  titleKey: DictKey;
  items: ShortcutItem[];
}

export const SHORTCUT_GROUPS: ShortcutGroup[] = [
  {
    titleKey: 'shortcutsGlobal',
    items: [
      { keys: ['Ctrl', 'K'], labelKey: 'scPalette' },
      { keys: ['Alt', '1–5'], labelKey: 'scSwitchTabs' },
      { keys: ['Alt', 'M'], labelKey: 'scMes' },
      { keys: ['Alt', ','], labelKey: 'scSettings' },
      { keys: ['Alt', 'L'], labelKey: 'scLang' },
      { keys: ['Alt', 'T'], labelKey: 'scTheme' },
      { keys: ['Alt', 'P'], labelKey: 'scPerf' },
      { keys: ['?'], labelKey: 'scHelp' },
      { keys: ['Esc'], labelKey: 'scEsc' },
    ],
  },
  {
    titleKey: 'shortcutsRemoteFleet',
    items: [
      { keys: ['Ctrl', 'Enter'], labelKey: 'scSearch' },
      { keys: ['Alt', 'Enter'], labelKey: 'scExtract' },
      { keys: ['/', 'Alt+F'], labelKey: 'scFocusFilter' },
      { keys: ['Enter'], labelKey: 'scFilterEnter' },
      { keys: ['Esc'], labelKey: 'scFilterEsc' },
      { keys: ['Alt', 'D'], labelKey: 'scDownloadAll' },
      { keys: ['Alt', 'I'], labelKey: 'scMesLookup' },
      { keys: ['Alt', 'N'], labelKey: 'scAddRow' },
      { keys: ['Alt', 'X'], labelKey: 'scClearAll' },
      { keys: ['Alt', 'V'], labelKey: 'scPasteClip' },
    ],
  },
  {
    titleKey: 'shortcutsReports',
    items: [
      { keys: ['/', 'Alt+F'], labelKey: 'scReportsFilter' },
      { keys: ['Alt', 'R'], labelKey: 'scReportsRefresh' },
    ],
  },
];
