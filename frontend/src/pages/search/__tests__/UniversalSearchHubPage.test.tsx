import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import UniversalSearchHubPage from '../UniversalSearchHubPage';

/**
 * Trois manières de chercher, une ligne de saisie, les résultats en étagère.
 * Le mode vidéo (« Nexus visuel — bientôt », index jamais constitué) et le
 * pied qui promettait Neo4j et un « index temporel » n'existent plus.
 */

const mockApi = vi.fn();
vi.mock('../../../utils/apiClient', () => ({
  apiClient: (...args: unknown[]) => mockApi(...args),
}));

const mockSearchByImage = vi.fn();
vi.mock('../../../features/search/services/searchService', () => ({
  searchService: {
    searchMedia: vi.fn(),
    searchByImage: (...args: unknown[]) => mockSearchByImage(...args),
  },
}));

vi.mock('../components/ExpertNexusPanel', () => ({
  default: ({ query }: { query: string }) => <div data-testid="expert-panel">expert: {query}</div>,
}));

let mockUser: Record<string, unknown> | null = { username: 'Tester' };
vi.mock('../../../store/authStore', () => ({
  useAuthStore: (selector: (s: { user: Record<string, unknown> | null }) => unknown) =>
    selector({ user: mockUser }),
}));

const RESULTS = [
  { id: 1, title: 'Berserk', type: 'Anime', year: 1997, rating: 87, image_url: 'https://x/b.jpg' },
  { id: 2, title: 'Berserk', type: 'Manga', year: 1989, rating: 93, image_url: 'https://x/m.jpg' },
  { id: 3, name: 'Nobutoshi Canna', type: 'Actor', image_url: null },
];

const renderAt = (route: string) => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[route]}>
        <UniversalSearchHubPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('UniversalSearchHubPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUser = { username: 'Tester' };
    mockApi.mockResolvedValue(RESULTS);
  });

  it('cherche par titre depuis l’URL et range les résultats en étagère, filtrables', async () => {
    renderAt('/search/?q=berserk');
    expect(await screen.findByRole('link', { name: /Berserk.*1997/ })).toHaveAttribute(
      'href',
      '/media/Anime/1/',
    );
    expect(screen.getByRole('link', { name: /Nobutoshi Canna/ })).toBeInTheDocument();
    expect(mockApi).toHaveBeenCalledWith('/api/v1/search/?q=berserk');

    fireEvent.click(screen.getByRole('button', { name: 'Manga' }));
    expect(screen.queryByRole('link', { name: /Berserk.*1997/ })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Berserk.*1989/ })).toBeInTheDocument();
  });

  it('dit « rien » avec la requête, pas « aucun résultat meta-data »', async () => {
    mockApi.mockResolvedValue([]);
    renderAt('/search/?q=zzzz');
    expect(await screen.findByText(/Rien pour « zzzz »/)).toBeInTheDocument();
  });

  it('propose la recherche par image aux comptes, avec sa cible, et l’envoie au service', async () => {
    mockSearchByImage.mockResolvedValue([RESULTS[1]]);
    renderAt('/search/');
    fireEvent.click(screen.getByRole('button', { name: 'Par image' }));
    fireEvent.click(screen.getByLabelText('un personnage'));
    const file = new File(['x'], 'cover.png', { type: 'image/png' });
    fireEvent.change(screen.getByLabelText('Image à comparer'), { target: { files: [file] } });
    await waitFor(() => expect(mockSearchByImage).toHaveBeenCalledWith(file, 'character'));
    expect(await screen.findByRole('link', { name: /Berserk.*1989/ })).toBeInTheDocument();
  });

  it('sans compte, la recherche par image et la question renvoient à la connexion', () => {
    mockUser = null;
    renderAt('/search/');
    fireEvent.click(screen.getByRole('button', { name: 'Par image' }));
    expect(screen.getAllByRole('link', { name: /Connectez-vous/ }).length).toBeGreaterThan(0);
    expect(screen.queryByLabelText('Image à comparer')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Par question' }));
    expect(screen.getByRole('link', { name: /Connectez-vous/ })).toHaveAttribute(
      'href',
      '/auth/login/',
    );
  });

  it('un 503 sur l’image dit que l’index n’est pas construit, jamais « aucun résultat »', async () => {
    const err = new Error('index missing') as Error & { status?: number };
    err.status = 503;
    mockSearchByImage.mockRejectedValue(err);
    renderAt('/search/?mode=image');
    const file = new File(['x'], 'cover.png', { type: 'image/png' });
    fireEvent.change(screen.getByLabelText('Image à comparer'), { target: { files: [file] } });
    expect(await screen.findByRole('alert')).toHaveTextContent(/n'a pas encore été construit/);
    expect(screen.queryByText(/Rien ne ressemble/)).not.toBeInTheDocument();
  });

  it('garde Expert comme mode en page (accepte encore ?mode=expert) et le relance à l’envoi', async () => {
    renderAt('/search/?q=berserk&mode=expert');
    expect(screen.getByRole('button', { name: 'Par question' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(screen.getByTestId('expert-panel')).toHaveTextContent('expert: berserk');
    expect(screen.queryByRole('link', { name: /Expert Nexus/i })).toBeNull();
  });

  it('n’a plus de mode vidéo ni de promesses de graphe ou d’index temporel', () => {
    renderAt('/search/');
    const text = document.body.textContent ?? '';
    expect(text).not.toMatch(/Nexus visuel|Bientôt|Neo4j|Temporal|Multimodal RAG|UNIVERSELLE/i);
  });
});

describe('UniversalSearchHubPage translations', () => {
  const files = [
    path.resolve(__dirname, '../UniversalSearchHubPage.tsx'),
    path.resolve(__dirname, '../../../features/search/searchErrors.ts'),
  ];
  const source = files.map((f) => fs.readFileSync(f, 'utf-8')).join('\n');
  const used = [...source.matchAll(/'search\.([a-zA-Z_0-9.]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  const lookup = (lang: string, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8')).search,
      );

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(25);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const missing = used.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
