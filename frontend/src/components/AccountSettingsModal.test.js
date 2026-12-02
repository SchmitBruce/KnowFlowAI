import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import AccountSettingsModal from './AccountSettingsModal';
import { changePassword, updatePreferences } from '../auth';

jest.mock('../auth', () => ({
  ...jest.requireActual('../auth'),
  updatePreferences: jest.fn(),
  changePassword: jest.fn(),
}));

const SESSION = {
  accessToken: 'token-123',
  user: {
    id: 'user-1',
    email: 'ada@example.com',
    role: 'member',
    preferred_llm_provider: null,
    created_at: '2026-11-24T00:00:00Z',
  },
};

function renderModal(overrides = {}) {
  const props = {
    open: true,
    session: SESSION,
    onClose: jest.fn(),
    onSignOut: jest.fn(),
    ...overrides,
  };
  const view = render(<AccountSettingsModal {...props} />);
  return { ...view, props };
}

beforeEach(() => {
  jest.clearAllMocks();
  updatePreferences.mockResolvedValue(SESSION.user);
  changePassword.mockResolvedValue(SESSION);
});

describe('AccountSettingsModal opening and closing', () => {
  it('renders nothing while closed', () => {
    renderModal({ open: false });

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('exposes a modal dialog with the account details', () => {
    renderModal();

    const dialog = screen.getByRole('dialog', { name: '个人中心与设置' });
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(screen.getByText('ada@example.com')).toBeInTheDocument();
    expect(screen.getByText('注册时间')).toBeInTheDocument();
  });

  it('closes with Escape', () => {
    const { props } = renderModal();

    fireEvent.keyDown(document, { key: 'Escape' });

    expect(props.onClose).toHaveBeenCalledTimes(1);
  });

  it('closes when the overlay is clicked but not when the panel is clicked', () => {
    const { props } = renderModal();

    fireEvent.click(screen.getByRole('dialog'));
    expect(props.onClose).not.toHaveBeenCalled();

    fireEvent.click(screen.getByTestId('settings-overlay'));
    expect(props.onClose).toHaveBeenCalledTimes(1);
  });

  it('signs out through the account section', () => {
    const { props } = renderModal();

    fireEvent.click(screen.getByRole('button', { name: '退出登录' }));

    expect(props.onSignOut).toHaveBeenCalledTimes(1);
  });
});

describe('AccountSettingsModal preferences', () => {
  it('saves the chosen default provider', async () => {
    renderModal();

    fireEvent.change(screen.getByRole('combobox', { name: '默认大模型偏好' }), {
      target: { value: 'deepseek' },
    });
    fireEvent.click(screen.getByRole('button', { name: '保存偏好' }));

    expect(await screen.findByText('默认大模型偏好已保存。')).toBeInTheDocument();
    expect(updatePreferences).toHaveBeenCalledWith('deepseek');
  });

  it('clears the preference when following the server default', async () => {
    renderModal();
    fireEvent.change(screen.getByRole('combobox', { name: '默认大模型偏好' }), {
      target: { value: 'gemini' },
    });
    fireEvent.change(screen.getByRole('combobox', { name: '默认大模型偏好' }), {
      target: { value: '' },
    });

    fireEvent.click(screen.getByRole('button', { name: '保存偏好' }));

    await waitFor(() => expect(updatePreferences).toHaveBeenCalledWith(null));
  });

  it('shows a Chinese error when saving fails', async () => {
    updatePreferences.mockRejectedValue({
      response: { status: 503, data: { detail: '服务暂时不可用。' } },
    });
    renderModal();

    fireEvent.click(screen.getByRole('button', { name: '保存偏好' }));

    expect(await screen.findByText('服务暂时不可用。')).toBeInTheDocument();
  });
});

describe('AccountSettingsModal password change', () => {
  function fillPasswords({ current = 'old-password-123', next = 'new-password-456', confirm } = {}) {
    fireEvent.change(screen.getByLabelText('当前密码'), { target: { value: current } });
    fireEvent.change(screen.getByLabelText('新密码'), { target: { value: next } });
    fireEvent.change(screen.getByLabelText('确认新密码'), {
      target: { value: confirm === undefined ? next : confirm },
    });
  }

  it('warns immediately when the new password is too short', () => {
    renderModal();

    fireEvent.change(screen.getByLabelText('新密码'), { target: { value: 'short' } });

    expect(screen.getByText('还需要 7 个字符（至少 12 位）。')).toBeInTheDocument();
  });

  it('rejects a short password before calling the API', async () => {
    renderModal();
    fillPasswords({ next: 'short', confirm: 'short' });

    fireEvent.click(screen.getByRole('button', { name: '更新密码' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('新密码至少需要 12 个字符。');
    expect(changePassword).not.toHaveBeenCalled();
  });

  it('rejects a mismatched confirmation', async () => {
    renderModal();
    fillPasswords({ confirm: 'another-password' });

    fireEvent.click(screen.getByRole('button', { name: '更新密码' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('两次输入的新密码不一致。');
    expect(changePassword).not.toHaveBeenCalled();
  });

  it('submits the current and new password', async () => {
    renderModal();
    fillPasswords();

    fireEvent.click(screen.getByRole('button', { name: '更新密码' }));

    expect(
      await screen.findByText('密码已更新，当前登录状态已保持。')
    ).toBeInTheDocument();
    expect(changePassword).toHaveBeenCalledWith('old-password-123', 'new-password-456');
    expect(screen.getByLabelText('当前密码')).toHaveValue('');
  });

  it('shows a 400 error in place without closing the dialog', async () => {
    changePassword.mockRejectedValue({
      response: { status: 400, data: { detail: '当前密码不正确' } },
    });
    const { props } = renderModal();
    fillPasswords();

    fireEvent.click(screen.getByRole('button', { name: '更新密码' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('当前密码不正确');
    expect(props.onClose).not.toHaveBeenCalled();
    expect(props.onSignOut).not.toHaveBeenCalled();
  });
});
