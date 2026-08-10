import { AkinetixState } from '../../../types';
import { apiClient } from '../../../utils/apiClient';

const API_BASE = '/api/v1/game/akinetix';

interface RawAkinetixState {
  media_type?: string;
  current_question?: string | null;
  history?: Array<{ q: string; a: string }>;
  game_over?: boolean;
  ai_guess?: string | null;
  is_daily?: boolean;
  confidence?: number;
  status?: string;
  rejected_guesses?: string[];
  guesses_left?: number;
}

// The API returns snake_case; the UI/types use camelCase. apiClient does not
// convert, so map here (otherwise currentQuestion/gameOver/aiGuess are undefined
// and the board renders with no question).
const normalize = (raw: RawAkinetixState): AkinetixState => ({
  gameOver: !!raw.game_over,
  isDaily: !!raw.is_daily,
  mediaType: raw.media_type ?? 'Anime',
  currentQuestion: raw.current_question ?? null,
  aiGuess: raw.ai_guess ?? null,
  history: raw.history ?? [],
  confidence: typeof raw.confidence === 'number' ? raw.confidence : 0,
  rejectedGuesses: raw.rejected_guesses ?? [],
  guessesLeft: typeof raw.guesses_left === 'number' ? raw.guesses_left : null,
});

export const akinetixService = {
  getState: async (): Promise<AkinetixState> => {
    return normalize(await apiClient(`${API_BASE}/state/`));
  },

  startGame: async (mediaType?: string, difficulty?: string): Promise<AkinetixState> => {
    const body: Record<string, string> = {};
    if (mediaType) body.media_type = mediaType;
    if (difficulty) body.difficulty = difficulty;
    return normalize(
      await apiClient(`${API_BASE}/start/`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    );
  },

  submitAnswer: async (answer: string): Promise<AkinetixState> => {
    return normalize(
      await apiClient(`${API_BASE}/answer/`, {
        method: 'POST',
        body: JSON.stringify({ answer }),
      }),
    );
  },

  submitConfirmation: async (isCorrect: boolean, actualTarget?: string): Promise<void> => {
    await apiClient(`${API_BASE}/confirm/`, {
      method: 'POST',
      // `give_up` : le joueur revendique sa victoire et arrête là. Sans ce
      // drapeau le backend relancerait le questionnement (cf. rejectGuess).
      body: JSON.stringify({ correct: isCorrect, actual_target: actualTarget, give_up: true }),
    });
  },

  /**
   * Le joueur refuse la proposition. Le backend élimine ce titre et repose une
   * question tant qu'il lui reste du budget : une devinette fausse n'est plus
   * une fin de partie. Rend le nouvel état, ou `null` si le moteur a épuisé ses
   * propositions — auquel cas c'est au joueur de nommer sa cible.
   */
  rejectGuess: async (): Promise<AkinetixState | null> => {
    const raw = (await apiClient(`${API_BASE}/confirm/`, {
      method: 'POST',
      body: JSON.stringify({ correct: false }),
    })) as RawAkinetixState;
    return raw?.status === 'resumed' ? normalize(raw) : null;
  },
};
