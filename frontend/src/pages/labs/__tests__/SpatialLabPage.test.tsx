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
// Le vrai visualiseur crée un contexte WebGL que jsdom n'a pas : chargé à la
// paresseuse APRÈS la fin du test, il levait une erreur non gérée qui faisait
// échouer toute la suite en CI (2026-10-01). Ce test porte sur le contrat
// d'appel, pas sur le rendu 3D.
vi.mock('../../../components/three/GLBViewer', () => ({
  default: () => <div data-testid="glb-viewer" />,
}));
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

const URL_DISPONIBILITE = '/api/v1/labs/availability/';

/** Le premier appel est désormais celui de `useLabsAvailability` (Task 10),
 *  émis au montage — avant tout dépôt d'image. Les assertions de contrat
 *  portent sur l'appel de MUTATION, pas sur l'index 0. */
const appelMutation = () => {
  const appel = mockedApiClient.mock.calls.find(([url]) => url !== URL_DISPONIBILITE);
  if (!appel) throw new Error('aucun appel de mutation trouve');
  return appel;
};

describe('SpatialLabPage — contrat de la generation 3D', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApiClient.mockImplementation((url: string) => {
      if (url === URL_DISPONIBILITE) return Promise.resolve({});
      return Promise.resolve({ status: 'success' });
    });
  });

  it('poste sur la route 3D que Django sert reellement', async () => {
    renderPage();
    const { user } = await deposerUneImage();

    await user.click(screen.getByRole('button', { name: /mod[eè]le 3d/i }));

    await waitFor(() => expect(appelMutation()).toBeDefined());
    expect(appelMutation()[0]).toBe('/api/v1/labs/spatial/generate-3d/');
  });

  it("poste l'estimation de profondeur sur sa route dediee", async () => {
    renderPage();
    const { user, fichier } = await deposerUneImage();

    await user.click(screen.getByRole('button', { name: /profondeur|depth/i }));

    await waitFor(() => expect(appelMutation()).toBeDefined());
    expect(appelMutation()[0]).toBe('/api/v1/labs/spatial/depth/');
    const corps = appelMutation()[1]?.body as FormData;
    expect(corps.get('image')).toBe(fichier);
  });

  it('envoie le fichier sous le nom de champ que la vue lit (`image`)', async () => {
    renderPage();
    const { user, fichier } = await deposerUneImage();

    await user.click(screen.getByRole('button', { name: /mod[eè]le 3d/i }));

    await waitFor(() => expect(appelMutation()).toBeDefined());
    const corps = appelMutation()[1]?.body as FormData;
    expect(corps).toBeInstanceOf(FormData);
    expect(corps.get('image')).toBe(fichier);
  });
});

describe('SpatialLabPage — disponibilité du moteur', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('dit la raison et retire les outils quand le moteur est indisponible', async () => {
    mockedApiClient.mockImplementation((url: string) => {
      if (url === URL_DISPONIBILITE) {
        return Promise.resolve({
          spatial: { available: false, reason: 'aucun moteur configure pour clone_voice' },
        });
      }
      return Promise.reject(new Error(`appel inattendu : ${url}`));
    });
    renderPage();

    await screen.findByText(/aucun moteur configure pour clone_voice/);
    expect(screen.queryByRole('button', { name: /mod[eè]le 3d/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /profondeur|depth/i })).not.toBeInTheDocument();
  });

  it('garde ses outils quand le moteur est explicitement disponible', async () => {
    mockedApiClient.mockImplementation((url: string) => {
      if (url === URL_DISPONIBILITE) {
        return Promise.resolve({ spatial: { available: true, reason: null } });
      }
      return Promise.reject(new Error(`appel inattendu : ${url}`));
    });
    renderPage();

    expect(await screen.findByRole('button', { name: /mod[eè]le 3d/i })).toBeInTheDocument();
  });
});
