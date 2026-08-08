import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import ArchetypeNexusPage from '../ArchetypeNexusPage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({
  apiClient: vi.fn(),
}));

// Capture les props réellement transmises à Plotly (pas seulement le rendu),
// puisqu'une couleur invalide (une chaîne `var()` non résolue par exemple)
// laisse le graphique se rendre quand même, juste avec la mauvaise couleur —
// un échec silencieux qu'aucune assertion de rendu n'attraperait.
let capturedPlotProps: Record<string, unknown> | undefined;

vi.mock('../../../components/LazyPlot', () => ({
  default: (props: Record<string, unknown>) => {
    capturedPlotProps = props;
    return <div data-testid="plot-mock" />;
  },
}));

const renderPage = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <ArchetypeNexusPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('ArchetypeNexusPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    capturedPlotProps = undefined;
  });

  it('renders loading state initially', () => {
    vi.mocked(apiClient).mockImplementation(() => new Promise(() => {}));
    renderPage();
    expect(screen.queryByText(/Défaillance Cognitive/i)).not.toBeInTheDocument();
  });

  it('renders error state on fetch failure', async () => {
    vi.mocked(apiClient).mockRejectedValue(new Error('Network error'));
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Défaillance Cognitive/i)).toBeInTheDocument();
    });
  });

  it('renders data correctly on successful fetch', async () => {
    vi.mocked(apiClient).mockResolvedValue({
      archetype: {
        id: 'arch_1',
        aura_type: 'Shonen Protagonist',
        intensity: 0.8,
        accent: '#ff0000',
      },
      logical_rules: ['Rule 1'],
      recent_signals: [{ context: 'Signal 1', is_positive: true }],
      cognitive_stats: {
        shonen_affinity: 0.9,
        seinen_affinity: 0.3,
        logic_consistency: 0.8,
        memory_depth: 0.7,
      },
      drift_history: [],
    });

    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Aura: Shonen Protagonist/i)).toBeInTheDocument();
    });
  });

  it('feeds Plotly resolved RGB colours for both drift traces, never a CSS var() string', async () => {
    vi.mocked(apiClient).mockResolvedValue({
      archetype: {
        id: 'arch_1',
        aura_type: 'Shonen Protagonist',
        intensity: 0.8,
        accent: '#ff0000',
      },
      logical_rules: [],
      recent_signals: [],
      cognitive_stats: {
        shonen_affinity: 0.5,
        seinen_affinity: 0.5,
        logic_consistency: 0.5,
        memory_depth: 10,
      },
      drift_history: [
        { date: '2026-01-01', shonen: 0.6, seinen: 0.4 },
        { date: '2026-02-01', shonen: 0.7, seinen: 0.3 },
      ],
    });

    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId('plot-mock')).toBeInTheDocument();
    });

    const data = capturedPlotProps?.data as Array<{
      name: string;
      line: { color: string };
      marker: { color: string };
    }>;
    const shonen = data.find((trace) => trace.name === 'Shonen')!;
    const seinen = data.find((trace) => trace.name === 'Seinen')!;

    // Valeurs résolues par useThemeInk (repli FALLBACK : jsdom ne charge pas
    // index.css, donc getComputedStyle ne rend jamais les tokens réels).
    expect(shonen.line.color).toBe('rgb(253 185 19)');
    expect(shonen.marker.color).toBe('rgb(253 185 19)');
    expect(seinen.line.color).toBe('rgb(93 127 211)');
    expect(seinen.marker.color).toBe('rgb(93 127 211)');

    // Plotly sérialise sans passer par la cascade CSS : une chaîne `var(...)`
    // qui atteindrait cette clé ne se résoudrait jamais, contrairement à un
    // style prop. Le tracé Seinen doit donc recevoir la valeur RÉSOLUE, pas
    // l'identifiant `NEXUS_INK` (qui, lui, reste un `var()` valide en style CSS).
    expect(seinen.line.color).not.toMatch(/var\(/);
    expect(seinen.marker.color).not.toMatch(/var\(/);
  });
});
