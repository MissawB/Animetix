import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import HealthPage from '../HealthPage';

interface HealthPayload {
  brain_status?: string;
  cache_status?: string;
  tasks_status?: string;
  db_status?: string;
}

const mockUseHealth = vi.fn<() => { data: HealthPayload | undefined; isLoading: boolean }>();
vi.mock('../../../features/admin/hooks/useHealth', () => ({
  useHealth: () => mockUseHealth(),
}));

const mockApiClient = vi.fn();
vi.mock('../../../utils/apiClient', () => ({
  apiClient: (url: string, init?: RequestInit) => mockApiClient(url, init),
}));

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <HealthPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('HealthPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders skeletons while health data is loading', () => {
    mockUseHealth.mockReturnValue({ data: undefined, isLoading: true });
    renderPage();
    expect(screen.getByText('BRAIN API')).toBeInTheDocument();
    expect(screen.getByText('POSTGRES')).toBeInTheDocument();
    // No status badges resolved in loading state.
    expect(screen.queryByText('ONLINE')).not.toBeInTheDocument();
  });

  it('renders statuses when data is loaded', () => {
    mockUseHealth.mockReturnValue({
      data: {
        brain_status: 'Non sondé',
        cache_status: 'Online',
        tasks_status: 'Eager (dev)',
        db_status: 'Connected',
      },
      isLoading: false,
    });
    renderPage();
    expect(screen.getByText('REDIS CACHE')).toBeInTheDocument();
    // « CLOUD TASKS » et non « CELERY » : celui-ci est décommissionné dans
    // settings.py au profit des Cloud Run Jobs, et `enqueue_task` passe par
    // Cloud Tasks. L'ancienne tuile nommait un composant parti.
    expect(screen.getByText('CLOUD TASKS')).toBeInTheDocument();
    expect(screen.queryByText('CELERY')).not.toBeInTheDocument();
    expect(screen.getByText('CONNECTED')).toBeInTheDocument();
    expect(screen.getByText('ONLINE')).toBeInTheDocument();
  });

  it('le statut Postgres vient du serveur, il n’est plus câblé en dur', () => {
    // La page rendait `'Connected'` en littéral : elle l'affichait donc même
    // quand l'API était injoignable. Si la base est déclarée hors ligne, la
    // tuile doit le dire.
    mockUseHealth.mockReturnValue({
      data: { db_status: 'Offline', cache_status: 'Online' },
      isLoading: false,
    });
    renderPage();
    expect(screen.getByText('OFFLINE')).toBeInTheDocument();
    expect(screen.queryByText('CONNECTED')).not.toBeInTheDocument();
  });

  it('fires the pipeline mutation and shows the success banner', async () => {
    mockUseHealth.mockReturnValue({
      data: { brain_status: 'Online' },
      isLoading: false,
    });
    mockApiClient.mockResolvedValue({ status: 'Scraper lancé' });
    renderPage();

    fireEvent.click(screen.getByText('Run Scrapers'));

    await waitFor(() => {
      expect(mockApiClient).toHaveBeenCalledWith('/api/v1/admin/pipelines/control/run_scraper/', {
        method: 'POST',
      });
      expect(screen.getByText('Scraper lancé')).toBeInTheDocument();
    });
  });

  it('shows the error banner when the pipeline mutation fails', async () => {
    mockUseHealth.mockReturnValue({
      data: { brain_status: 'Online' },
      isLoading: false,
    });
    mockApiClient.mockRejectedValue(new Error('Boom failure'));
    renderPage();

    fireEvent.click(screen.getByText('Sync Neo4j'));

    await waitFor(() => {
      expect(mockApiClient).toHaveBeenCalledWith('/api/v1/admin/pipelines/control/sync_neo4j/', {
        method: 'POST',
      });
      expect(screen.getByText('Boom failure')).toBeInTheDocument();
    });
  });
});
