import { describe, it, expect, vi, beforeEach } from 'vitest';

vi.mock('../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
import { apiClient } from '../../../../utils/apiClient';
import { sketchixService } from '../sketchixService';

describe('sketchixService', () => {
  beforeEach(() => vi.mocked(apiClient).mockReset());

  it('poste le dessin avec le code de salon en majuscules et le cid', async () => {
    vi.mocked(apiClient).mockResolvedValue({ score: 42, raw: 0.5, recognized_rank: null });
    const out = await sketchixService.score('abcde', 'cid-1', 'data:image/png;base64,AAAA');
    expect(out.score).toBe(42);
    expect(apiClient).toHaveBeenCalledWith('/api/v1/game/sketchix/score/', {
      method: 'POST',
      body: JSON.stringify({
        room_code: 'ABCDE',
        cid: 'cid-1',
        image: 'data:image/png;base64,AAAA',
      }),
    });
  });

  it('récupère la config (styles, ai_styles, modes)', async () => {
    vi.mocked(apiClient).mockResolvedValue({
      styles: ['character', 'manga', 'poster'],
      ai_styles: ['character'],
      modes: ['ai', 'free'],
    });
    const out = await sketchixService.config();
    expect(out.modes).toEqual(['ai', 'free']);
    expect(apiClient).toHaveBeenCalledWith('/api/v1/game/sketchix/config/');
  });
});
