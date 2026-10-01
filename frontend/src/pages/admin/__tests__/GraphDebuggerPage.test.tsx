import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import GraphDebuggerPage from '../GraphDebuggerPage';
import { vi, describe, it, expect, beforeEach } from 'vitest';

const mockApiClient = vi.fn();
vi.mock('../../../utils/apiClient', () => ({
  apiClient: (url: string, init?: RequestInit) => mockApiClient(url, init),
}));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
    },
  },
});

describe('GraphDebuggerPage', () => {
  beforeEach(() => {
    queryClient.clear();
    vi.clearAllMocks();
  });

  it('renders loading state initially', () => {
    mockApiClient.mockReturnValue(new Promise(() => {})); // never resolves
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <GraphDebuggerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(screen.getByText(/Auditing Knowledge Graph.../i)).toBeInTheDocument();
  });

  it("dit que l'audit a échoué au lieu de charger pour toujours, et réessaie", async () => {
    // Avant : `isLoading || !audit` gardait la page sur « Auditing Knowledge
    // Graph... » indéfiniment quand l'API répondait en erreur.
    mockApiClient.mockRejectedValue(new Error('backend éteint'));
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <GraphDebuggerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByRole('heading', { name: 'Audit indisponible' })).toBeInTheDocument();
    expect(screen.queryByText(/Auditing Knowledge Graph.../i)).not.toBeInTheDocument();

    const appelsAvant = mockApiClient.mock.calls.length;
    fireEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    await waitFor(() => expect(mockApiClient.mock.calls.length).toBeGreaterThan(appelsAvant));
  });

  it('renders stats dashboard when data is fetched', async () => {
    const mockAudit = {
      status: 'success',
      isolated_nodes: 12,
      temporal_conflicts: 3,
      orphan_entities: 45,
      duplicate_entities: 14,
      details: [{ t1: 'Sequel Anime', y1: 2024, t2: 'Prequel Anime', y2: 2025 }],
    };

    mockApiClient.mockResolvedValue(mockAudit);

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <GraphDebuggerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.queryByText(/Auditing Knowledge Graph.../i)).not.toBeInTheDocument();
      expect(screen.getByText('GRAPH')).toBeInTheDocument();
      expect(screen.getByText('HEALER')).toBeInTheDocument();

      // Check for stats counts
      expect(screen.getByText('12')).toBeInTheDocument(); // isolated nodes
      expect(screen.getByText('3')).toBeInTheDocument(); // conflicts
      expect(screen.getByText('45')).toBeInTheDocument(); // orphans
      expect(screen.getByText('14')).toBeInTheDocument(); // duplicates

      // Check conflict details
      expect(screen.getByText('Sequel Anime')).toBeInTheDocument();
      expect(screen.getByText('Prequel Anime')).toBeInTheDocument();
    });
  });

  it('triggers cleanup mutation when EXECUTE CLEANUP is clicked', async () => {
    const mockAudit = {
      status: 'success',
      isolated_nodes: 0,
      temporal_conflicts: 0,
      orphan_entities: 0,
      duplicate_entities: 0,
      details: [],
    };

    mockApiClient.mockResolvedValue(mockAudit);

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <GraphDebuggerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText('EXECUTE CLEANUP')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('EXECUTE CLEANUP'));

    await waitFor(() => {
      expect(mockApiClient).toHaveBeenCalledWith('/api/v1/graph/debugger/', {
        method: 'POST',
        body: JSON.stringify({ action: 'cleanup' }),
      });
    });
  });

  it('sends the media type along with the id when reconstructing a node', async () => {
    // La clé d'un média est (type, id) côté backend : un id seul ne désigne
    // rien, et la vue refuse désormais la requête sans `media_type`.
    const mockAudit = {
      status: 'success',
      isolated_nodes: 0,
      temporal_conflicts: 0,
      orphan_entities: 0,
      duplicate_entities: 0,
      details: [],
    };
    mockApiClient.mockResolvedValue(mockAudit);

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <GraphDebuggerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText('RECONSTRUCT NODE')).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText('Identifiant du média à réparer'), {
      target: { value: '42' },
    });
    fireEvent.change(screen.getByLabelText('Type du média à réparer'), {
      target: { value: 'Manga' },
    });
    fireEvent.click(screen.getByText('RECONSTRUCT NODE'));

    await waitFor(() => {
      expect(mockApiClient).toHaveBeenCalledWith('/api/v1/graph/debugger/', {
        method: 'POST',
        body: JSON.stringify({ action: 'heal', media_id: '42', media_type: 'Manga' }),
      });
    });
  });

  it('triggers merge duplicates mutation when MERGE DUPLICATES is clicked', async () => {
    const mockAudit = {
      status: 'success',
      isolated_nodes: 0,
      temporal_conflicts: 0,
      orphan_entities: 0,
      duplicate_entities: 5,
      details: [],
    };

    mockApiClient.mockResolvedValue(mockAudit);

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <GraphDebuggerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText('MERGE DUPLICATES')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('MERGE DUPLICATES'));

    await waitFor(() => {
      expect(mockApiClient).toHaveBeenCalledWith('/api/v1/graph/debugger/', {
        method: 'POST',
        body: JSON.stringify({ action: 'merge_duplicates' }),
      });
    });
  });

  // 2026-09-11. Les deux boutons d'action sont des <Button variant="primary">
  // (bleu, `bg-brand-primary`) dont le variant definit deja son survol dans la
  // meme famille (`hover:bg-brand-primary/90`). La page y ajoutait
  // `hover:bg-navy-900`, VIVANT (une variante l'emporte sur la base) : bleu au
  // repos, navy au survol. L'incoherence etait constatee dans le TODO, pas
  // decidee ; la decision est que le variant a raison et que la page n'a pas
  // a poser une couleur de survol a part.
  it('laisse a ses boutons d action le survol de leur variant, sans changer de famille', async () => {
    mockApiClient.mockResolvedValue({
      status: 'success',
      isolated_nodes: 0,
      temporal_conflicts: 0,
      orphan_entities: 0,
      duplicate_entities: 0,
      details: [],
    });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <GraphDebuggerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await waitFor(() => expect(screen.getByText('EXECUTE CLEANUP')).toBeInTheDocument());

    for (const label of ['EXECUTE CLEANUP', 'MERGE DUPLICATES']) {
      const bouton = screen.getByText(label).closest('button');
      expect(bouton).not.toBeNull();
      expect(bouton!.className).toMatch(/hover:bg-brand-primary/);
      expect(bouton!.className).not.toMatch(/hover:bg-navy/);
    }
  });
});
