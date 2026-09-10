import { describe, it, expect, vi, beforeEach } from 'vitest';
import { apiClient } from '../../../../utils/apiClient';
import { labService } from '../labService';

vi.mock('../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

const mocked = vi.mocked(apiClient);

describe('labService', () => {
  beforeEach(() => vi.clearAllMocks());

  it('runDiagnostics posts the prompt', async () => {
    const data = { ok: true };
    mocked.mockResolvedValue(data);

    const result = await labService.runDiagnostics('hello');

    expect(mocked).toHaveBeenCalledWith('/api/v1/labs/diagnostics/', {
      method: 'POST',
      body: JSON.stringify({ prompt: 'hello' }),
    });
    expect(result).toBe(data);
  });
});
