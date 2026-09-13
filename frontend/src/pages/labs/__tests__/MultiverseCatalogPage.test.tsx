import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import MultiverseCatalogPage from '../MultiverseCatalogPage';

/** Le catalogue : registre, recherche, genres réels, tri, pages, fiche au clic. */

const mockApi = vi.fn();
vi.mock('../../../utils/apiClient', () => ({
  apiClient: (...args: unknown[]) => mockApi(...args),
}));

const tower = {
  id: 7,
  name: 'La Tour de Pluie',
  genre: 'Cyberpunk',
  description: 'Une cité verticale où la pluie ne s’arrête jamais.',
  cosmology: 'Le monde est une tour.',
  factions: [{ name: 'La Guilde des Ascenseurs', description: 'Ceux qui montent.' }],
  characters: [{ name: 'Mizu Kaen', role: 'Réparatrice de câbles.', power_level: 4200 }],
  episodes: [{ number: 1, title: 'Rez-de-chaussée', summary: 'Un sous-sol.' }],
  created_at: '2026-09-12T10:00:00Z',
  creator_name: 'missaw',
};
const dunes = {
  ...tower,
  id: 8,
  name: 'Les Dunes de Sel',
  genre: 'Fantasy',
  characters: [],
  creator_name: null,
};

const page = (results: unknown[], over: Partial<Record<string, unknown>> = {}) => ({
  results,
  pagination: {
    page: 1,
    page_size: 12,
    total: results.length,
    total_pages: 1,
    has_next: false,
    has_previous: false,
    ...over,
  },
  filters: {},
  available_genres: [
    { name: 'Cyberpunk', count: 1 },
    { name: 'Fantasy', count: 1 },
  ],
});

const renderPage = () =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter>
        <MultiverseCatalogPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );

describe('MultiverseCatalogPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockApi.mockResolvedValue(page([tower, dunes]));
  });

  it('liste les univers conservés en registre : nom, genre, personnages, auteur, date', async () => {
    renderPage();
    expect(
      await screen.findByRole('heading', { level: 2, name: '2 univers conservés' }),
    ).toBeInTheDocument();
    const rows = screen.getAllByRole('row').slice(1); // sans l'en-tête
    expect(rows[0]).toHaveTextContent(/La Tour de Pluie.*Cyberpunk.*1.*missaw.*12 septembre 2026/);
    expect(rows[1]).toHaveTextContent(/Les Dunes de Sel.*Fantasy.*0.*—/);
    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent);
    expect(headers.join(' ')).toMatch(/Univers.*Genre.*Personnages.*Écrit pour.*Date/);
    expect(document.body.textContent).not.toMatch(/Gallery|IA\b|3D|Synthétique/);
  });

  it('recherche, genre et tri repartent en page 1 et passent à l’API', async () => {
    renderPage();
    await screen.findByRole('button', { name: /La Tour de Pluie/ });
    fireEvent.click(screen.getByRole('button', { name: 'Fantasy (1)' }));
    await waitFor(() =>
      expect(mockApi).toHaveBeenLastCalledWith(expect.stringContaining('genre=Fantasy')),
    );
    fireEvent.click(screen.getByRole('button', { name: /Univers/ }));
    await waitFor(() =>
      expect(mockApi).toHaveBeenLastCalledWith(expect.stringContaining('sort=name')),
    );
    fireEvent.change(screen.getByLabelText('Chercher un univers'), { target: { value: 'pluie' } });
    await waitFor(() =>
      expect(mockApi).toHaveBeenLastCalledWith(expect.stringContaining('search=pluie')),
    );
    expect(mockApi.mock.calls.at(-1)![0]).toContain('page=1');
  });

  it('un clic ouvre la fiche entière sous le registre, avec le PDF', async () => {
    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: /La Tour de Pluie/ }));
    expect(screen.getByRole('heading', { level: 3, name: 'La Tour de Pluie' })).toBeInTheDocument();
    expect(screen.getByText('La Guilde des Ascenseurs')).toBeInTheDocument();
    expect(screen.getByText('Mizu Kaen')).toBeInTheDocument();
    expect(screen.getByText('Rez-de-chaussée')).toBeInTheDocument();
    // les repères chiffrés de la fiche
    expect(
      screen.getByText('Personnages', { selector: 'dt' }).nextElementSibling,
    ).toHaveTextContent('1');
    expect(screen.getByText(/puissance 4[\s\u202f\u00a0]?200/)).toBeInTheDocument();

    // le PDF passe par l'API (jeton, proxy) et se télécharge
    const create = vi.fn(() => 'blob:fiche');
    const revoke = vi.fn();
    Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke });
    mockApi.mockImplementation((url: string, init?: { responseType?: string }) =>
      init?.responseType === 'blob' && url.includes('export-pdf')
        ? Promise.resolve(new Blob(['%PDF'], { type: 'application/pdf' }))
        : Promise.resolve(page([tower, dunes])),
    );
    fireEvent.click(screen.getByRole('button', { name: 'La fiche en PDF' }));
    await waitFor(() =>
      expect(mockApi).toHaveBeenCalledWith(
        '/api/v1/multiverse/La%20Tour%20de%20Pluie/export-pdf/',
        {
          responseType: 'blob',
        },
      ),
    );
    await waitFor(() => expect(revoke).toHaveBeenCalledWith('blob:fiche'));
    fireEvent.click(screen.getByRole('button', { name: 'Refermer' }));
    expect(screen.queryByRole('heading', { level: 3, name: 'La Tour de Pluie' })).toBeNull();
  });

  it('quand la fiche PDF ne peut pas être produite, le dit en clair', async () => {
    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: /La Tour de Pluie/ }));
    mockApi.mockImplementation((url: string, init?: { responseType?: string }) =>
      init?.responseType === 'blob'
        ? Promise.reject(new Error('500'))
        : Promise.resolve(page([tower, dunes])),
    );
    fireEvent.click(screen.getByRole('button', { name: 'La fiche en PDF' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/n’a pas pu être produite/);
  });

  it('les pages se tournent en mots', async () => {
    mockApi.mockResolvedValue(page([tower], { total: 30, total_pages: 3, has_next: true }));
    renderPage();
    expect(await screen.findByText('page 1 / 3')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Précédente' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Suivante' }));
    await waitFor(() =>
      expect(mockApi).toHaveBeenLastCalledWith(expect.stringContaining('page=2')),
    );
  });

  it('vide : le dit et mène au studio', async () => {
    mockApi.mockResolvedValue({ ...page([]), available_genres: [] });
    renderPage();
    expect(await screen.findByText(/Rien de conservé pour l’instant/)).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: 'Synthétiser un univers' })[0]).toHaveAttribute(
      'href',
      '/lab/multiverse/',
    );
    expect(screen.queryByLabelText('Chercher un univers')).toBeNull();
  });
});

describe('Multiverse translations (studio, catalogue, fiche)', () => {
  const files = [
    path.resolve(__dirname, '../MultiverseCatalogPage.tsx'),
    path.resolve(__dirname, '../MultiverseStudioPage.tsx'),
    path.resolve(__dirname, '../../../features/labs/components/Multiverse/UniverseSheet.tsx'),
  ];
  const source = files.map((f) => fs.readFileSync(f, 'utf-8')).join('\n');
  const used = [...source.matchAll(/'labs\.multiverse\.([a-zA-Z_0-9]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const block = JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8'))
      .labs.multiverse;
    expect(used.length).toBeGreaterThan(40);
    expect(used.filter((key) => typeof block[key] !== 'string')).toEqual([]);
  });
});
