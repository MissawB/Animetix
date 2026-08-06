/**
 * Formes échangées avec le consumer WebSocket `codemanga`.
 *
 * Extraites de `CodeMangaRoom` lors de sa décomposition : la page, le plateau et
 * l'écran de préparation les partagent, et les faire transiter par la page
 * aurait couplé les composants à leur parent pour de simples types.
 */

export interface CCard {
  title?: string;
  image?: string;
  role: string;
  revealed: boolean;
}

export interface CPlayer {
  id: string;
  name: string;
  team?: string | null;
  role?: string | null;
  is_host?: boolean;
}

export interface CClue {
  team: string;
  word: string;
  number: number;
  guesses_left: number;
}

export interface CMsg {
  user: string;
  text: string;
}

/** Action envoyée au consumer, avec sa charge utile optionnelle. */
export type SendAction = (action: string, payload?: Record<string, unknown>) => void;
