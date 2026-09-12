import React from 'react';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import TransparencyPage from '../TransparencyPage';

/**
 * Relevé en production le 2026-09-11 : 0 retour, aucune évaluation, dérive
 * « pas de point de référence », score éthique null. La page affichait
 * par-dessus un comparatif codé en dur (« Qwen3.5-9B, DPO continu, ELO 1248 »)
 * qui ne correspondait à rien. Ces tests tiennent la règle inverse : un blanc
 * se dit en toutes lettres, un chiffre vient de l'API, et rien n'est inventé.
 */

const mockApi = vi.fn();
vi.mock('../../../utils/apiClient', () => ({
  apiClient: (...args: unknown[]) => mockApi(...args),
}));

vi.mock('../components/TransparencyEvolutionChart', () => ({
  TransparencyEvolutionChart: ({ timeline }: { timeline: unknown[] }) => (
    <div data-testid="evolution-chart">{timeline.length} points</div>
  ),
}));

const EMPTY = {
  status: 'synchronized',
  global_metrics: {
    total_feedbacks: 0,
    community_satisfaction: 0,
    knowledge_nodes: 25386,
    model_version: 'otaku-qwen3.8:27b',
    last_training: null,
    uptime: null,
  },
  model_uptime: null,
  recent_evals: 3,
  min_eval_sample: 20,
  window_days: 30,
  evolution_timeline: [],
  sota_benchmarks: [],
  embedding_drift: {
    anime: { status: 'unknown', message: 'No baseline found for comparison' },
    manga: { status: 'unknown', message: 'No baseline found for comparison' },
    character: { status: 'unknown', message: 'No baseline found for comparison' },
  },
  ethics_score: null,
  ethics_audit: { safety_compliance: null, hallucination_rate: null },
};

const FILLED = {
  ...EMPTY,
  global_metrics: {
    ...EMPTY.global_metrics,
    total_feedbacks: 1240,
    community_satisfaction: 0.71,
    last_training: '2026-09-05',
  },
  recent_evals: 96,
  evolution_timeline: [
    { date: '2026-08', accuracy: 0.81 },
    { date: '2026-09', accuracy: 0.84 },
  ],
  embedding_drift: {
    anime: { status: 'healthy', p_value: 0.42, sample_size: 500 },
    manga: { status: 'alert', p_value: 0.01, sample_size: 500 },
    character: { status: 'unknown', message: 'No baseline found for comparison' },
  },
  ethics_audit: { safety_compliance: null, hallucination_rate: 0.04 },
};

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <TransparencyPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('TransparencyPage', () => {
  beforeEach(() => vi.clearAllMocks());

  it('écrit les blancs en toutes lettres quand rien n’est mesuré (état réel de la prod)', async () => {
    mockApi.mockResolvedValue(EMPTY);
    renderPage();

    const register = await screen.findByRole('table');
    expect(register).toHaveTextContent('otaku-qwen3.8:27b');
    expect(register).toHaveTextContent(/25.?386/);
    expect(register).toHaveTextContent(/aucun pour l’instant/i);
    expect(register).toHaveTextContent(/3 sur 30 jours, moins de 20 : pas de taux publié/i);
    expect(register).toHaveTextContent(/pas de point de référence/i);
    expect(register).toHaveTextContent(/aucune/i);
    expect(screen.queryByTestId('evolution-chart')).not.toBeInTheDocument();
  });

  it('montre les chiffres quand ils existent, sur les mêmes lignes', async () => {
    mockApi.mockResolvedValue(FILLED);
    renderPage();

    const register = await screen.findByRole('table');
    expect(register).toHaveTextContent(/1.?240 reçus, 71 % positifs/i);
    expect(register).toHaveTextContent(/96 sur 30 jours, 4 % d’hallucinations/i);
    expect(register).toHaveTextContent(/stable/i);
    expect(register).toHaveTextContent(/dérive détectée/i);
    expect(screen.getByTestId('evolution-chart')).toHaveTextContent('2 points');
  });

  it('publie les deux mesures du modèle ajusté avec leur jeu de test, et ne parle plus de « Champion »', async () => {
    mockApi.mockResolvedValue(EMPTY);
    renderPage();
    await screen.findByRole('table');

    const text = document.body.textContent ?? '';
    expect(text).toMatch(/0,34 contre 0,47/);
    expect(text).toMatch(/0,43 contre 0,33/);
    expect(text).not.toMatch(/champion/i);
    expect(text).not.toMatch(/nexus/i);
    expect(text).not.toMatch(/DPO/);
    expect(text).not.toMatch(/ELO/);
  });

  it('mène aux pages de preuve : adaptateur public, open data, papiers, confidentialité', async () => {
    mockApi.mockResolvedValue(EMPTY);
    renderPage();
    await screen.findByRole('table');

    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs).toEqual(
      expect.arrayContaining([
        'https://huggingface.co/MissawB/otaku-qwen38-27b-adapter',
        '/social/open-data/',
        '/research/papers/',
        '/privacy/',
      ]),
    );
  });

  it('dit que le relevé n’a pas pu être chargé plutôt que de rendre une page vide', async () => {
    mockApi.mockRejectedValue(new Error('boom'));
    renderPage();
    expect(await screen.findByText(/relevé n’a pas pu être chargé/i)).toBeInTheDocument();
  });
});

describe('TransparencyPage translations', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../TransparencyPage.tsx'), 'utf-8');
  const used = [...source.matchAll(/'social\.transparency\.([a-zA-Z_0-9.]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  const lookup = (lang: string, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8')).social
          ?.transparency,
      );

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(15);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const missing = used.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
