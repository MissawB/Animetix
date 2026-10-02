import { AkinetixConfirmation, AkinetixState } from '../../../types';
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

interface RawConfirmation {
  was_won?: boolean;
  found?: {
    id?: number | string | null;
    title?: string;
    image?: string | null;
    year?: number | null;
    format?: string | null;
    studios?: string[];
    media_type?: string;
    detail_path?: string | null;
  } | null;
  target?: string | null;
  questions?: number;
  rejected?: number;
}

const normalizeConfirmation = (raw: RawConfirmation | undefined): AkinetixConfirmation => ({
  winner: raw?.was_won ? 'ai' : 'player',
  found: raw?.found
    ? {
        id: raw.found.id ?? null,
        title: raw.found.title ?? '',
        image: raw.found.image ?? null,
        year: raw.found.year ?? null,
        format: raw.found.format ?? null,
        studios: raw.found.studios ?? [],
        mediaType: raw.found.media_type ?? 'Anime',
        detailPath: raw.found.detail_path ?? null,
      }
    : null,
  target: raw?.target ?? null,
  questions: raw?.questions ?? 0,
  rejected: raw?.rejected ?? 0,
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

  submitConfirmation: async (
    isCorrect: boolean,
    actualTarget?: string,
  ): Promise<AkinetixConfirmation> => {
    const raw = await apiClient(`${API_BASE}/confirm/`, {
      method: 'POST',
      // `give_up` : le joueur revendique sa victoire et arrête là. Sans ce
      // drapeau le backend relancerait le questionnement (cf. rejectGuess).
      body: JSON.stringify({ correct: isCorrect, actual_target: actualTarget, give_up: true }),
    });
    return normalizeConfirmation(raw as RawConfirmation | undefined);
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
