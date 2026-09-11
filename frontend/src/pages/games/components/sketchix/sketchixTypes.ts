export type SketchixState = 'lobby' | 'drawing' | 'scoring' | 'results' | 'final';
export type SubmissionStatus = 'pending' | 'scored' | 'guest' | 'failed';

export interface SketchixPlayer {
  id: string;
  name: string;
  total_score: number;
  is_host: boolean;
  is_guest: boolean;
}

export interface SketchixSubmission {
  status: SubmissionStatus;
  score: number | null;
  recognized_rank: number | null;
  thumbnail?: string | null;
}

export interface SketchixCharacter {
  title: string;
  image: string;
  external_id: string;
}

export interface SketchixRound {
  index: number;
  character: SketchixCharacter;
  started_at: number;
  ends_at: number;
  scoring_since: number | null;
  submissions: Record<string, SketchixSubmission>;
}

export interface SketchixSettings {
  difficulty: 'Easy' | 'Normal' | 'Hard';
  round_seconds: 30 | 60 | 90 | 120;
  rounds: number;
}

export interface SketchixRanking {
  cid: string;
  name: string;
  score: number | null;
  status: SubmissionStatus;
}

export interface SketchixHistoryEntry {
  character: SketchixCharacter;
  ranking: SketchixRanking[];
}

export interface SketchixRoomState {
  state: SketchixState;
  settings: SketchixSettings;
  round: SketchixRound | null;
  history: SketchixHistoryEntry[];
  players: SketchixPlayer[];
  messages: { user: string; text: string }[];
  server_now: number;
  my_id: string;
}

export interface ScoreResponse {
  score: number;
  raw: number;
  recognized_rank: number | null;
}
