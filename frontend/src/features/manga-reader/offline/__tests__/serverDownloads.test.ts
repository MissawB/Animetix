import { describe, it, expect, vi, afterEach } from 'vitest';
import { enqueueOnServer, isSuwayomiMediaId, stopServerQueue } from '../serverDownloads';
import { apiClient } from '../../../../utils/apiClient';

vi.mock('../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

const STATUS = { state: 'STARTED', queue: [] };

describe('serverDownloads', () => {
  afterEach(() => vi.clearAllMocks());

  it('posts the composite media id and the chapter numbers', async () => {
    vi.mocked(apiClient).mockResolvedValue(STATUS);

    await enqueueOnServer('suwayomi:99:50', [20, 21]);

    expect(apiClient).toHaveBeenCalledWith(
      '/api/v1/explore/suwayomi/downloads/',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ media_id: 'suwayomi:99:50', chapter_numbers: [20, 21] }),
      }),
    );
  });

  it('stops the queue through its own route', async () => {
    vi.mocked(apiClient).mockResolvedValue(STATUS);

    await stopServerQueue();

    expect(apiClient).toHaveBeenCalledWith(
      '/api/v1/explore/suwayomi/downloads/stop/',
      expect.objectContaining({ method: 'POST' }),
    );
  });

  // L'action ne doit pas être proposée pour une œuvre venue d'ailleurs : le
  // backend la refuserait en 400, autant ne pas l'offrir.
  it('recognises only a well-formed suwayomi composite', () => {
    expect(isSuwayomiMediaId('suwayomi:99:50')).toBe(true);
    expect(isSuwayomiMediaId('anilist:12345')).toBe(false);
    expect(isSuwayomiMediaId('suwayomi:99')).toBe(false);
    expect(isSuwayomiMediaId('suwayomi:99:')).toBe(false);
    expect(isSuwayomiMediaId('')).toBe(false);
  });
});
