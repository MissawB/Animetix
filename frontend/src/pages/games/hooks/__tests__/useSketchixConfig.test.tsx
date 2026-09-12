import { renderHook, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';

const config = vi.fn();
vi.mock('../../../../features/games/services/sketchixService', () => ({
  sketchixService: { config: () => config() },
}));

import { DEFAULT_SKETCHIX_CONFIG, useSketchixConfig } from '../useSketchixConfig';

describe('useSketchixConfig', () => {
  beforeEach(() => {
    config.mockReset();
  });

  it('sert le défaut pendant le chargement puis la réponse du serveur', async () => {
    let resolve: (v: unknown) => void = () => {};
    config.mockReturnValue(new Promise((r) => (resolve = r)));
    const { result } = renderHook(() => useSketchixConfig());
    expect(result.current).toEqual(DEFAULT_SKETCHIX_CONFIG);
    resolve({ styles: ['character', 'poster'], ai_styles: ['character', 'poster'], modes: ['ai'] });
    await waitFor(() => expect(result.current.ai_styles).toEqual(['character', 'poster']));
    expect(config).toHaveBeenCalledTimes(1);
  });

  it('garde le défaut quand le serveur échoue', async () => {
    config.mockRejectedValue(new Error('boom'));
    const { result } = renderHook(() => useSketchixConfig());
    await waitFor(() => expect(config).toHaveBeenCalledTimes(1));
    await Promise.resolve();
    expect(result.current).toEqual(DEFAULT_SKETCHIX_CONFIG);
  });
});
