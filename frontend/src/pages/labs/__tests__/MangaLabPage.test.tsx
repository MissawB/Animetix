import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import MangaLabPage from '../MangaLabPage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

/**
 * `MangaLabPage` n'avait AUCUN fichier de test, alors que son interface
 * d'erreur est neuve et porte une distinction que le backend construit
 * exprès : un **503** signifie « pas de bug, juste aucun brain servi », un
 * autre code signifie une vraie panne. L'ecran doit refleter cette difference.
 *
 * Ce qu'il ne doit SURTOUT pas faire, et que rien n'empechait : afficher la
 * cle technique. Le backend rend `{"error": "cleaning_unavailable"}` -- une
 * cle, pas un message -- et `apiClient` la toasterait telle quelle sans le
 * `skipToast` que la page pose.
 */
const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MangaLabPage />
    </QueryClientProvider>,
  );
};

/** L'erreur telle que `apiClient` la construit : un `Error` porteur d'un `status`. */
const erreurHttp = (status: number, code = 'cleaning_unavailable') => {
  const error = new Error(code) as Error & { status?: number; code?: string };
  error.status = status;
  error.code = code;
  return error;
};

const deposerUneImage = async () => {
  const user = userEvent.setup();
  const fichier = new File(['x'], 'planche.png', { type: 'image/png' });
  const entree = document.querySelector<HTMLInputElement>('input[type="file"]');
  if (!entree) throw new Error("la page doit offrir un depot d'image");
  await user.upload(entree, fichier);
  return user;
};

describe('MangaLabPage — interface d’erreur', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('affiche le message DÉDIÉ quand le service est indisponible (503)', async () => {
    mockedApiClient.mockRejectedValue(erreurHttp(503));
    renderPage();

    const user = await deposerUneImage();
    await user.click(screen.getByRole('button', { name: /nettoyer|clean/i }));

    const alerte = await screen.findByRole('alert');
    expect(alerte).toHaveTextContent(/indisponible/i);
  });

  it('n’affiche JAMAIS la clé technique du backend', async () => {
    // `cleaning_unavailable` est une cle, pas un message : la montrer serait
    // une fuite d'implementation dans l'interface.
    mockedApiClient.mockRejectedValue(erreurHttp(503));
    renderPage();

    const user = await deposerUneImage();
    await user.click(screen.getByRole('button', { name: /nettoyer|clean/i }));

    await screen.findByRole('alert');
    expect(screen.queryByText(/cleaning_unavailable/)).toBeNull();
  });

  it('distingue une vraie panne (500) de l’indisponibilité', async () => {
    // Sans cette assertion, afficher le message « indisponible » pour TOUTE
    // erreur satisferait le premier test, et l'ecran mentirait sur la cause.
    mockedApiClient.mockRejectedValue(erreurHttp(500));
    renderPage();

    const user = await deposerUneImage();
    await user.click(screen.getByRole('button', { name: /nettoyer|clean/i }));

    const alerte = await screen.findByRole('alert');
    expect(alerte).toHaveTextContent(/erreur est survenue|error occurred/i);
    expect(alerte).not.toHaveTextContent(/indisponible/i);
  });

  it('distingue un SOLDE INSUFFISANT (402) du générique', async () => {
    // Le chemin LECTEUR (`translatePage.ts`) a une `InsufficientBalanceError`
    // dédiée depuis toujours ; le lab, lui, aplatissait le 402 sur « une
    // erreur est survenue ». Or les deux causes appellent des actions
    // opposées : recharger son solde d'un côté, réessayer plus tard de
    // l'autre. Dire « réessayez » à quelqu'un qui n'a plus de Bx est faux.
    mockedApiClient.mockRejectedValue(erreurHttp(402));
    renderPage();

    const user = await deposerUneImage();
    await user.click(screen.getByRole('button', { name: /nettoyer|clean/i }));

    const alerte = await screen.findByRole('alert');
    expect(alerte).toHaveTextContent(/solde|berrix|balance/i);
    expect(alerte).not.toHaveTextContent(/réessayez plus tard|try again later/i);
  });

  it('dit « le moteur se réveille » sur un 503 warming_up, pas « indisponible »', async () => {
    // Mesuré en prod le 2026-09-18 : FLUX chargeait (12 min), la page disait
    // « indisponible » pour un moteur qui travaillait.
    mockedApiClient.mockRejectedValue(erreurHttp(503, 'warming_up'));
    renderPage();
    const user = await deposerUneImage();
    await user.click(screen.getByRole('button', { name: /nettoyer|clean/i }));

    const alerte = await screen.findByRole('alert');
    expect(alerte).toHaveTextContent(/se réveille/);
    expect(alerte).not.toHaveTextContent(/indisponible/i);
  });

  it('dit « aucune bulle reconnue, rien débité » sur un 422', async () => {
    mockedApiClient.mockRejectedValue(erreurHttp(422, 'no_bubbles_detected'));
    renderPage();
    const user = await deposerUneImage();
    await user.click(screen.getByRole('button', { name: /nettoyer|clean/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      /Aucune bulle reconnue.*rien débité/,
    );
  });

  it('n’affiche aucune alerte tant que rien n’a échoué', async () => {
    mockedApiClient.mockResolvedValue({ status: 'success', image: 'QUJD' });
    renderPage();

    await deposerUneImage();

    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
  });
});

describe('MangaLabPage — disponibilité du moteur', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("dit la raison et n'offre plus l'outil quand le moteur est indisponible", async () => {
    mockedApiClient.mockImplementation((url: string) => {
      if (url === '/api/v1/labs/availability/') {
        return Promise.resolve({
          manga: { available: false, reason: 'aucun moteur configure pour clone_voice' },
        });
      }
      return Promise.reject(new Error(`appel inattendu : ${url}`));
    });
    renderPage();

    await screen.findByText(/aucun moteur configure pour clone_voice/);
    expect(screen.queryByRole('button', { name: /nettoyer|clean/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /traduire|translat/i })).not.toBeInTheDocument();
  });

  it('garde ses outils quand le moteur est explicitement disponible', async () => {
    mockedApiClient.mockImplementation((url: string) => {
      if (url === '/api/v1/labs/availability/') {
        return Promise.resolve({ manga: { available: true, reason: null } });
      }
      return Promise.reject(new Error(`appel inattendu : ${url}`));
    });
    renderPage();

    await waitFor(() =>
      expect(screen.getByRole('button', { name: /nettoyer|clean/i })).toBeInTheDocument(),
    );
  });
});
