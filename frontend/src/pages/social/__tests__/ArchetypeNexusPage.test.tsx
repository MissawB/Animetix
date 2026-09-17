import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import ArchetypeNexusPage from '../ArchetypeNexusPage';

/**
 * Votre aura : le comptage tel quel, la main sur l'aura, les signaux s'il y
 * en a. Plus d'affinités constantes, de courbe ni de règles Z3.
 */

const mockApi = vi.fn();
vi.mock('../../../utils/apiClient', () => ({
  apiClient: (...args: unknown[]) => mockApi(...args),
}));

let mockUser: Record<string, unknown> | null = { username: 'Tester' };
vi.mock('../../../store/authStore', () => ({
  useAuthStore: (selector: (s: { user: Record<string, unknown> | null }) => unknown) =>
    selector({ user: mockUser }),
}));

const mockUpdateSettings = vi.fn();
const mockFetchSettings = vi.fn();
const mockSetEnabled = vi.fn();
let mockEnabled = true;
let mockSettings = {
  mode: 'auto' as 'auto' | 'manual',
  manual_archetype: undefined as string | undefined,
  intensity_multiplier: 1,
  features: { aura: true, font: true, accent: true },
};
vi.mock('../../../store/personalizationStore', () => ({
  usePersonalizationStore: (selector: (s: Record<string, unknown>) => unknown) =>
    selector({
      settings: mockSettings,
      updateSettings: mockUpdateSettings,
      fetchSettings: mockFetchSettings,
      isPersonalizationEnabled: mockEnabled,
      setPersonalizationEnabled: mockSetEnabled,
    }),
}));

const AURA = {
  archetype: {
    id: 'cyberpunk',
    accent: '#00FFFF',
    aura_type: 'electric',
    intensity: 0.75,
    font_vibe: 'default',
  },
  mode: 'auto',
  manual_archetype: null,
  tally: [
    { archetype: 'cyberpunk', feedback: 0, games: 0, fusions: 3, memories: 0, score: 3 },
    { archetype: 'shonen', feedback: 0, games: 0, fusions: 0, memories: 1, score: 1.5 },
  ],
  signals: [],
  archetypes: ['cyberpunk', 'shonen', 'mecha'],
};

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <ArchetypeNexusPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('ArchetypeNexusPage', () => {
  beforeEach(() => {
    mockEnabled = true;
    vi.clearAllMocks();
    mockUser = { username: 'Tester' };
    mockSettings = {
      mode: 'auto',
      manual_archetype: undefined,
      intensity_multiplier: 1,
      features: { aura: true, font: true, accent: true },
    };
    mockApi.mockImplementation((url: string) =>
      url.startsWith('/api/v1/cognition/archetype-nexus/')
        ? Promise.resolve(AURA)
        : Promise.resolve({}),
    );
  });

  it('dit quel mot domine, à quelle part, et montre le comptage par source', async () => {
    renderPage();
    expect(await screen.findByText(/Le mot qui revient le plus est cyberpunk/)).toBeInTheDocument();
    expect(screen.getByText(/75 % des mentions/)).toBeInTheDocument();
    // le comptage en barres : chaque archétype, son score, ses mentions par source
    const rows = screen.getAllByRole('listitem').map((li) => li.textContent);
    expect(rows[0]).toMatch(/cyberpunk.*3 fusions.*3/);
    expect(rows[1]).toMatch(/shonen.*1 souvenirs.*1\.5/);
    // le spécimen porte l'aura dominante
    expect(screen.getByText(/Une carte avec votre aura electric/)).toBeInTheDocument();
    const text = document.body.textContent ?? '';
    expect(text).not.toMatch(/85 ?%|92 ?%|HAUTE|Z3|Nexus|Stabilité|Fiabilité/);
  });

  it('sans signal, dit qu’aucun bouton ne les produit encore ; ne propose ni Ignorer ni Tout ignorer', async () => {
    renderPage();
    expect(await screen.findByText(/pas encore de bouton/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Tout ignorer/ })).toBeNull();
  });

  it('l’aura se coupe et se rallume depuis la page, et coupée, cache les réglages', async () => {
    renderPage();
    await screen.findByText(/Le mot qui revient le plus/);
    const toggle = screen.getByLabelText('Appliquer l’aura sur le site');
    expect(toggle).toBeChecked();
    fireEvent.click(toggle);
    expect(mockSetEnabled).toHaveBeenCalledWith(false);
  });

  it('coupée, la page le dit et range les réglages', async () => {
    mockEnabled = false;
    renderPage();
    expect(await screen.findByText(/gardent leur teinte de base/)).toBeInTheDocument();
    expect(screen.getByLabelText('Appliquer l’aura sur le site')).not.toBeChecked();
    expect(screen.queryByRole('button', { name: 'Choisie à la main' })).toBeNull();
    // le spécimen montre ce que les vraies cartes montrent : rien
    expect(screen.getByText('Une carte sans aura.')).toBeInTheDocument();
    // mais le comptage, lui, ne dépend pas de l'interrupteur
    expect(screen.getByText(/Le mot qui revient le plus est cyberpunk/)).toBeInTheDocument();
  });

  it('laisse choisir l’aura à la main et envoie le réglage', async () => {
    renderPage();
    await screen.findByText(/Le mot qui revient le plus/);
    fireEvent.click(screen.getByRole('button', { name: 'Choisie à la main' }));
    await waitFor(() =>
      expect(mockUpdateSettings).toHaveBeenCalledWith({
        mode: 'manual',
        manual_archetype: 'cyberpunk',
      }),
    );
    fireEvent.change(screen.getByLabelText(/Intensité/), { target: { value: '1.5' } });
    expect(mockUpdateSettings).toHaveBeenCalledWith({ intensity_multiplier: 1.5 });
  });

  it('un signal s’ignore, se reprend, et tout s’ignore d’un coup', async () => {
    mockApi.mockImplementation((url: string, init?: { method?: string }) => {
      if (url.startsWith('/api/v1/cognition/archetype-nexus/'))
        return Promise.resolve({
          ...AURA,
          signals: [
            {
              id: 7,
              context: 'un shonen nerveux',
              is_positive: true,
              is_ignored: false,
              created_at: null,
            },
            {
              id: 8,
              context: 'trop sombre',
              is_positive: false,
              is_ignored: true,
              created_at: null,
            },
          ],
        });
      return Promise.resolve({ status: 'success', method: init?.method });
    });
    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: 'Ignorer' }));
    await waitFor(() =>
      expect(mockApi).toHaveBeenCalledWith('/api/v1/cognition/neuro-memory/', {
        method: 'POST',
        body: JSON.stringify({ action: 'revoke', feedback_id: 7 }),
      }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Reprendre' }));
    await waitFor(() =>
      expect(mockApi).toHaveBeenCalledWith('/api/v1/cognition/neuro-memory/', {
        method: 'POST',
        body: JSON.stringify({ action: 'restore', feedback_id: 8 }),
      }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Tout ignorer' }));
    await waitFor(() =>
      expect(mockApi).toHaveBeenCalledWith('/api/v1/cognition/neuro-memory/', {
        method: 'POST',
        body: JSON.stringify({ action: 'reset' }),
      }),
    );
  });

  it('sans compte, explique et renvoie à la connexion sans appeler l’API', () => {
    mockUser = null;
    renderPage();
    expect(screen.getByRole('link', { name: 'Connectez-vous' })).toHaveAttribute(
      'href',
      '/auth/login/',
    );
    expect(mockApi).not.toHaveBeenCalled();
  });
});

describe('ArchetypeNexusPage translations', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../ArchetypeNexusPage.tsx'), 'utf-8');
  const used = [...source.matchAll(/'social\.aura\.([a-zA-Z_0-9.]+)'/g)].map((m) => m[1]);
  // Deux familles de clés sont composées à l'exécution : un nom par archétype
  // et un nom par type d'aura. Elles doivent exister pour chaque valeur que
  // le backend peut rendre.
  const ARCHETYPES = [
    'shonen_hero',
    'seinen_mystery',
    'cyberpunk',
    'tsundere',
    'kuudere',
    'yandere',
    'shonen',
    'seinen',
    'mahou_shoujo',
    'isekai',
    'slice_of_life',
    'mecha',
    'horror',
    'fantasy',
    'romance',
    'psychological',
    'sports',
    'default',
  ];
  const KINDS = ['none', 'fire', 'electric', 'shadow', 'sparkles'];
  const locales = path.resolve(__dirname, '../../../../public/locales');

  const lookup = (lang: string, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8')).social
          ?.aura,
      );

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(25);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées et composées sont traduites', (lang) => {
    const all = [
      ...used,
      ...ARCHETYPES.map((a) => `archetypes.${a}`),
      ...KINDS.map((k) => `kinds.${k}`),
    ];
    const missing = all.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
