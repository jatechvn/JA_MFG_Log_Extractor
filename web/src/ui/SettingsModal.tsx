import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, ApiError, AuthState, CatalogItem } from '../services/api';
import { Lang, t } from '../i18n/translations';
import { Lock, LogOut, ShieldCheck, X } from './Icons';

interface SettingsModalProps {
  open: boolean;
  lang: Lang;
  auth: AuthState;
  lanUrls: string[];
  onClose: () => void;
  onAuthChanged: (auth: AuthState) => void;
  onSelectHistory: (ip: string, sn: string) => void;
}

type SubTab = 'config' | 'history' | 'catalog';

interface HistoryData {
  recent_ips: string[];
  recent_sns: string[];
  last_target_path: string;
  updated_at: string;
}

export function SettingsModal({
  open,
  lang,
  auth,
  lanUrls,
  onClose,
  onAuthChanged,
  onSelectHistory,
}: SettingsModalProps) {
  const [subTab, setSubTab] = useState<SubTab>('config');
  const [configPath, setConfigPath] = useState('');
  const [settings, setSettings] = useState<Record<string, any> | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);

  const [loginUser, setLoginUser] = useState('FT');
  const [loginPass, setLoginPass] = useState('');
  const [loginLoading, setLoginLoading] = useState(false);

  const [history, setHistory] = useState<HistoryData | null>(null);
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [catQuery, setCatQuery] = useState('');
  const [error, setError] = useState<string | null>(null);

  const loadConfig = useCallback(async () => {
    try {
      const res = await api.getConfig();
      setConfigPath(res.config_path);
      setSettings(res.settings);
    } catch (e: any) {
      if (e instanceof ApiError && e.status === 401) {
        setSettings(null);
        onAuthChanged({ authenticated: false, role: 'viewer', username: '' });
      } else {
        setError(e.message || String(e));
      }
    }
  }, [onAuthChanged]);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setSaveMsg(null);
    setLoginPass('');
    void api
      .history()
      .then((res) => setHistory(res.history))
      .catch(() => {});
    void api
      .catalog()
      .then((res) => setCatalog(res.items || []))
      .catch(() => {});
    if (auth.authenticated) {
      void loadConfig();
    } else {
      setSettings(null);
    }
  }, [open, auth.authenticated, loadConfig]);

  const filteredCatalog = useMemo(() => {
    const q = catQuery.trim().toLowerCase();
    if (!q) return catalog;
    return catalog.filter(
      (c) =>
        c.pn.toLowerCase().includes(q) ||
        c.unit_type.toLowerCase().includes(q) ||
        c.family.toLowerCase().includes(q) ||
        c.description.toLowerCase().includes(q) ||
        c.aliases.some((a) => a.toLowerCase().includes(q)),
    );
  }, [catalog, catQuery]);

  if (!open) return null;

  const updateField = (section: string, key: string, value: any) => {
    setSettings((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        [section]: {
          ...(prev[section] || {}),
          [key]: value,
        },
      };
    });
  };

  const handleLogin = async () => {
    setError(null);
    setSaveMsg(null);
    setLoginLoading(true);
    try {
      const res = await api.authLogin(loginUser.trim(), loginPass);
      setLoginPass('');
      onAuthChanged({ authenticated: true, role: 'admin', username: res.username });
    } catch (e: any) {
      setError(e.message || String(e));
    } finally {
      setLoginLoading(false);
    }
  };

  const handleLogout = async () => {
    setError(null);
    setSaveMsg(null);
    try {
      await api.authLogout();
    } finally {
      setSettings(null);
      onAuthChanged({ authenticated: false, role: 'viewer', username: '' });
    }
  };

  const handleSave = async () => {
    if (!settings) return;
    setSaving(true);
    setError(null);
    setSaveMsg(null);
    try {
      const res = await api.updateConfig(settings);
      setSettings(res.settings);
      setSaveMsg(t(lang, 'saved'));
    } catch (e: any) {
      if (e instanceof ApiError && e.status === 401) {
        setSettings(null);
        onAuthChanged({ authenticated: false, role: 'viewer', username: '' });
      }
      setError(e.message || String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div className="row">
            <strong style={{ fontSize: '1rem' }}>{t(lang, 'settings')}</strong>
            <div className="row" style={{ marginLeft: 10 }}>
              <button
                type="button"
                className={`btn btn-sm ${subTab === 'config' ? 'btn-active' : ''}`}
                onClick={() => setSubTab('config')}
              >
                {auth.authenticated ? <ShieldCheck size={13} /> : <Lock size={13} />}
                <span>{t(lang, 'cfgTab')}</span>
              </button>
              <button
                type="button"
                className={`btn btn-sm ${subTab === 'history' ? 'btn-active' : ''}`}
                onClick={() => setSubTab('history')}
              >
                {t(lang, 'histTab')}
              </button>
              <button
                type="button"
                className={`btn btn-sm ${subTab === 'catalog' ? 'btn-active' : ''}`}
                onClick={() => setSubTab('catalog')}
              >
                {t(lang, 'catTab')} ({catalog.length})
              </button>
            </div>
          </div>
          <button type="button" className="btn btn-sm" onClick={onClose} aria-label={t(lang, 'close')}>
            <X size={15} />
          </button>
        </div>

        <div className="modal-body stack">
          {error && (
            <div className="alert alert-err">
              <span>{error}</span>
              <button type="button" className="btn btn-sm" onClick={() => setError(null)}>×</button>
            </div>
          )}
          {saveMsg && <div className="alert alert-ok"><span>{saveMsg}</span></div>}

          {subTab === 'config' && !auth.authenticated && (
            <div className="sub-card stack" style={{ maxWidth: 420, margin: '12px auto', width: '100%' }}>
              <div className="row">
                <Lock size={16} />
                <strong style={{ fontSize: '0.94rem' }}>{t(lang, 'adminLogin')}</strong>
              </div>
              <div className="muted" style={{ fontSize: '0.8rem' }}>{t(lang, 'adminOnlyHint')}</div>
              <div>
                <label className="field-label">{t(lang, 'usernameLabel')}</label>
                <input
                  className="input mono"
                  value={loginUser}
                  onChange={(e) => setLoginUser(e.target.value)}
                  autoComplete="username"
                  onKeyDown={(e) => e.key === 'Enter' && void handleLogin()}
                />
              </div>
              <div>
                <label className="field-label">{t(lang, 'passwordLabel')}</label>
                <input
                  type="password"
                  className="input mono"
                  autoFocus
                  value={loginPass}
                  onChange={(e) => setLoginPass(e.target.value)}
                  autoComplete="current-password"
                  onKeyDown={(e) => e.key === 'Enter' && void handleLogin()}
                />
              </div>
              <div className="row" style={{ justifyContent: 'flex-end' }}>
                <button type="button" className="btn" onClick={onClose}>{t(lang, 'close')}</button>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={loginLoading || !loginUser.trim() || !loginPass}
                  onClick={() => void handleLogin()}
                >
                  {loginLoading ? '...' : t(lang, 'loginBtn')}
                </button>
              </div>
            </div>
          )}

          {subTab === 'config' && auth.authenticated && settings && (
            <div className="stack">
              <div className="row-between">
                <div className="row">
                  <span className="pill pill-ok">
                    <ShieldCheck size={13} />
                    <span>{t(lang, 'adminBadge')}: {auth.username}</span>
                  </span>
                  {configPath && (
                    <span className="muted mono" style={{ fontSize: '0.73rem' }}>{configPath}</span>
                  )}
                </div>
                <button type="button" className="btn btn-sm btn-danger" onClick={() => void handleLogout()}>
                  <LogOut size={13} />
                  <span>{t(lang, 'adminLogout')}</span>
                </button>
              </div>

              <div className="sub-card stack" style={{ gap: 10 }}>
                <div className="row-between">
                  <strong style={{ fontSize: '0.84rem' }}>{t(lang, 'webAdminSection')}</strong>
                  {settings.web_admin?.has_password && <span className="pill pill-ok">Saved password</span>}
                </div>
                <div className="grid-2">
                  <div>
                    <label className="field-label">{t(lang, 'usernameLabel')}</label>
                    <input
                      className="input mono"
                      value={settings.web_admin?.username ?? 'FT'}
                      onChange={(e) => updateField('web_admin', 'username', e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="field-label">Port</label>
                    <input
                      type="number"
                      className="input mono"
                      value={settings.web_admin?.port ?? 8765}
                      onChange={(e) => updateField('web_admin', 'port', Number(e.target.value) || 8765)}
                    />
                  </div>
                  <div style={{ gridColumn: '1 / -1' }}>
                    <label className="field-label">New Admin Password (leave blank to keep saved)</label>
                    <input
                      type="password"
                      className="input mono"
                      autoComplete="new-password"
                      placeholder={settings.web_admin?.has_password ? '•••••••• (saved)' : 'Enter new admin password'}
                      value={settings.web_admin?.password ?? ''}
                      onChange={(e) => updateField('web_admin', 'password', e.target.value)}
                    />
                  </div>
                  <label className="row muted" style={{ gridColumn: '1 / -1', cursor: 'pointer', gap: 6 }}>
                    <input
                      type="checkbox"
                      checked={Boolean(settings.web_admin?.public_lan ?? true)}
                      onChange={(e) => updateField('web_admin', 'public_lan', e.target.checked)}
                    />
                    <span style={{ fontSize: '0.78rem' }}>{t(lang, 'publicLanToggle')}</span>
                  </label>
                </div>
                {lanUrls.length > 0 && (
                  <div className="alert alert-info" style={{ flexWrap: 'wrap' }}>
                    <span className="mono" style={{ fontSize: '0.76rem' }}>
                      LAN URL: {lanUrls.join('  •  ')}
                    </span>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => void navigator.clipboard?.writeText(lanUrls[0])}
                    >
                      {t(lang, 'copy')}
                    </button>
                  </div>
                )}
              </div>

              <div className="sub-card stack" style={{ gap: 10 }}>
                <strong style={{ fontSize: '0.84rem' }}>Network</strong>
                <div className="grid-2">
                  <div>
                    <label className="field-label">IP Prefix</label>
                    <input
                      className="input mono"
                      value={settings.network?.ip_prefix ?? ''}
                      onChange={(e) => updateField('network', 'ip_prefix', e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="field-label">Target Network</label>
                    <input
                      className="input mono"
                      value={settings.network?.target_network ?? ''}
                      onChange={(e) => updateField('network', 'target_network', e.target.value)}
                    />
                  </div>
                </div>
              </div>

              <div className="sub-card stack" style={{ gap: 10 }}>
                <div className="row-between">
                  <strong style={{ fontSize: '0.84rem' }}>Linux SSH</strong>
                  {settings.ssh?.has_password && <span className="pill pill-ok">Saved password</span>}
                </div>
                <div className="grid-2">
                  <div>
                    <label className="field-label">Username</label>
                    <input
                      className="input mono"
                      value={settings.ssh?.username ?? ''}
                      onChange={(e) => updateField('ssh', 'username', e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="field-label">Port</label>
                    <input
                      type="number"
                      className="input mono"
                      value={settings.ssh?.port ?? 22}
                      onChange={(e) => updateField('ssh', 'port', Number(e.target.value) || 22)}
                    />
                  </div>
                  <div style={{ gridColumn: '1 / -1' }}>
                    <label className="field-label">Password (leave blank to keep saved)</label>
                    <input
                      type="password"
                      className="input mono"
                      autoComplete="new-password"
                      placeholder={settings.ssh?.has_password ? '•••••••• (saved)' : 'Enter new password'}
                      value={settings.ssh?.password ?? ''}
                      onChange={(e) => updateField('ssh', 'password', e.target.value)}
                    />
                  </div>
                </div>
              </div>

              <div className="sub-card stack" style={{ gap: 10 }}>
                <div className="row-between">
                  <strong style={{ fontSize: '0.84rem' }}>Windows SSH</strong>
                  {settings.windows_ssh?.has_password && <span className="pill pill-ok">Saved password</span>}
                </div>
                <div className="grid-2">
                  <div>
                    <label className="field-label">Username</label>
                    <input
                      className="input mono"
                      value={settings.windows_ssh?.username ?? ''}
                      onChange={(e) => updateField('windows_ssh', 'username', e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="field-label">Password (leave blank to keep saved)</label>
                    <input
                      type="password"
                      className="input mono"
                      autoComplete="new-password"
                      placeholder={settings.windows_ssh?.has_password ? '•••••••• (saved)' : 'Enter new password'}
                      value={settings.windows_ssh?.password ?? ''}
                      onChange={(e) => updateField('windows_ssh', 'password', e.target.value)}
                    />
                  </div>
                </div>
              </div>

              <div className="sub-card stack" style={{ gap: 10 }}>
                <div className="row-between">
                  <strong style={{ fontSize: '0.84rem' }}>Bridge / Jump Host</strong>
                  {settings.bridge?.has_password && <span className="pill pill-ok">Saved password</span>}
                </div>
                <div className="grid-2">
                  <div>
                    <label className="field-label">Host</label>
                    <input
                      className="input mono"
                      value={settings.bridge?.host ?? ''}
                      onChange={(e) => updateField('bridge', 'host', e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="field-label">Connection Mode</label>
                    <select
                      className="select"
                      value={settings.bridge?.connection ?? 'auto'}
                      onChange={(e) => updateField('bridge', 'connection', e.target.value)}
                    >
                      <option value="auto">auto</option>
                      <option value="direct">direct</option>
                      <option value="bridge">bridge</option>
                    </select>
                  </div>
                  <div>
                    <label className="field-label">Transport</label>
                    <select
                      className="select"
                      value={settings.bridge?.transport ?? 'ssh'}
                      onChange={(e) => updateField('bridge', 'transport', e.target.value)}
                    >
                      <option value="ssh">ssh</option>
                      <option value="winrm">winrm</option>
                      <option value="auto">auto</option>
                    </select>
                  </div>
                  <div>
                    <label className="field-label">Username</label>
                    <input
                      className="input mono"
                      value={settings.bridge?.username ?? ''}
                      onChange={(e) => updateField('bridge', 'username', e.target.value)}
                    />
                  </div>
                  <div style={{ gridColumn: '1 / -1' }}>
                    <label className="field-label">Password (leave blank to keep saved)</label>
                    <input
                      type="password"
                      className="input mono"
                      autoComplete="new-password"
                      placeholder={settings.bridge?.has_password ? '•••••••• (saved)' : 'Enter new password'}
                      value={settings.bridge?.password ?? ''}
                      onChange={(e) => updateField('bridge', 'password', e.target.value)}
                    />
                  </div>
                </div>
              </div>

              <div className="row" style={{ justifyContent: 'flex-end' }}>
                <button type="button" className="btn" onClick={onClose}>{t(lang, 'close')}</button>
                <button type="button" className="btn btn-primary" onClick={() => void handleSave()} disabled={saving}>
                  {saving ? '...' : t(lang, 'save')}
                </button>
              </div>
            </div>
          )}

          {subTab === 'history' && (
            <div className="stack">
              {!history || (history.recent_ips.length === 0 && history.recent_sns.length === 0) ? (
                <div className="muted">{t(lang, 'noData')}</div>
              ) : (
                <>
                  {history.updated_at && (
                    <div className="muted mono" style={{ fontSize: '0.75rem' }}>
                      Updated: {history.updated_at}
                    </div>
                  )}
                  <div className="sub-card stack" style={{ gap: 8 }}>
                    <strong style={{ fontSize: '0.84rem' }}>Recent Station IPs</strong>
                    <div className="row">
                      {history.recent_ips.map((rip) => (
                        <button
                          key={rip}
                          type="button"
                          className="btn btn-sm mono"
                          onClick={() => onSelectHistory(rip, history.recent_sns[0] || '')}
                        >
                          {rip}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className="sub-card stack" style={{ gap: 8 }}>
                    <strong style={{ fontSize: '0.84rem' }}>Recent Serial Numbers</strong>
                    <div className="row">
                      {history.recent_sns.map((rsn) => (
                        <button
                          key={rsn}
                          type="button"
                          className="btn btn-sm mono"
                          onClick={() => onSelectHistory(history.recent_ips[0] || '', rsn)}
                        >
                          {rsn}
                        </button>
                      ))}
                    </div>
                  </div>
                  {history.last_target_path && (
                    <div className="muted mono" style={{ fontSize: '0.76rem' }}>
                      Last output: {history.last_target_path}
                    </div>
                  )}
                </>
              )}
            </div>
          )}

          {subTab === 'catalog' && (
            <div className="stack">
              <input
                className="input mono"
                value={catQuery}
                onChange={(e) => setCatQuery(e.target.value)}
                placeholder="Tìm PN, alias, family (VD: 0RPC73, P61070, MSA, 5U)..."
              />
              <div className="table-wrap" style={{ maxHeight: '48vh' }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>PN</th>
                      <th>Aliases</th>
                      <th>Family</th>
                      <th>Reports</th>
                      <th>Description</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredCatalog.length === 0 ? (
                      <tr><td colSpan={5} className="muted">{t(lang, 'noData')}</td></tr>
                    ) : (
                      filteredCatalog.map((item) => (
                        <tr key={item.pn}>
                          <td className="mono"><strong>{item.pn}</strong></td>
                          <td className="mono" style={{ fontSize: '0.75rem' }}>{item.aliases.join(', ') || '-'}</td>
                          <td><span className="pill pill-info">{item.family}</span></td>
                          <td className="mono" style={{ fontSize: '0.74rem' }}>{item.reports.join(', ')}</td>
                          <td style={{ fontSize: '0.78rem' }}>{item.description}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
