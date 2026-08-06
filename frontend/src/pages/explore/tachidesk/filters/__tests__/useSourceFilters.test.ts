import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, act, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';
import * as apiMod from '../../../../../utils/apiClient';
import { useFilterSelection, useSourceFilters } from '../useSourceFilters';

const wrapper = ({ children }: { children: React.ReactNode }) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return React.createElement(QueryClientProvider, { client }, children);
};

beforeEach(() => vi.restoreAllMocks());

describe('useSourceFilters', () => {
  it('never calls the API without a source', async () => {
    const api = vi.spyOn(apiMod, 'apiClient');
    const { result } = renderHook(() => useSourceFilters(undefined, true), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(api).not.toHaveBeenCalled();
  });

  it('never calls the API until it is enabled (panel closed)', async () => {
    const api = vi.spyOn(apiMod, 'apiClient');
    const { result } = renderHook(() => useSourceFilters('42', false), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(api).not.toHaveBeenCalled();
  });

  it('returns the tree once enabled', async () => {
    vi.spyOn(apiMod, 'apiClient').mockResolvedValue([
      { type: 'checkbox', position: 0, name: 'A', default: false },
    ]);
    const { result } = renderHook(() => useSourceFilters('42', true), { wrapper });
    await waitFor(() => expect(result.current.nodes).toHaveLength(1));
  });
});

describe('useFilterSelection', () => {
  it('applies nothing until apply() is called', () => {
    const { result } = renderHook(() => useFilterSelection('42'));

    act(() => result.current.setDraft([{ position: 1, checkBoxState: true }]));
    expect(result.current.applied).toEqual([]);
    expect(result.current.isDirty).toBe(true);

    act(() => result.current.apply());
    expect(result.current.applied).toEqual([{ position: 1, checkBoxState: true }]);
    expect(result.current.isDirty).toBe(false);
  });

  it('seeds the draft from what is applied', () => {
    const { result } = renderHook(() => useFilterSelection('42'));
    act(() => result.current.setDraft([{ position: 1, checkBoxState: true }]));
    act(() => result.current.apply());
    act(() => result.current.setDraft([{ position: 2, checkBoxState: true }]));

    act(() => result.current.seedDraft());
    expect(result.current.draft).toEqual([{ position: 1, checkBoxState: true }]);
  });

  it('reset() empties the draft without touching what is applied', () => {
    const { result } = renderHook(() => useFilterSelection('42'));
    act(() => result.current.setDraft([{ position: 1, checkBoxState: true }]));
    act(() => result.current.apply());
    act(() => result.current.reset());

    expect(result.current.draft).toEqual([]);
    expect(result.current.applied).toEqual([{ position: 1, checkBoxState: true }]);
  });

  // La purge est dérivée PENDANT LE RENDU et non dans un `useEffect` : avec un
  // effet, un rendu COMMITÉ laisserait passer l'ancienne sélection pendant un
  // tick, et un appelant qui la lit pour bâtir une URL partirait avec des
  // positions désignant d'autres filtres. Ce test vérifie le contrat observable
  // — la valeur que voit le consommateur après le changement de source — et non
  // le nombre de passes de rendu, qui est un détail interne de React.
  it('purges everything when the source changes', () => {
    // Les positions sont propres à chaque source : les réutiliser appliquerait
    // silencieusement d'AUTRES filtres que ceux affichés.
    const { result, rerender } = renderHook(({ id }) => useFilterSelection(id), {
      initialProps: { id: '42' as string | undefined },
    });
    act(() => result.current.setDraft([{ position: 1, checkBoxState: true }]));
    act(() => result.current.apply());

    rerender({ id: '99' });

    expect(result.current.applied).toEqual([]);
    expect(result.current.draft).toEqual([]);
  });
});
