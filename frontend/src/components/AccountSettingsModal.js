import React, { useEffect, useRef, useState } from 'react';
import { apiErrorMessage, changePassword, updatePreferences } from '../auth';
import { formatDateTime } from '../labels';

const MIN_PASSWORD_LENGTH = 12;

const PROVIDER_OPTIONS = [
  { value: '', label: '跟随服务端默认' },
  { value: 'deepseek', label: 'DeepSeek Chat (deepseek)' },
  { value: 'gemini', label: 'Gemini 2.0 Flash (gemini)' },
  { value: 'openai', label: 'OpenAI GPT-3.5 Turbo (openai)' },
];

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

function AccountSettingsModal({ open, session, onClose, onSignOut }) {
  const panelRef = useRef(null);
  const [preferred, setPreferred] = useState('');
  const [savingPreference, setSavingPreference] = useState(false);
  const [preferenceFeedback, setPreferenceFeedback] = useState(null);
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [changingPassword, setChangingPassword] = useState(false);
  const [passwordFeedback, setPasswordFeedback] = useState(null);

  const preferredValue =
    session && session.user ? session.user.preferred_llm_provider || '' : '';
  const wasOpenRef = useRef(false);

  // 仅在弹窗从关闭切换到打开时复位表单，避免后台水合覆盖正在编辑的内容。
  useEffect(() => {
    if (open && !wasOpenRef.current) {
      setPreferred(preferredValue);
      setPreferenceFeedback(null);
      setPasswordFeedback(null);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmation('');
    }
    wasOpenRef.current = open;
  }, [open, preferredValue]);


  useEffect(() => {
    if (!open) return undefined;

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        event.stopPropagation();
        onClose();
        return;
      }
      if (event.key !== 'Tab' || !panelRef.current) return;

      const focusable = Array.from(panelRef.current.querySelectorAll(FOCUSABLE_SELECTOR));
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    if (panelRef.current) panelRef.current.focus();
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [open, onClose]);

  if (!open || !session) return null;

  const handleSavePreference = async () => {
    if (savingPreference) return;
    setSavingPreference(true);
    setPreferenceFeedback(null);
    try {
      await updatePreferences(preferred || null);
      setPreferenceFeedback({ type: 'success', text: '默认大模型偏好已保存。' });
    } catch (error) {
      setPreferenceFeedback({ type: 'error', text: apiErrorMessage(error) });
    } finally {
      setSavingPreference(false);
    }
  };

  const handleChangePassword = async (event) => {
    event.preventDefault();
    if (changingPassword) return;

    setPasswordFeedback(null);
    if (!currentPassword) {
      setPasswordFeedback({ type: 'error', text: '请输入当前密码。' });
      return;
    }
    if (newPassword.length < MIN_PASSWORD_LENGTH) {
      setPasswordFeedback({
        type: 'error',
        text: `新密码至少需要 ${MIN_PASSWORD_LENGTH} 个字符。`,
      });
      return;
    }
    if (newPassword === currentPassword) {
      setPasswordFeedback({ type: 'error', text: '新密码不能与当前密码相同。' });
      return;
    }
    if (newPassword !== confirmation) {
      setPasswordFeedback({ type: 'error', text: '两次输入的新密码不一致。' });
      return;
    }

    setChangingPassword(true);
    try {
      await changePassword(currentPassword, newPassword);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmation('');
      setPasswordFeedback({ type: 'success', text: '密码已更新，当前登录状态已保持。' });
    } catch (error) {
      // 旧密码错误是 400，不会被 401 拦截器当成登录过期。
      setPasswordFeedback({ type: 'error', text: apiErrorMessage(error) });
    } finally {
      setChangingPassword(false);
    }
  };

  const newPasswordHint =
    newPassword && newPassword.length < MIN_PASSWORD_LENGTH
      ? `还需要 ${MIN_PASSWORD_LENGTH - newPassword.length} 个字符（至少 ${MIN_PASSWORD_LENGTH} 位）。`
      : `新密码至少需要 ${MIN_PASSWORD_LENGTH} 个字符。`;

  return (
    <div
      className="settings-overlay"
      data-testid="settings-overlay"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        className="settings-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="account-settings-title"
        ref={panelRef}
        tabIndex={-1}
      >
        <header className="settings-header">
          <div>
            <h2 id="account-settings-title" className="settings-title">
              个人中心与设置
            </h2>
            <p className="settings-subtitle">管理账号、默认模型与登录密码。</p>
          </div>
          <button
            type="button"
            className="settings-close"
            aria-label="关闭设置"
            onClick={onClose}
          >
            ×
          </button>
        </header>

        <section className="settings-section" aria-labelledby="settings-account-heading">
          <h3 id="settings-account-heading">账号信息</h3>
          <dl className="settings-facts">
            <div className="settings-row">
              <dt>邮箱</dt>
              <dd>{session.user.email}</dd>
            </div>
            <div className="settings-row">
              <dt>注册时间</dt>
              <dd>{formatDateTime(session.user.created_at)}</dd>
            </div>
          </dl>
          <div className="settings-actions">
            <button type="button" className="ghost-button" onClick={onSignOut}>
              退出登录
            </button>
          </div>
        </section>

        <section className="settings-section" aria-labelledby="settings-provider-heading">
          <h3 id="settings-provider-heading">默认大模型偏好</h3>
          <label className="settings-field" htmlFor="preferred-provider">
            <span>默认大模型偏好</span>
            <select
              id="preferred-provider"
              value={preferred}
              onChange={(event) => setPreferred(event.target.value)}
              disabled={savingPreference}
            >
              {PROVIDER_OPTIONS.map((option) => (
                <option key={option.value || 'default'} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <p className="settings-note">
            作为 AI 对话与生成类工作台的默认模型；在具体工作台仍可临时切换。
          </p>
          {preferenceFeedback ? (
            <p
              className={`settings-feedback is-${preferenceFeedback.type}`}
              role={preferenceFeedback.type === 'error' ? 'alert' : 'status'}
            >
              {preferenceFeedback.text}
            </p>
          ) : null}
          <div className="settings-actions">
            <button
              type="button"
              className="primary-button"
              onClick={handleSavePreference}
              disabled={savingPreference}
            >
              {savingPreference ? '保存中…' : '保存偏好'}
            </button>
          </div>
        </section>

        <section className="settings-section" aria-labelledby="settings-password-heading">
          <h3 id="settings-password-heading">修改密码</h3>
          <form className="settings-form" onSubmit={handleChangePassword} noValidate>
            <label className="settings-field" htmlFor="current-password">
              <span>当前密码</span>
              <input
                id="current-password"
                type="password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
                disabled={changingPassword}
              />
            </label>
            <label className="settings-field" htmlFor="new-password">
              <span>新密码</span>
              <input
                id="new-password"
                type="password"
                autoComplete="new-password"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                aria-describedby="new-password-hint"
                disabled={changingPassword}
              />
            </label>
            <p id="new-password-hint" className="settings-hint" role="status">
              {newPasswordHint}
            </p>
            <label className="settings-field" htmlFor="confirm-password">
              <span>确认新密码</span>
              <input
                id="confirm-password"
                type="password"
                autoComplete="new-password"
                value={confirmation}
                onChange={(event) => setConfirmation(event.target.value)}
                disabled={changingPassword}
              />
            </label>
            {passwordFeedback ? (
              <p
                className={`settings-feedback is-${passwordFeedback.type}`}
                role={passwordFeedback.type === 'error' ? 'alert' : 'status'}
              >
                {passwordFeedback.text}
              </p>
            ) : null}
            <div className="settings-actions">
              <button type="submit" className="ghost-button" disabled={changingPassword}>
                {changingPassword ? '更新中…' : '更新密码'}
              </button>
            </div>
          </form>
        </section>
      </section>
    </div>
  );
}

export default AccountSettingsModal;
