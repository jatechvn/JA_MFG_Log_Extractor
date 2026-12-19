import { useEffect, useState } from 'react';
import { api, MesStatus } from '../services/api';
import { Lang, t } from '../i18n/translations';
import { Cloud, Lock, LogOut, RefreshCw, X } from './Icons';

interface MesLoginModalProps {
  open: boolean;
  lang: Lang;
  mesStatus: MesStatus | null;
  onClose: () => void;
  onStatusChanged: (status: MesStatus) => void;
  onOpenAdminSettings: () => void;
}

export function MesLoginModal({
  open,
  lang,
  mesStatus,
  onClose,
  onStatusChanged,
  onOpenAdminSettings,
}: MesLoginModalProps) {
  const [method, setMethod] = useState<'SSO' | 'CLOUDMES'>('SSO');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [copeCode, setCopeCode] = useState('F_VN');
  const [rememberPwd, setRememberPwd] = useState(true);
  const [autoLogin, setAutoLogin] = useState(true);
  const [showPwd, setShowPwd] = useState(false);

  const [needCaptcha, setNeedCaptcha] = useState(false);
  const [captchaKey, setCaptchaKey] = useState('');
  const [captchaImg, setCaptchaImg] = useState('');
  const [captchaCode, setCaptchaCode] = useState('');
  const [clearSavedOnLogout, setClearSavedOnLogout] = useState(false);

  const [busy, setBusy] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const canManage = Boolean(mesStatus?.can_manage);

  useEffect(() => {
    if (!open) return;
    setMsg(null);
    setPassword('');
    if (mesStatus) {
      setUsername(mesStatus.username || mesStatus.account || '');
      if (mesStatus.login_method === 'CLOUDMES') setMethod('CLOUDMES');
      else setMethod('SSO');
      setCopeCode(mesStatus.cope_code || 'F_VN');
      setRememberPwd(Boolean(mesStatus.remember_password ?? true));
      setAutoLogin(Boolean(mesStatus.auto_login ?? true));
    }
  }, [open, mesStatus]);

  const loadCaptcha = async () => {
    try {
      const cap = await api.mesCaptcha();
      setCaptchaKey(cap.key || '');
      setCaptchaImg(cap.image || '');
      setCaptchaCode('');
      setNeedCaptcha(true);
    } catch (e: any) {
      setMsg({ ok: false, text: e.message || String(e) });
    }
  };

  useEffect(() => {
    if (open && canManage && method === 'CLOUDMES' && !captchaImg) {
      void loadCaptcha();
    }
  }, [open, canManage, method]);

  if (!open) return null;

  const handleLogin = async () => {
    if (!username.trim() || !password) {
      setMsg({ ok: false, text: 'Vui lòng nhập đầy đủ tài khoản và mật khẩu.' });
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      const res = await api.mesLogin({
        username: username.trim(),
        password,
        login_method: method,
        cope_code: copeCode.trim() || 'F_VN',
        remember_password: rememberPwd,
        auto_login: autoLogin,
        captcha_key: needCaptcha ? captchaKey : undefined,
        captcha_code: needCaptcha ? captchaCode.trim() : undefined,
      });
      onStatusChanged(res);
      setPassword('');
      setCaptchaCode('');
      setMsg({ ok: true, text: `${t(lang, 'mesLoggedIn')}: ${res.account || res.username}` });
    } catch (e: any) {
      setMsg({ ok: false, text: e.message || String(e) });
      if (String(e.message || '').toLowerCase().includes('captcha')) {
        void loadCaptcha();
      }
    } finally {
      setBusy(false);
    }
  };

  const handleVerify = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const st = await api.mesStatus(true);
      onStatusChanged(st);
      setMsg({
        ok: st.logged_in,
        text: st.logged_in
          ? `Phiên hợp lệ: ${st.account || st.username}`
          : 'Phiên MES đã hết hạn hoặc chưa đăng nhập.',
      });
    } catch (e: any) {
      setMsg({ ok: false, text: e.message || String(e) });
    } finally {
      setBusy(false);
    }
  };

  const handleBrowserSync = async () => {
    setSyncing(true);
    setMsg({ ok: true, text: 'Đang kiểm tra / mở trình duyệt CloudMES để lấy token...' });
    try {
      const st = await api.mesBrowserSync({ wait_sec: 45, launch_browser: true });
      onStatusChanged(st);
      setMsg({ ok: true, text: `Đã đồng bộ token MES: ${st.account || st.username}` });
    } catch (e: any) {
      setMsg({ ok: false, text: e.message || String(e) });
    } finally {
      setSyncing(false);
    }
  };

  const handleLogout = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const st = await api.mesLogout(clearSavedOnLogout);
      onStatusChanged(st);
      setClearSavedOnLogout(false);
      setMsg({ ok: true, text: 'Đã đăng xuất khỏi CloudMES.' });
    } catch (e: any) {
      setMsg({ ok: false, text: e.message || String(e) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel glass-card stack" style={{ maxWidth: 480 }} onClick={(e) => e.stopPropagation()}>
        <div className="row-between">
          <div className="row">
            <Cloud size={18} />
            <h3 className="section-title" style={{ margin: 0 }}>{t(lang, 'mesTitle')}</h3>
            <span className={`pill ${mesStatus?.logged_in ? 'pill-ok' : 'pill-muted'}`}>
              {mesStatus?.logged_in ? t(lang, 'mesLoggedIn') : t(lang, 'mesNotLoggedIn')}
            </span>
          </div>
          <button type="button" className="btn btn-sm" onClick={onClose}><X size={14} /></button>
        </div>

        <div className="sub-card stack" style={{ gap: 8 }}>
          <div className="row-between">
            <div>
              <div style={{ fontWeight: 700, fontSize: '0.88rem' }}>
                {mesStatus?.logged_in
                  ? `${mesStatus.account || mesStatus.username}`
                  : t(lang, 'mesNotLoggedIn')}
              </div>
              <div className="muted mono" style={{ fontSize: '0.73rem' }}>
                {mesStatus?.logged_in
                  ? `Method: ${mesStatus.login_method} • ${mesStatus.has_saved_password ? 'Saved PWD' : 'Token only'}`
                  : 'https://vncmes.ces.myfiinet.com'}
              </div>
            </div>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => void handleVerify()}
              disabled={busy || syncing}
            >
              <RefreshCw size={13} />
              <span>{t(lang, 'mesVerifyBtn')}</span>
            </button>
          </div>

          {canManage && mesStatus?.logged_in && (
            <div className="row-between" style={{ paddingTop: 4, borderTop: '1px solid var(--border)' }}>
              <label className="row muted" style={{ fontSize: '0.75rem', gap: 5, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={clearSavedOnLogout}
                  onChange={(e) => setClearSavedOnLogout(e.target.checked)}
                />
                <span>{t(lang, 'mesClearSavedPwd')}</span>
              </label>
              <button
                type="button"
                className="btn btn-sm btn-danger"
                onClick={() => void handleLogout()}
                disabled={busy || syncing}
              >
                <LogOut size={13} />
                <span>{t(lang, 'mesLogout')}</span>
              </button>
            </div>
          )}
        </div>

        {!canManage ? (
          <div className="sub-card stack" style={{ gap: 10 }}>
            <div className="row" style={{ alignItems: 'flex-start', gap: 8 }}>
              <Lock size={16} />
              <span className="muted" style={{ fontSize: '0.82rem' }}>
                {t(lang, 'mesLanViewerNote')}
              </span>
            </div>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              style={{ alignSelf: 'flex-start' }}
              onClick={() => {
                onClose();
                onOpenAdminSettings();
              }}
            >
              {t(lang, 'mesAdminToChange')}
            </button>
          </div>
        ) : (
          <div className="stack" style={{ gap: 10 }}>
            <div className="row">
              <button
                type="button"
                className={`btn btn-sm ${method === 'SSO' ? 'btn-active' : ''}`}
                onClick={() => {
                  setMethod('SSO');
                  setNeedCaptcha(false);
                }}
              >
                SSO (Default)
              </button>
              <button
                type="button"
                className={`btn btn-sm ${method === 'CLOUDMES' ? 'btn-active' : ''}`}
                onClick={() => setMethod('CLOUDMES')}
              >
                CloudMES
              </button>
            </div>

            <div className="stack" style={{ gap: 4 }}>
              <span className="field-label">Account / Username</span>
              <input
                className="input mono"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="VD: V0912345"
                onKeyDown={(e) => e.key === 'Enter' && void handleLogin()}
              />
            </div>

            <div className="stack" style={{ gap: 4 }}>
              <span className="field-label">{t(lang, 'passwordLabel')}</span>
              <div className="row" style={{ gap: 6 }}>
                <input
                  type={showPwd ? 'text' : 'password'}
                  className="input mono"
                  style={{ flex: 1 }}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  onKeyDown={(e) => e.key === 'Enter' && void handleLogin()}
                />
                <button type="button" className="btn btn-sm" onClick={() => setShowPwd((v) => !v)}>
                  {showPwd ? 'Hide' : 'Show'}
                </button>
              </div>
            </div>

            {method === 'CLOUDMES' && (
              <div className="stack" style={{ gap: 4 }}>
                <span className="field-label">Cope Code</span>
                <input
                  className="input mono"
                  value={copeCode}
                  onChange={(e) => setCopeCode(e.target.value)}
                />
              </div>
            )}

            {(needCaptcha || method === 'CLOUDMES') && (
              <div className="stack" style={{ gap: 4 }}>
                <span className="field-label">{t(lang, 'mesCaptchaLabel')}</span>
                <div className="row" style={{ gap: 8 }}>
                  <input
                    className="input mono"
                    style={{ flex: 1 }}
                    value={captchaCode}
                    onChange={(e) => setCaptchaCode(e.target.value)}
                    placeholder="Captcha"
                    onKeyDown={(e) => e.key === 'Enter' && void handleLogin()}
                  />
                  {captchaImg && (
                    <img
                      src={captchaImg}
                      alt="captcha"
                      style={{ height: 34, borderRadius: 6, border: '1px solid var(--border)', cursor: 'pointer' }}
                      onClick={() => void loadCaptcha()}
                    />
                  )}
                  <button type="button" className="btn btn-sm" onClick={() => void loadCaptcha()}>
                    <RefreshCw size={13} />
                  </button>
                </div>
              </div>
            )}

            <div className="stack" style={{ gap: 4 }}>
              <label className="row muted" style={{ fontSize: '0.77rem', gap: 6, cursor: 'pointer' }}>
                <input type="checkbox" checked={rememberPwd} onChange={(e) => setRememberPwd(e.target.checked)} />
                <span>{t(lang, 'mesRemember')}</span>
              </label>
              <label className="row muted" style={{ fontSize: '0.77rem', gap: 6, cursor: 'pointer' }}>
                <input type="checkbox" checked={autoLogin} onChange={(e) => setAutoLogin(e.target.checked)} />
                <span>{t(lang, 'mesAutoRelogin')}</span>
              </label>
            </div>

            <div className="row-between">
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => void handleBrowserSync()}
                disabled={busy || syncing}
              >
                <Cloud size={14} />
                <span>{syncing ? '...' : t(lang, 'mesBrowserSync')}</span>
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void handleLogin()}
                disabled={busy || syncing}
              >
                <span>{busy ? '...' : t(lang, 'mesLogin')}</span>
              </button>
            </div>
          </div>
        )}

        {msg && (
          <div className={`alert ${msg.ok ? 'alert-ok' : 'alert-err'}`} style={{ margin: 0 }}>
            <span>{msg.text}</span>
          </div>
        )}
      </div>
    </div>
  );
}
