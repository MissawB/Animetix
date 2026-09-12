import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import CinematicReconstructionPage from '../CinematicReconstructionPage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

/**
 * Audit du 2026-09-10 : la page appelait
 * `/api/v1/spatial-lab/cinematic-reconstruction/`, que rien ne sert — Django
 * expose `labs/spatial/cinematic/` — et postait la video sous `video_file`
 * quand `CinematicReconstructionView` lit `request.FILES.get("video")`.
 *
 * A noter, parce que ca a brouille le diagnostic pendant des mois : cette
 * page etait la SEULE des six a poser correctement `isFormData`. Elle passait
 * donc pour saine dans l'analyse de septembre, alors qu'elle etait morte deux
 * crans plus tot.
 */
const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <CinematicReconstructionPage />
    </QueryClientProvider>,
  );
};

const deposerUneVideo = async () => {
  const user = userEvent.setup();
  const fichier = new File(['x'], 'plan.mp4', { type: 'video/mp4' });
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

describe('CinematicReconstructionPage — contrat de la reconstruction', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApiClient.mockImplementation((url: string) => {
      if (url === URL_DISPONIBILITE) return Promise.resolve({});
      return Promise.resolve({ status: 'success', frames: [] });
    });
  });

  it('poste sur la route que Django sert reellement', async () => {
    renderPage();
    const { user } = await deposerUneVideo();

    await user.click(screen.getByRole('button', { name: /reconstru/i }));

    await waitFor(() => expect(appelMutation()).toBeDefined());
    expect(appelMutation()[0]).toBe('/api/v1/labs/spatial/cinematic/');
  });

  it('envoie la video sous le nom de champ que la vue lit (`video`)', async () => {
    renderPage();
    const { user, fichier } = await deposerUneVideo();

    await user.click(screen.getByRole('button', { name: /reconstru/i }));

    await waitFor(() => expect(appelMutation()).toBeDefined());
    const corps = appelMutation()[1]?.body as FormData;
    expect(corps).toBeInstanceOf(FormData);
    expect(corps.get('video')).toBe(fichier);
  });
});

describe('CinematicReconstructionPage — disponibilité du moteur', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('dit la raison et retire le formulaire quand le moteur est indisponible', async () => {
    mockedApiClient.mockImplementation((url: string) => {
      if (url === URL_DISPONIBILITE) {
        return Promise.resolve({
          cinematic: { available: false, reason: 'aucun moteur configure pour clone_voice' },
        });
      }
      return Promise.reject(new Error(`appel inattendu : ${url}`));
    });
    renderPage();

    await screen.findByText(/aucun moteur configure pour clone_voice/);
    expect(screen.queryByRole('button', { name: /reconstru/i })).not.toBeInTheDocument();
  });

  it('garde le formulaire quand le moteur est explicitement disponible', async () => {
    mockedApiClient.mockImplementation((url: string) => {
      if (url === URL_DISPONIBILITE) {
        return Promise.resolve({ cinematic: { available: true, reason: null } });
      }
      return Promise.reject(new Error(`appel inattendu : ${url}`));
    });
    renderPage();

    expect(await screen.findByRole('button', { name: /reconstru/i })).toBeInTheDocument();
  });
});
