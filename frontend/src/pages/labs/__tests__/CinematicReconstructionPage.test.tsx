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

describe('CinematicReconstructionPage — contrat de la reconstruction', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApiClient.mockResolvedValue({ status: 'success', frames: [] });
  });

  it('poste sur la route que Django sert reellement', async () => {
    renderPage();
    const { user } = await deposerUneVideo();

    await user.click(screen.getByRole('button', { name: /reconstru/i }));

    await waitFor(() => expect(mockedApiClient).toHaveBeenCalled());
    expect(mockedApiClient.mock.calls[0][0]).toBe('/api/v1/labs/spatial/cinematic/');
  });

  it('envoie la video sous le nom de champ que la vue lit (`video`)', async () => {
    renderPage();
    const { user, fichier } = await deposerUneVideo();

    await user.click(screen.getByRole('button', { name: /reconstru/i }));

    await waitFor(() => expect(mockedApiClient).toHaveBeenCalled());
    const corps = mockedApiClient.mock.calls[0][1]?.body as FormData;
    expect(corps).toBeInstanceOf(FormData);
    expect(corps.get('video')).toBe(fichier);
  });
});
