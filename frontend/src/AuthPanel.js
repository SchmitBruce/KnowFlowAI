import React, { useState } from 'react';
import { authErrorMessage, login, register } from './auth';

const MIN_PASSWORD_LENGTH = 12;

function AuthPanel({ notice, onAuthenticated }) {
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');

  const isRegister = mode === 'register';

  const switchMode = () => {
    setMode(isRegister ? 'login' : 'register');
    setError('');
    setConfirmation('');
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (pending) return;

    const normalizedEmail = email.trim();
    setError('');

    if (!normalizedEmail) {
      setError('请输入邮箱地址。');
      return;
    }
    if (isRegister && password.length < MIN_PASSWORD_LENGTH) {
      setError(`密码至少需要 ${MIN_PASSWORD_LENGTH} 个字符。`);
      return;
    }
    if (!password) {
      setError('请输入密码。');
      return;
    }
    if (isRegister && password !== confirmation) {
      setError('两次输入的密码不一致。');
      return;
    }

    setPending(true);
    try {
      const session = isRegister
        ? await register(normalizedEmail, password)
        : await login(normalizedEmail, password);
      setPassword('');
      setConfirmation('');
      if (onAuthenticated) onAuthenticated(session);
    } catch (requestError) {
      setError(authErrorMessage(requestError));
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="auth-screen">
      <form className="auth-card" onSubmit={handleSubmit} noValidate>
        <h1 className="auth-title">知识问答助手</h1>
        <p className="auth-subtitle">
          {isRegister
            ? '注册账号后即可上传文档，并针对文档内容提问。'
            : '登录后即可上传文档，并针对文档内容提问。'}
        </p>

        {notice ? (
          <p className="auth-notice" role="status">
            {notice}
          </p>
        ) : null}
        {error ? (
          <p className="auth-error" role="alert">
            {error}
          </p>
        ) : null}

        <div className="auth-field">
          <label htmlFor="auth-email">邮箱</label>
          <input
            id="auth-email"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            autoComplete="email"
            disabled={pending}
            required
          />
        </div>

        <div className="auth-field">
          <label htmlFor="auth-password">密码</label>
          <input
            id="auth-password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete={isRegister ? 'new-password' : 'current-password'}
            disabled={pending}
            required
          />
          {isRegister ? (
            <p className="auth-hint" role="status">
              {password && password.length < MIN_PASSWORD_LENGTH
                ? `密码至少需要 ${MIN_PASSWORD_LENGTH} 个字符（还差 ${
                    MIN_PASSWORD_LENGTH - password.length
                  } 个）。`
                : `至少 ${MIN_PASSWORD_LENGTH} 个字符。`}
            </p>
          ) : null}
        </div>

        {isRegister ? (
          <div className="auth-field">
            <label htmlFor="auth-confirmation">确认密码</label>
            <input
              id="auth-confirmation"
              type="password"
              value={confirmation}
              onChange={(event) => setConfirmation(event.target.value)}
              autoComplete="new-password"
              disabled={pending}
              required
            />
          </div>
        ) : null}

        <button type="submit" className="auth-submit" disabled={pending}>
          {pending ? '请稍候…' : isRegister ? '注册账号' : '登录'}
        </button>

        <p className="auth-switch">
          {isRegister ? '已有账号？' : '还没有账号？'}{' '}
          <button type="button" className="auth-link" onClick={switchMode} disabled={pending}>
            {isRegister ? '去登录' : '注册新账号'}
          </button>
        </p>
      </form>
    </div>
  );
}

export default AuthPanel;
