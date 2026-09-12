import { ParadoxState } from '../../../types';
import { apiClient } from '../../../utils/apiClient';

const API_BASE = '/api/v1/game/paradox';

export interface ParadoxGuessRequest {
  intruder_id: number;
}

// Corps brut des trois vues Paradox (backend/api/animetix/api/games/paradox.py) :
// snake_case, comme partout côté DRF. `is_correct` / `answer` / `reasoning`
// n'arrivent qu'avec la réponse de /move/.
interface RawParadoxState {
  media_type?: string;
  scenario?: string | null;
  items?: Array<{ id: number; title: string; image: string }>;
  game_over?: boolean;
  is_daily?: boolean;
  is_correct?: boolean;
  answer?: string;
  reasoning?: string;
}

// Même rôle que `normalize` dans akinetixService / blindtestService : apiClient
// ne convertit pas la casse, donc sans ce passage la page lisait
// `gameState.gameOver` sur un objet qui ne porte que `game_over` — le verdict
// n'apparaissait jamais et la grille close restait cliquable (400 « Game
// already over » au clic suivant).
const normalize = (raw: RawParadoxState | null | undefined): ParadoxState => ({
  gameOver: !!raw?.game_over,
  isDaily: !!raw?.is_daily,
  mediaType: raw?.media_type ?? 'Anime',
  scenario: raw?.scenario ?? null,
  items: raw?.items ?? [],
  isCorrect: raw?.is_correct,
  answer: raw?.answer,
  reasoning: raw?.reasoning,
});

export const paradoxService = {
  getState: async (): Promise<ParadoxState> => {
    // 400 (no active game) is expected on first load — handled by the caller's
    // fallback start, so we don't want a raw toast here.
    const raw = await apiClient<RawParadoxState>(`${API_BASE}/state/`, { skipToast: true });
    return normalize(raw);
  },
  start: async (): Promise<ParadoxState> => {
    // skipToast : la page affiche un message dédié (connexion / Berrix) plutôt
    // qu'un toast brut sur 401/403/402.
    const raw = await apiClient<RawParadoxState>(`${API_BASE}/start/`, {
      method: 'POST',
      skipToast: true,
    });
    return normalize(raw);
  },
  submit: async (data: ParadoxGuessRequest): Promise<ParadoxState> => {
    const raw = await apiClient<RawParadoxState>(`${API_BASE}/move/`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
    return normalize(raw);
  },
};
