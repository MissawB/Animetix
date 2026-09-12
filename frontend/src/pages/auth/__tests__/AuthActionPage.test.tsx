import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import * as firebaseAuth from 'firebase/auth';
import AuthActionPage from '../AuthActionPage';

vi.mock('../../../utils/firebase', () => ({ auth: { __fake: true } }));
vi.mock('firebase/auth', () => ({
  verifyPasswordResetCode: vi.fn(),
  confirmPasswordReset: vi.fn(),
  applyActionCode: vi.fn(),
}));

const verify = vi.mocked(firebaseAuth.verifyPasswordResetCode);
const confirm = vi.mocked(firebaseAuth.confirmPasswordReset);
const apply = vi.mocked(firebaseAuth.applyActionCode);

const renderAt = (search: string) =>
  render(
    <MemoryRouter initialEntries={[`/auth/action/${search}`]}>
      <AuthActionPage />
    </MemoryRouter>,
  );

describe('AuthActionPage — resetPassword', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('explains a dead link and offers a new one', async () => {
    verify.mockRejectedValue({ code: 'auth/expired-action-code' });
    renderAt('?mode=resetPassword&oobCode=dead');

    expect(await screen.findByText(/Ce lien ne fonctionne plus/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Recevoir un nouveau lien/ })).toHaveAttribute(
      'href',
      '/auth/login/',
    );
    expect(screen.queryByLabelText(/^Nouveau mot de passe$/)).toBeNull();
  });

  it('names the account the link belongs to', async () => {
    verify.mockResolvedValue('kenji@animetix.com');
    renderAt('?mode=resetPassword&oobCode=ok');

    expect(await screen.findByText(/kenji@animetix\.com/)).toBeInTheDocument();
    expect(verify).toHaveBeenCalledWith({ __fake: true }, 'ok');
  });

  it('keeps the button off until both rules pass and the confirmation matches', async () => {
    verify.mockResolvedValue('kenji@animetix.com');
    renderAt('?mode=resetPassword&oobCode=ok');
    const password = await screen.findByLabelText(/^Nouveau mot de passe$/);
    const confirmField = screen.getByLabelText(/^Confirmation$/);
    const submit = screen.getByRole('button', { name: /Enregistrer le nouveau mot de passe/ });

    expect(submit).toBeDisabled();
    await userEvent.type(password, 'court');
    expect(submit).toBeDisabled();
    await userEvent.clear(password);
    await userEvent.type(password, 'kenji@animetix.com');
    expect(submit).toBeDisabled(); // identique a l'e-mail
    await userEvent.clear(password);
    await userEvent.type(password, 'sabre-noir-2026');
    expect(submit).toBeDisabled(); // confirmation vide
    await userEvent.type(confirmField, 'sabre-noir-2026');
    expect(submit).toBeEnabled();
  });

  it('saves the password then points to sign-in', async () => {
    verify.mockResolvedValue('kenji@animetix.com');
    confirm.mockResolvedValue(undefined);
    renderAt('?mode=resetPassword&oobCode=ok');
    await userEvent.type(await screen.findByLabelText(/^Nouveau mot de passe$/), 'sabre-noir-2026');
    await userEvent.type(screen.getByLabelText(/^Confirmation$/), 'sabre-noir-2026');
    await userEvent.click(
      screen.getByRole('button', { name: /Enregistrer le nouveau mot de passe/ }),
    );

    expect(await screen.findByText(/Mot de passe enregistré/)).toBeInTheDocument();
    expect(confirm).toHaveBeenCalledWith({ __fake: true }, 'ok', 'sabre-noir-2026');
    expect(screen.getByRole('link', { name: /Se connecter/ })).toHaveAttribute(
      'href',
      '/auth/login/',
    );
  });

  it('translates a Firebase refusal instead of quoting it', async () => {
    verify.mockResolvedValue('kenji@animetix.com');
    confirm.mockRejectedValue({ code: 'auth/weak-password' });
    renderAt('?mode=resetPassword&oobCode=ok');
    await userEvent.type(await screen.findByLabelText(/^Nouveau mot de passe$/), 'sabre-noir-2026');
    await userEvent.type(screen.getByLabelText(/^Confirmation$/), 'sabre-noir-2026');
    await userEvent.click(
      screen.getByRole('button', { name: /Enregistrer le nouveau mot de passe/ }),
    );

    await waitFor(() => expect(confirm).toHaveBeenCalled());
    expect(await screen.findByText(/trop court/i)).toBeInTheDocument();
    expect(screen.queryByText(/firebase/i)).toBeNull();
  });
});

describe('AuthActionPage — other modes', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('applies an e-mail verification code and says so', async () => {
    apply.mockResolvedValue(undefined);
    renderAt('?mode=verifyEmail&oobCode=v1');

    expect(await screen.findByText(/Adresse e-mail confirmée/)).toBeInTheDocument();
    expect(apply).toHaveBeenCalledWith({ __fake: true }, 'v1');
  });

  it('treats a missing code as a dead link', async () => {
    renderAt('?mode=resetPassword');
    expect(await screen.findByText(/Ce lien ne fonctionne plus/)).toBeInTheDocument();
    expect(verify).not.toHaveBeenCalled();
  });
});
