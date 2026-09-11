import { apiClient } from '../../../utils/apiClient';
import type { ScoreResponse } from '../../../pages/games/components/sketchix/sketchixTypes';

const API_BASE = '/api/v1/game/sketchix';

export const sketchixService = {
  score: async (roomCode: string, cid: string, imageDataUrl: string): Promise<ScoreResponse> =>
    apiClient(`${API_BASE}/score/`, {
      method: 'POST',
      body: JSON.stringify({ room_code: roomCode.toUpperCase(), cid, image: imageDataUrl }),
    }),
};
