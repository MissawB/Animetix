import { describe, it, expect, vi } from 'vitest';
import { renderHook, waitFor } from '@testing-library/react';
import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useLabsAvailability, isLabUnavailable } from '../useLabsAvailability';
import { apiClient } from '../../../../utils/apiClient';

vi.mock('../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

const wrapper = ({ children }: { children: React.ReactNode }) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    {children}
  </QueryClientProvider>
);

describe('useLabsAvailability', () => {
  it('lit /api/v1/labs/availability/ une fois, sans toast sur panne', async () => {
    vi.mocked(apiClient).mockResolvedValue({ 'voice-lab': { available: false, reason: 'x' } });
    const { result } = renderHook(() => useLabsAvailability(), { wrapper });
    await waitFor(() => expect(result.current.data).toBeDefined());
    // Sans skipToast, une panne du hub declenche un toast par tentative
    // (jusqu'a 4 avec les retries React Query) : bruit pur pour un signal
    // que la page rend deja comme "disponibilite inconnue" (M1 de la revue
    // finale).
    expect(vi.mocked(apiClient)).toHaveBeenCalledWith('/api/v1/labs/availability/', {
      skipToast: true,
    });
  });

  it("n'est indisponible que sur un faux explicite", () => {
    expect(isLabUnavailable(undefined, 'voice-lab')).toBe(false);
    expect(isLabUnavailable({ 'voice-lab': { available: true, reason: null } }, 'voice-lab')).toBe(
      false,
    );
    expect(isLabUnavailable({ 'voice-lab': { available: false, reason: 'x' } }, 'voice-lab')).toBe(
      true,
    );
  });
});
