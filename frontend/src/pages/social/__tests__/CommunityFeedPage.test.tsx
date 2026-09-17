import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClientProvider, QueryClient } from '@tanstack/react-query';
import fs from 'node:fs';
import path from 'node:path';
import CommunityFeedPage from '../CommunityFeedPage';
import { fusionService } from '../../../features/social/services/fusionService';
import { CreativeFusion } from '../../../types';

/**
 * Le fil : les fusions publiées, leur auteur, le cœur — et plus rien
 * d'inventé (compteur de commentaires, boutons morts, filtres factices,
 * « Nexus Trends »).
 */

// The page imports a singleton queryClient whose module performs IndexedDB
// persistence on import (unavailable in jsdom). Stub it with a plain client.
vi.mock('../../../utils/queryClient', async () => {
  const { QueryClient } = await import('@tanstack/react-query');
  return { queryClient: new QueryClient() };
});
vi.mock('../../../features/social/services/fusionService', () => ({
  fusionService: { getFeed: vi.fn(), likeFusion: vi.fn(), remixFusion: vi.fn() },
}));
const mockedGetFeed = vi.mocked(fusionService.getFeed);
const mockedLikeFusion = vi.mocked(fusionService.likeFusion);

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <CommunityFeedPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

const fusion = (overrides: Partial<CreativeFusion>): CreativeFusion => ({
  id: 1,
  title_a: 'Naruto',
  title_b: 'Bleach',
  media_type_a: 'Anime',
  media_type_b: 'Anime',
  image_url: undefined,
  scenario_text: 'An epic crossover scenario between two shonen worlds.',
  likes_count: 3,
  creator_name: 'Kishimoto',
  is_liked: false,
  ...overrides,
});

describe('CommunityFeedPage', () => {
  beforeEach(() => {
    mockedGetFeed.mockReset();
    mockedLikeFusion.mockReset();
  });

  it('sans fusion publiée, le dit et mène à la forge', async () => {
    mockedGetFeed.mockResolvedValue([]);
    renderPage();
    expect(await screen.findByText(/Rien n’a encore été publié/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Fusionner deux œuvres' })).toHaveAttribute(
      'href',
      '/forge/',
    );
  });

  it('montre chaque fusion : les deux œuvres, l’auteur, le scénario et le cœur réel', async () => {
    mockedGetFeed.mockResolvedValue([
      fusion({}),
      fusion({
        id: 2,
        title_a: 'Berserk',
        title_b: 'Claymore',
        likes_count: 0,
        is_liked: true,
        creator_name: '',
        scenario_text: 'Deux épées.',
      }),
    ]);
    renderPage();
    expect(
      await screen.findByRole('heading', { level: 2, name: /Naruto × Bleach/ }),
    ).toBeInTheDocument();
    expect(screen.getByText('par Kishimoto, anime × anime')).toBeInTheDocument();
    expect(screen.getByText(/An epic crossover/)).toBeInTheDocument();
    expect(screen.getByText('par quelqu’un, anime × anime')).toBeInTheDocument();
    const hearts = screen.getAllByRole('button', { name: 'Aimer' });
    expect(hearts[0]).toHaveAttribute('aria-pressed', 'false');
    expect(hearts[0]).toHaveTextContent('3');
    expect(hearts[1]).toHaveAttribute('aria-pressed', 'true');
    expect(document.body.textContent).not.toMatch(/Nexus|TENDANCES|IA PICKS|Trends/);
  });

  it('le cœur envoie le like de la bonne fusion', async () => {
    mockedGetFeed.mockResolvedValue([fusion({ id: 99 })]);
    mockedLikeFusion.mockResolvedValue({ status: 'liked', likes_count: 4 });
    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: 'Aimer' }));
    await waitFor(() => expect(mockedLikeFusion).toHaveBeenCalledWith(99));
  });
});

describe('CommunityFeedPage translations', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../CommunityFeedPage.tsx'), 'utf-8');
  const used = [...source.matchAll(/'social\.feed\.([a-zA-Z_0-9]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const block = JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8'))
      .social.feed;
    expect(used.length).toBeGreaterThan(5);
    expect(used.filter((key) => typeof block[key] !== 'string')).toEqual([]);
  });
});
