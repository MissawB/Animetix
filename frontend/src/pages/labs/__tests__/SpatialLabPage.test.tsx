import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import SpatialLabPage from '../SpatialLabPage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

/**
 * Audit du 2026-09-10 : la page appelait `/api/v1/spatial-lab/generate-3d/`,
 * que l'urlconf ne sert pas (Django expose `labs/spatial/generate-3d/`), et
 * postait le fichier sous `image_file` quand `Generate3DDataView` lit
 * `request.FILES.get("image")`. Deux fautes qui se cumulent : corriger le
 * chemin seul aurait échangé un 404 contre un 400 « Image file is required ».
 *
 * Ce test verrouille le contrat des deux côtés — l'URL et le nom du champ.
 */
const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <SpatialLabPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

const deposerUneImage = async () => {
  const user = userEvent.setup();
  const fichier = new File(['x'], 'affiche.png', { type: 'image/png' });
  const entree = document.querySelector<HTMLInputElement>('input[type="file"]');
  if (!entree) throw new Error("la page doit offrir un depot d'image");
  await user.upload(entree, fichier);
  return { user, fichier };
};

describe('SpatialLabPage — contrat de la generation 3D', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApiClient.mockResolvedValue({ status: 'success' });
  });

  it('poste sur la route 3D que Django sert reellement', async () => {
    renderPage();
    const { user } = await deposerUneImage();

    await user.click(screen.getByRole('button', { name: /mod[eè]le 3d/i }));

    await waitFor(() => expect(mockedApiClient).toHaveBeenCalled());
    expect(mockedApiClient.mock.calls[0][0]).toBe('/api/v1/labs/spatial/generate-3d/');
  });

  it("poste l'estimation de profondeur sur sa route dediee", async () => {
    renderPage();
    const { user, fichier } = await deposerUneImage();

    await user.click(screen.getByRole('button', { name: /profondeur|depth/i }));

    await waitFor(() => expect(mockedApiClient).toHaveBeenCalled());
    expect(mockedApiClient.mock.calls[0][0]).toBe('/api/v1/labs/spatial/depth/');
    const corps = mockedApiClient.mock.calls[0][1]?.body as FormData;
    expect(corps.get('image')).toBe(fichier);
  });

  it('envoie le fichier sous le nom de champ que la vue lit (`image`)', async () => {
    renderPage();
    const { user, fichier } = await deposerUneImage();

    await user.click(screen.getByRole('button', { name: /mod[eè]le 3d/i }));

    await waitFor(() => expect(mockedApiClient).toHaveBeenCalled());
    const corps = mockedApiClient.mock.calls[0][1]?.body as FormData;
    expect(corps).toBeInstanceOf(FormData);
    expect(corps.get('image')).toBe(fichier);
  });
});
