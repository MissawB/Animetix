import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import VideoLabPage from '../VideoLabPage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

/**
 * Audit du 2026-09-10. Cas different des trois autres labos casses : ici le
 * chemin EXISTE, mais ce n'est pas celui du travail demande. La page postait
 * sur `/api/v1/labs/video/`, qui est `VideoLabDataView` — une vue de
 * metadonnees qui ne declare qu'un `get`, donc **405**. Le transfert de style
 * vit sur `labs/video/fatezero/`, et personne ne l'appelait.
 *
 * Un scan de chemins ne peut pas voir ce defaut-la (l'URL se resout), d'ou ce
 * test : c'est le couple (route, methode, champ) qui est le contrat.
 */
const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <VideoLabPage />
    </QueryClientProvider>,
  );
};

const deposerUneVideo = async () => {
  const user = userEvent.setup();
  const fichier = new File(['x'], 'scene.mp4', { type: 'video/mp4' });
  const entree = document.querySelector<HTMLInputElement>('input[type="file"]');
  if (!entree) throw new Error('la page doit offrir un depot de video');
  await user.upload(entree, fichier);
  return { user, fichier };
};

const URL_DISPONIBILITE = '/api/v1/labs/availability/';

/** Le premier appel est désormais celui de `useLabsAvailability` (Task 10),
 *  émis au montage — avant tout dépôt de vidéo. Les assertions de contrat
 *  portent sur l'appel de MUTATION, pas sur l'index 0. */
const appelMutation = () => {
  const appel = mockedApiClient.mock.calls.find(([url]) => url !== URL_DISPONIBILITE);
  if (!appel) throw new Error('aucun appel de mutation trouve');
  return appel;
};

describe('VideoLabPage — contrat du transfert de style', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApiClient.mockImplementation((url: string) => {
      if (url === URL_DISPONIBILITE) return Promise.resolve({});
      return Promise.resolve({ status: 'success' });
    });
  });

  it('poste sur la route du transfert de style, pas sur celle des metadonnees', async () => {
    renderPage();
    const { user } = await deposerUneVideo();

    await user.click(screen.getByRole('button', { name: /g[eé]n[eé]rer l'anime/i }));

    await waitFor(() => expect(appelMutation()).toBeDefined());
    expect(appelMutation()[0]).toBe('/api/v1/labs/video/fatezero/');
  });

  it('envoie la video sous le nom de champ que la vue lit (`video`)', async () => {
    renderPage();
    const { user, fichier } = await deposerUneVideo();

    await user.click(screen.getByRole('button', { name: /g[eé]n[eé]rer l'anime/i }));

    await waitFor(() => expect(appelMutation()).toBeDefined());
    const corps = appelMutation()[1]?.body as FormData;
    expect(corps).toBeInstanceOf(FormData);
    expect(corps.get('video')).toBe(fichier);
    expect(corps.get('studio_style')).toBeTruthy();
  });
});

describe('VideoLabPage — disponibilité du moteur', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('dit la raison et retire le formulaire quand le moteur est indisponible', async () => {
    mockedApiClient.mockImplementation((url: string) => {
      if (url === URL_DISPONIBILITE) {
        return Promise.resolve({
          video: { available: false, reason: 'aucun moteur configure pour clone_voice' },
        });
      }
      return Promise.reject(new Error(`appel inattendu : ${url}`));
    });
    renderPage();

    await screen.findByText(/aucun moteur configure pour clone_voice/);
    expect(
      screen.queryByRole('button', { name: /g[eé]n[eé]rer l'anime/i }),
    ).not.toBeInTheDocument();
  });

  it('garde le formulaire quand le moteur est explicitement disponible', async () => {
    mockedApiClient.mockImplementation((url: string) => {
      if (url === URL_DISPONIBILITE) {
        return Promise.resolve({ video: { available: true, reason: null } });
      }
      return Promise.reject(new Error(`appel inattendu : ${url}`));
    });
    renderPage();

    expect(
      await screen.findByRole('button', { name: /g[eé]n[eé]rer l'anime/i }),
    ).toBeInTheDocument();
  });
});
