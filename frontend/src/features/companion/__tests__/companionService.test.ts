import { describe, it, expect, vi } from 'vitest';
import { companionService } from '../services/companionService';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

describe('companionService.interact', () => {
  it("passe par l'appel long en flux (sinon « Erreur 524 » au-delà de 125 s)", async () => {
    vi.mocked(apiClient).mockResolvedValue({ response: 'ok', history: [] });

    await companionService.interact('sensei', 'Bonjour');

    const [url, init] = vi.mocked(apiClient).mock.calls[0];
    expect(url).toBe('/api/v1/companion/interact/');
    expect(init).toMatchObject({ method: 'POST', long: true });
    expect(JSON.parse(String(init?.body))).toMatchObject({
      mentor_id: 'sensei',
      user_message: 'Bonjour',
    });
  });
});
