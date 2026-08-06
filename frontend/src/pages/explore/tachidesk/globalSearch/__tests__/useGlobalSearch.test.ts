import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, act, waitFor } from '@testing-library/react';
import { useGlobalSearch } from '../useGlobalSearch';
import { apiClient } from '../../../../../utils/apiClient';
import type { Source } from '../../types';

vi.mock('../../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

const MD = 'eu.kanade.tachiyomi.extension.all.mangadex';
const SOURCES: Source[] = [
  { id: '1', name: 'MangaDex', lang: 'en', pkg: MD },
  { id: '2', name: 'MangaDex', lang: 'fr', pkg: MD },
  { id: '3', name: 'AnimeSama', lang: 'fr', pkg: 'fr.animesama' },
];

describe('useGlobalSearch', () => {
  beforeEach(() => vi.clearAllMocks());

  it('queries one source per extension, not one per source', async () => {
    vi.mocked(apiClient).mockResolvedValue({ mangas: [] });
    const { result } = renderHook(() => useGlobalSearch(SOURCES, 'fr'));

    act(() => result.current.run('naruto'));

    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(2));
    const urls = vi.mocked(apiClient).mock.calls.map((c) => String(c[0]));
    // La variante FR de MangaDex, pas l'anglaise : le regroupement est bien
    // consommé, pas contourné.
    expect(urls.some((u) => u.includes('source_id=2'))).toBe(true);
    expect(urls.some((u) => u.includes('source_id=3'))).toBe(true);
    expect(urls.some((u) => u.includes('source_id=1'))).toBe(false);
  });

  it('encodes the query and asks for the first page only', async () => {
    vi.mocked(apiClient).mockResolvedValue({ mangas: [] });
    const { result } = renderHook(() => useGlobalSearch(SOURCES, 'fr'));

    act(() => result.current.run('one piece'));

    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(2));
    const url = String(vi.mocked(apiClient).mock.calls[0][0]);
    expect(url).toContain('q=one%20piece');
    expect(url).toContain('page=1');
  });

  // L'isolement des pannes est la raison d'être de l'éventail côté client.
  it('keeps the sections that succeeded when one source fails', async () => {
    vi.mocked(apiClient).mockImplementation(async (url: string) => {
      if (String(url).includes('source_id=2')) throw new Error('503');
      return { mangas: [{ id: 'a', title: 'Trouvé', thumbnailUrl: '' }] };
    });
    const { result } = renderHook(() => useGlobalSearch(SOURCES, 'fr'));

    act(() => result.current.run('naruto'));

    await waitFor(() =>
      expect(result.current.sections.every((s) => s.status !== 'loading')).toBe(true),
    );
    const bySource = Object.fromEntries(result.current.sections.map((s) => [s.source.id, s]));
    expect(bySource['2'].status).toBe('error');
    expect(bySource['2'].error).toBeTruthy();
    expect(bySource['3'].status).toBe('done');
    expect(bySource['3'].mangas).toHaveLength(1);
  });

  it('shows every section as loading as soon as a search starts', async () => {
    vi.mocked(apiClient).mockImplementation(() => new Promise(() => {}));
    const { result } = renderHook(() => useGlobalSearch(SOURCES, 'fr'));

    act(() => result.current.run('naruto'));

    expect(result.current.sections).toHaveLength(2);
    expect(result.current.sections.every((s) => s.status === 'loading')).toBe(true);
  });

  // Sans garde, la réponse lente d'une recherche abandonnée écraserait les
  // résultats de la recherche en cours.
  it('ignores the answers of a search that has been superseded', async () => {
    const resolvers: Array<(value: unknown) => void> = [];
    vi.mocked(apiClient).mockImplementation(
      () => new Promise((resolve) => resolvers.push(resolve)),
    );
    const { result } = renderHook(() => useGlobalSearch(SOURCES, 'fr'));

    act(() => result.current.run('ancienne'));
    act(() => result.current.run('nouvelle'));

    // On répond à la PREMIÈRE recherche, après que la seconde a démarré.
    await act(async () => {
      resolvers[0]({ mangas: [{ id: 'vieux', title: 'Périmé', thumbnailUrl: '' }] });
    });

    expect(result.current.sections.every((s) => s.mangas.length === 0)).toBe(true);
  });
});
