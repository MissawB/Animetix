import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, waitFor } from '@testing-library/react';
import {
  focusManager,
  onlineManager,
  QueryClient,
  QueryClientProvider,
} from '@tanstack/react-query';
import React from 'react';
import * as apiMod from '../../../utils/apiClient';
import { useMangaProgress } from './useMangaProgress';

const wrapper = ({ children }: { children: React.ReactNode }) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return React.createElement(QueryClientProvider, { client }, children);
};

/** Client unique pour toute la durée du test, contrairement au `wrapper`
 *  ci-dessus qui en recrée un par rendu : les tests qui observent un SECOND
 *  déclenchement (focus, reconnexion) ont besoin que le cache survive. */
const stableWrapper = () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return ({ children }: { children: React.ReactNode }) =>
    React.createElement(QueryClientProvider, { client }, children);
};

beforeEach(() => vi.restoreAllMocks());
afterEach(() => {
  onlineManager.setOnline(true);
  focusManager.setFocused(undefined);
});

describe('useMangaProgress', () => {
  it('indexes chapters by number', async () => {
    vi.spyOn(apiMod, 'apiClient').mockResolvedValue({
      chapters: [{ number: 164.2, is_read: false, last_page_read: 11, page_count: 83 }],
      resume: { chapter_number: 164.2, last_page_read: 11 },
      read_count: 0,
      total_count: 1,
    });

    const { result } = renderHook(() => useMangaProgress('m1', true), { wrapper });

    await waitFor(() => expect(result.current.data).toBeTruthy());
    expect(result.current.byChapter.get(164.2)?.last_page_read).toBe(11);
  });

  it('never calls the API when disabled (anonymous visitor)', async () => {
    const api = vi.spyOn(apiMod, 'apiClient');
    const { result } = renderHook(() => useMangaProgress('m1', false), { wrapper });

    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(api).not.toHaveBeenCalled();
  });

  it('treats a 204 (manga never imported) as an empty progress', async () => {
    vi.spyOn(apiMod, 'apiClient').mockResolvedValue(null);
    const { result } = renderHook(() => useMangaProgress('m1', true), { wrapper });

    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.byChapter.size).toBe(0);
  });

  it('refetch() with undefined mediaId makes no API call', async () => {
    const api = vi.spyOn(apiMod, 'apiClient');
    const { result } = renderHook(() => useMangaProgress(undefined, true), { wrapper });

    await waitFor(() => expect(result.current.isLoading).toBe(false));

    // Explicit refetch() should not emit a network call when mediaId is undefined
    await result.current.refetch();

    expect(api).not.toHaveBeenCalled();
    expect(result.current.data).toBeUndefined();
  });

  // Hors ligne, React Query (`networkMode: 'online'`) met la requête en
  // `fetchStatus: 'paused'` : ni donnée fraîche ni erreur, jamais. `isFresh`
  // restait donc faux indéfiniment, et comme la reprise ET l'écriture y sont
  // conditionnées, un chapitre téléchargé ne reprenait plus à sa page et
  // n'enregistrait plus rien.
  it('settles as fresh while offline, so a downloaded chapter still resumes', async () => {
    const api = vi.spyOn(apiMod, 'apiClient');
    onlineManager.setOnline(false);

    const { result } = renderHook(() => useMangaProgress('m1', true), {
      wrapper: stableWrapper(),
    });

    await waitFor(() => expect(result.current.fetchStatus).toBe('paused'));
    expect(api).not.toHaveBeenCalled();
    expect(result.current.isFresh).toBe(true);
  });

  // Le `staleTime: 0` épinglé sur cette requête rend la donnée périmée en
  // permanence : avec le `refetchOnWindowFocus` actif par défaut, un simple
  // aller-retour alt-tab relançait un GET /progress/ sur chacun des trois
  // écrans qui consomment ce hook.
  it('does not refetch when the window regains focus', async () => {
    const api = vi.spyOn(apiMod, 'apiClient').mockResolvedValue({
      chapters: [],
      resume: null,
      read_count: 0,
      total_count: 0,
    });

    const { result } = renderHook(() => useMangaProgress('m1', true), {
      wrapper: stableWrapper(),
    });
    await waitFor(() => expect(result.current.data).toBeTruthy());
    expect(api).toHaveBeenCalledTimes(1);

    focusManager.setFocused(false);
    focusManager.setFocused(true);

    await waitFor(() => expect(result.current.isFetching).toBe(false));
    expect(api).toHaveBeenCalledTimes(1);
  });
});
