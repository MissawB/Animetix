import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ServerQueueSection } from '../ServerQueueSection';
import * as service from '../serverDownloads';

vi.mock('../serverDownloads', async (importOriginal) => ({
  ...(await importOriginal<typeof service>()),
  fetchServerQueue: vi.fn(),
  stopServerQueue: vi.fn(),
}));

const renderSection = () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ServerQueueSection />
    </QueryClientProvider>,
  );
};

const ITEM = {
  position: 0,
  progress: 0.25,
  state: 'DOWNLOADING' as const,
  tries: 0,
  chapter: { id: 20, name: 'Chapitre 20', chapterNumber: 20 },
  manga: { id: 50, title: 'Naruto' },
};

describe('ServerQueueSection', () => {
  beforeEach(() => vi.clearAllMocks());

  it('lists what the server is downloading', async () => {
    vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [ITEM] });
    renderSection();

    expect(await screen.findByText(/Naruto/)).toBeInTheDocument();
    expect(screen.getByText(/Chapitre 20/)).toBeInTheDocument();
    expect(screen.getByText(/25\s?%/)).toBeInTheDocument();
  });

  // Un intervalle qui tourne indéfiniment sur une page ouverte est un défaut.
  // Testé par le COMPORTEMENT — le nombre d'appels réseau — et non par un
  // attribut exposé pour la circonstance : un `refetchInterval` laissé à une
  // constante passerait un test qui ne regarderait que le rendu.
  it('stops polling once the queue is empty', async () => {
    vi.useFakeTimers();
    vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [] });
    renderSection();

    await vi.advanceTimersByTimeAsync(30_000);

    expect(service.fetchServerQueue).toHaveBeenCalledTimes(1);
    vi.useRealTimers();
  });

  it('keeps polling while the queue still has work', async () => {
    vi.useFakeTimers();
    vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [ITEM] });
    renderSection();

    await vi.advanceTimersByTimeAsync(10_000);

    expect(vi.mocked(service.fetchServerQueue).mock.calls.length).toBeGreaterThan(1);
    vi.useRealTimers();
  });

  it('shows an error state when Suwayomi is unreachable', async () => {
    vi.mocked(service.fetchServerQueue).mockRejectedValue(new Error('503'));
    renderSection();

    expect(await screen.findByText(/injoignable/i)).toBeInTheDocument();
  });

  it('shows a stop button only while the downloader runs', async () => {
    vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [ITEM] });
    renderSection();

    expect(await screen.findByRole('button', { name: /arrêter/i })).toBeInTheDocument();
  });
});
