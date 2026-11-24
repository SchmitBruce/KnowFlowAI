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
      setError('Enter your email address.');
      return;
    }
    if (isRegister && password.length < MIN_PASSWORD_LENGTH) {
      setError(`Use a password of at least ${MIN_PASSWORD_LENGTH} characters.`);
      return;
    }
    if (!password) {
      setError('Enter your password.');
      return;
    }
    if (isRegister && password !== confirmation) {
      setError('The two passwords do not match.');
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
        <h1 className="auth-title">Document Chatbot</h1>
        <p className="auth-subtitle">
          {isRegister
            ? 'Create an account to upload documents and ask questions about them.'
            : 'Sign in to upload documents and ask questions about them.'}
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
          <label htmlFor="auth-email">Email</label>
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
          <label htmlFor="auth-password">Password</label>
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
            <p className="auth-hint">At least {MIN_PASSWORD_LENGTH} characters.</p>
          ) : null}
        </div>

        {isRegister ? (
          <div className="auth-field">
            <label htmlFor="auth-confirmation">Confirm password</label>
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
          {pending ? 'Please wait…' : isRegister ? 'Create account' : 'Sign in'}
        </button>

        <p className="auth-switch">
          {isRegister ? 'Already have an account?' : 'Need an account?'}{' '}
          <button type="button" className="auth-link" onClick={switchMode} disabled={pending}>
            {isRegister ? 'Sign in' : 'Create one'}
          </button>
        </p>
      </form>
    </div>
  );
}

export default AuthPanel;
