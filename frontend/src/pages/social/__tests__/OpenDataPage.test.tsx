import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import OpenDataPage from '../OpenDataPage';

/**
 * En prod le 2026-09-11, `/api/v1/mlops/open-data/` renvoie une liste VIDE (les
 * fichiers ne sont pas dans l'image) : la page ne doit pas afficher une boîte
 * « Aucun dataset ». Ce qui existe vraiment, ce sont deux jeux publics sur
 * Hugging Face (Apache 2.0), présentés avec une ligne réelle de chacun.
 */

const mockGetOpenDatasets = vi.fn();
const mockDownload = vi.fn();
vi.mock('../../../features/labs/services/labService', () => ({
  labService: {
    getOpenDatasets: () => mockGetOpenDatasets(),
    downloadDataset: (...args: unknown[]) => mockDownload(...args),
  },
}));

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <OpenDataPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('OpenDataPage', () => {
  beforeEach(() => vi.clearAllMocks());

  it('présente les deux jeux Hugging Face avec une ligne réelle de chacun', async () => {
    mockGetOpenDatasets.mockResolvedValue({ status: 'success', datasets: [] });
    renderPage();

    expect(screen.getByRole('heading', { name: /otaku gold dataset/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /otaku expert dataset/i })).toBeInTheDocument();
    expect(screen.getByText(/cherche son père qui est un Hunter/)).toBeInTheDocument();
    expect(screen.getByText(/Shorter Wong come from/)).toBeInTheDocument();

    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs).toEqual(
      expect.arrayContaining([
        'https://huggingface.co/datasets/MissawB/otaku-gold-dataset',
        'https://huggingface.co/datasets/MissawB/otaku-expert-dataset',
        'https://huggingface.co/MissawB/otaku-qwen38-27b-adapter',
        '/social/transparency/',
      ]),
    );
  });

  it('ne montre pas la section « téléchargement direct » quand l’API ne renvoie rien (état réel de la prod)', async () => {
    mockGetOpenDatasets.mockResolvedValue({ status: 'success', datasets: [] });
    renderPage();
    await waitFor(() => expect(mockGetOpenDatasets).toHaveBeenCalled());

    expect(screen.queryByText(/téléchargement direct/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/aucun dataset/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /télécharger/i })).not.toBeInTheDocument();
  });

  it('liste les fichiers directs quand l’API en renvoie, avec taille et date', async () => {
    mockGetOpenDatasets.mockResolvedValue({
      status: 'success',
      datasets: [
        {
          id: 'dpo_pairs',
          name: 'Paires DPO validées',
          description: 'Préférences validées à la main.',
          format: 'JSONL',
          size_bytes: 2_621_440,
          updated_at: '2026-09-01T10:00:00Z',
        },
      ],
    });
    renderPage();

    expect(await screen.findByText('Paires DPO validées')).toBeInTheDocument();
    expect(screen.getByText(/2[.,]5 Mo/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /télécharger/i })).toBeInTheDocument();
  });

  it('ne parle plus de « rédigé en français » : le jeu expert mêle français et anglais', async () => {
    mockGetOpenDatasets.mockResolvedValue({ status: 'success', datasets: [] });
    const { container } = renderPage();
    expect(container.textContent).not.toMatch(/rédigé en français/i);
    expect(container.textContent).not.toMatch(/synchronisation/i);
  });
});

describe('OpenDataPage translations', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../OpenDataPage.tsx'), 'utf-8');
  const used = [...source.matchAll(/'social\.opendata\.([a-zA-Z_0-9.]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  const lookup = (lang: string, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8')).social
          ?.opendata,
      );

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(10);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const missing = used.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
