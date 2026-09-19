import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import MultiverseStudioPage from '../MultiverseStudioPage';

/**
 * Le multivers : un genre, un nom, le modèle écrit l'univers ; la carte et le
 * catalogue lisent ce qui est conservé. Plus de graines à glisser, plus de
 * gabarit, plus de Neo4j.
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
// La carte est un canvas force-graph : hors périmètre, on rend ses nœuds en texte.
vi.mock('../../../features/labs/components/Multiverse/NexusMap', () => ({
  NexusMap: ({
    data,
    onNodeClick,
  }: {
    data: { nodes: { id: string; name: string; type: string }[] };
    onNodeClick: (n: unknown) => void;
  }) => (
    <div data-testid="nexus-map">
      {data.nodes.map((n) => (
        <button key={n.id} type="button" onClick={() => onNodeClick(n)}>
          {n.name}
        </button>
      ))}
    </div>
  ),
}));

const UNIVERSE = {
  id: 7,
  name: 'La Tour de Pluie',
  genre: 'Cyberpunk',
  description: 'Une cité verticale où la pluie ne s’arrête jamais.',
  cosmology: 'Le monde est une tour ; chaque étage a sa gravité.',
  factions: [{ name: 'La Guilde des Ascenseurs', description: 'Ceux qui montent.' }],
  characters: [{ name: 'Mizu Kaen', role: 'Réparatrice de câbles.', power_level: 4200 }],
  episodes: [{ number: 1, title: 'Rez-de-chaussée', summary: 'Mizu découvre un sous-sol.' }],
  creator_name: 'Tester',
};

const GALLERY = {
  nodes: [
    { id: 'genre_Cyberpunk', name: 'Cyberpunk', type: 'genre', val: 15 },
    {
      id: 'La Tour de Pluie',
      name: 'La Tour de Pluie',
      type: 'universe',
      val: 10,
      metadata: { description: 'Une cité verticale.', characters: ['Mizu Kaen'] },
    },
  ],
  links: [{ source: 'La Tour de Pluie', target: 'genre_Cyberpunk' }],
};

const renderPage = () => {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <MultiverseStudioPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

const api = (gallery: unknown) => (url: string, init?: { method?: string; body?: string }) => {
  if (url.startsWith('/api/v1/multiverse/gallery/')) return Promise.resolve(gallery);
  if (url.startsWith('/api/v1/billing/costs/'))
    return Promise.resolve({ feature_costs: { multiverse_synth: 100 } });
  if (url.startsWith('/api/v1/singularity-lab/') && init?.method === 'POST')
    return Promise.resolve({ status: 'success', universe: UNIVERSE, persisted: true });
  return Promise.reject(new Error(`unexpected ${url}`));
};

describe('MultiverseStudioPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUser = { username: 'Tester' };
    mockApi.mockImplementation(api({ nodes: [], links: [] }));
  });

  it('sans univers conservé, le dit ; le bouton porte le coût lu sur l’API', async () => {
    renderPage();
    expect(await screen.findByText(/Aucun univers conservé pour l’instant/)).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Synthétiser — 100 Bx' })).toBeDisabled();
    expect(document.body.textContent).not.toMatch(/Nexus|Genesis|Neo4j|Synchronisation/);
  });

  it('synthétise avec le genre choisi et le nom, puis montre la fiche conservée', async () => {
    renderPage();
    await screen.findByRole('button', { name: 'Synthétiser — 100 Bx' });
    fireEvent.click(screen.getByRole('button', { name: 'Steampunk' }));
    fireEvent.change(screen.getByLabelText('Le nom de l’univers'), {
      target: { value: 'La Tour de Pluie' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Synthétiser — 100 Bx' }));
    await waitFor(() =>
      expect(mockApi).toHaveBeenCalledWith('/api/v1/singularity-lab/', {
        method: 'POST',
        long: true,
        body: JSON.stringify({
          action: 'synthesize',
          universe_name: 'La Tour de Pluie',
          genre: 'Steampunk',
        }),
      }),
    );
    expect(await screen.findByText(/Conservé : il est sur la carte/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: 'La Tour de Pluie' })).toBeInTheDocument();
    expect(screen.getByText('Mizu Kaen')).toBeInTheDocument();
    expect(screen.getByText('La Guilde des Ascenseurs')).toBeInTheDocument();
    expect(screen.getByText('Rez-de-chaussée')).toBeInTheDocument();
  });

  it('un genre libre remplace les puces', async () => {
    renderPage();
    await screen.findByRole('button', { name: 'Synthétiser — 100 Bx' });
    fireEvent.change(screen.getByLabelText('Un autre genre'), {
      target: { value: 'tranche de vie' },
    });
    fireEvent.change(screen.getByLabelText('Le nom de l’univers'), {
      target: { value: 'Le Quartier' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Synthétiser — 100 Bx' }));
    await waitFor(() =>
      expect(JSON.parse(mockApi.mock.calls.find((c) => c[1]?.method === 'POST')![1].body)).toEqual({
        action: 'synthesize',
        universe_name: 'Le Quartier',
        genre: 'tranche de vie',
      }),
    );
  });

  it('quand le modèle ne répond pas (503), le dit et précise que rien n’est débité', async () => {
    mockApi.mockImplementation((url: string, init?: { method?: string }) => {
      if (url.startsWith('/api/v1/singularity-lab/') && init?.method === 'POST') {
        const err = new Error('503') as Error & { status?: number };
        err.status = 503;
        return Promise.reject(err);
      }
      return api({ nodes: [], links: [] })(url, init);
    });
    renderPage();
    await screen.findByRole('button', { name: 'Synthétiser — 100 Bx' });
    fireEvent.change(screen.getByLabelText('Le nom de l’univers'), { target: { value: 'X' } });
    fireEvent.click(screen.getByRole('button', { name: 'Synthétiser — 100 Bx' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/Rien n’a été débité/);
  });

  it('avec des univers conservés, la carte les montre et un clic ouvre la fiche', async () => {
    mockApi.mockImplementation(api(GALLERY));
    renderPage();
    expect(await screen.findByText(/1 univers, reliés à leur genre/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'La Tour de Pluie' }));
    expect(screen.getByText(/Une cité verticale\./)).toBeInTheDocument();
    expect(screen.getByText(/Personnages : Mizu Kaen/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Le catalogue' })).toHaveAttribute(
      'href',
      '/multiverse/catalog/',
    );
  });

  it('sans compte, la synthèse demande de se connecter, la carte reste lisible', async () => {
    mockUser = null;
    mockApi.mockImplementation(api(GALLERY));
    renderPage();
    expect(await screen.findByRole('link', { name: 'Connectez-vous' })).toHaveAttribute(
      'href',
      '/auth/login/',
    );
    expect(screen.queryByLabelText('Le nom de l’univers')).toBeNull();
    expect(await screen.findByTestId('nexus-map')).toBeInTheDocument();
  });
});

describe('MultiverseStudioPage translations', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../MultiverseStudioPage.tsx'), 'utf-8');
  const used = [...source.matchAll(/'labs\.multiverse\.([a-zA-Z_0-9]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(20);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const block = JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8'))
      .labs.multiverse;
    expect(used.filter((key) => typeof block[key] !== 'string')).toEqual([]);
  });
});
