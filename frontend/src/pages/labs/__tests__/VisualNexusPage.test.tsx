import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import VisualNexusPage from '../VisualNexusPage';
import { apiClient } from '../../../utils/apiClient';
import { useAuthStore } from '../../../store/authStore';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

const URL_METADONNEES = '/api/v1/labs/video/';
const URL_RECHERCHE = '/api/v1/labs/video/search/';

/**
 * Audit du 2026-09-10 : le Visual Nexus n'a qu'un seul appel, `labs/video/search/`,
 * dont l'index (`video_temporal`) n'est peuple par personne — son unique writer
 * est admin et sans point d'entree. `VideoLabDataView` expose `video_rag_available`
 * exactement pour ca, et le hub de recherche le lit deja ; cette page, non : elle
 * se presentait comme operationnelle et rendait un 503 a chaque essai.
 *
 * Le contrat teste ici : la page LIT le drapeau, et quand il est faux elle le dit
 * au visiteur et n'envoie plus la recherche.
 */
const repondreSelon = (reponses: Record<string, unknown>) => {
  mockedApiClient.mockImplementation((url: string) => {
    const cle = Object.keys(reponses).find((prefixe) => url.startsWith(prefixe));
    if (!cle) return Promise.reject(new Error(`appel inattendu : ${url}`));
    return Promise.resolve(reponses[cle]);
  });
};

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <VisualNexusPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

// La recherche porte sa requete en query string : on compare le chemin, pas l'URL entiere.
const appelsVers = (url: string) =>
  mockedApiClient.mock.calls.filter(([u]) => u === url || u.startsWith(`${url}?`));

describe('VisualNexusPage — honnetete sur un index vide', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAuthStore.setState({ isAuthenticated: true });
  });

  it("lit la disponibilite du Video-RAG a l'ouverture, comme le hub de recherche", async () => {
    repondreSelon({ [URL_METADONNEES]: { video_rag_available: true } });
    renderPage();

    await waitFor(() => expect(appelsVers(URL_METADONNEES)).toHaveLength(1));
  });

  it("dit que l'index est vide et n'envoie pas la recherche quand le drapeau est faux", async () => {
    repondreSelon({
      [URL_METADONNEES]: { video_rag_available: false },
      [URL_RECHERCHE]: { results: [] },
    });
    renderPage();

    await screen.findByText(/bient[oô]t/i);

    // Une suggestion est le chemin le plus court vers une recherche : elle
    // doit etre neutralisee, pas seulement le bouton principal.
    const user = userEvent.setup();
    const suggestion = screen.queryByRole('button', { name: /duel au sabre/i });
    if (suggestion) await user.click(suggestion);

    expect(appelsVers(URL_RECHERCHE)).toHaveLength(0);
  });

  it('laisse la recherche partir quand le drapeau est vrai', async () => {
    repondreSelon({
      [URL_METADONNEES]: { video_rag_available: true },
      [URL_RECHERCHE]: { results: [] },
    });
    renderPage();
    await waitFor(() => expect(appelsVers(URL_METADONNEES)).toHaveLength(1));

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /duel au sabre/i }));

    await waitFor(() => expect(appelsVers(URL_RECHERCHE)).toHaveLength(1));
    expect(screen.queryByText(/bient[oô]t/i)).not.toBeInTheDocument();
  });
});
