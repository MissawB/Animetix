import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import { QueryClientProvider, QueryClient } from '@tanstack/react-query';
import fs from 'node:fs';
import path from 'node:path';
import CharacterDetailPage from '../CharacterDetailPage';
import { apiClient } from '../../../utils/apiClient';

/**
 * La fiche dit ce que la base porte : nom, portrait, biographie, favoris, les
 * œuvres résolues côté serveur (`appears_in`) et les personnages de la
 * première d'entre elles. Les « Archétype : Analytique », « Alignement :
 * Neutre Bon », « Calcul des relations en cours… » codés en dur ont disparu.
 */

vi.mock('../../../utils/apiClient', () => ({
  apiClient: vi.fn(),
}));

const mockedApiClient = vi.mocked(apiClient);

const GUTS = {
  id: '422',
  title: 'Guts',
  image: 'https://img/guts.png',
  description: 'Guts is the protagonist of Berserk.',
  popularity: 23218,
  media_type: 'Character',
  appears_in: [
    { id: '33', media_type: 'Anime', title: 'Kenpuu Denki Berserk', image: null, year: 1997 },
    { id: '22', media_type: 'Manga', title: 'Kenpuu Denki Berserk', image: null, year: 1989 },
  ],
};

const answer = (url: string) => {
  if (url.startsWith('/api/v1/media/Character/')) return Promise.resolve(GUTS);
  if (url.startsWith('/api/v1/media/Anime/33/characters/'))
    return Promise.resolve({
      characters: [
        { id: '422', name: 'Guts', image: null },
        { id: '424', name: 'Griffith', image: null },
      ],
      total: 14,
    });
  return Promise.reject(new Error(`unexpected ${url}`));
};

const renderAt = (route = '/character/422/') => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path="/character/:characterId/" element={<CharacterDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('CharacterDetailPage', () => {
  beforeEach(() => {
    mockedApiClient.mockReset();
    document.title = '';
  });

  it('renders loading state', () => {
    mockedApiClient.mockReturnValue(new Promise(() => {}));
    const { container } = renderAt();
    expect(container.querySelector('.animate-pulse')).toBeTruthy();
  });

  it('dit « introuvable » sur une erreur, et le titre de l’onglet ne ment pas', async () => {
    mockedApiClient.mockRejectedValue(new Error('404'));
    renderAt();
    expect(await screen.findByText(/Personnage introuvable/i)).toBeInTheDocument();
    expect(document.title).toMatch(/introuvable|Animetix/i);
  });

  it('montre le portrait, les favoris, l’œuvre d’origine et les œuvres, chacune liée à sa fiche', async () => {
    mockedApiClient.mockImplementation(answer as typeof apiClient);
    renderAt();
    expect(await screen.findByRole('heading', { level: 1, name: 'Guts' })).toBeInTheDocument();
    expect(screen.getByText('Guts is the protagonist of Berserk.')).toBeInTheDocument();
    expect(document.body.textContent).toMatch(/23[\s  ]?218 favoris/);
    // l'origine sous le nom, puis la liste des œuvres : anime et manga
    const links = screen.getAllByRole('link', { name: /Kenpuu Denki Berserk/ });
    expect(links.map((a) => a.getAttribute('href'))).toEqual(
      expect.arrayContaining(['/media/Anime/33/', '/media/Manga/22/']),
    );
    expect(document.title).toBe('Guts — Animetix');
  });

  it('propose les personnages de la même œuvre, sans le personnage lui-même', async () => {
    mockedApiClient.mockImplementation(answer as typeof apiClient);
    renderAt();
    expect(await screen.findByRole('link', { name: /Griffith/ })).toHaveAttribute(
      'href',
      '/character/424/',
    );
    expect(screen.queryByRole('link', { name: /^Guts$/ })).toBeNull();
    expect(mockedApiClient).toHaveBeenCalledWith('/api/v1/media/Anime/33/characters/?limit=13');
  });

  it('sans œuvre rattachée, le dit en toutes lettres et n’invente rien', async () => {
    mockedApiClient.mockResolvedValue({ ...GUTS, appears_in: [], popularity: 0 });
    renderAt();
    await screen.findByRole('heading', { level: 1, name: 'Guts' });
    expect(screen.getByText(/aucune œuvre du catalogue/)).toBeInTheDocument();
    expect(screen.queryByText(/favoris/)).toBeNull();
    expect(document.body.textContent).not.toMatch(
      /Archétype|Alignement|Nexus|Analytique|Neutre Bon/,
    );
  });
});

describe('CharacterDetailPage translations', () => {
  const files = [
    path.resolve(__dirname, '../CharacterDetailPage.tsx'),
    path.resolve(__dirname, '../StaffDetailPage.tsx'),
    path.resolve(__dirname, '../components/PersonHero.tsx'),
  ];
  const source = files.map((f) => fs.readFileSync(f, 'utf-8')).join('\n');
  const used = [...source.matchAll(/'(media\.person\.[a-zA-Z_0-9]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(15);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites (clés plates)', (lang) => {
    const table = JSON.parse(
      fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8'),
    );
    const missing = used.filter((key) => typeof table[key] !== 'string');
    expect(missing).toEqual([]);
  });
});
