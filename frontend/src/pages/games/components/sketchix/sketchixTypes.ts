export type SketchixState = 'lobby' | 'drawing' | 'scoring' | 'voting' | 'results' | 'final';
export type SubmissionStatus = 'pending' | 'scored' | 'guest' | 'failed';
export type SketchixMode = 'ai' | 'free';
export type SketchixStyle = 'character' | 'manga' | 'poster';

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

export interface SketchixSubject {
  kind: SketchixStyle;
  title: string;
  image: string;
  external_id: string;
  caption?: string;
  original_image?: string;
  filters?: string[];
}

export interface SketchixRound {
  index: number;
  subject: SketchixSubject;
  started_at: number;
  ends_at: number;
  scoring_since: number | null;
  submissions: Record<string, SketchixSubmission>;
  voting_until: number | null;
  votes?: Record<string, number>;
}

export interface SketchixSettings {
  difficulty: 'Easy' | 'Normal' | 'Hard';
  round_seconds: 30 | 60 | 90 | 120;
  rounds: number;
  mode: SketchixMode;
  style: SketchixStyle;
  hardcore: boolean;
}

export interface SketchixRanking {
  cid: string;
  name: string;
  score: number | null;
  status: SubmissionStatus;
}

export interface SketchixHistoryEntry {
  subject: SketchixSubject;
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
  my_vote?: string | null;
}

export interface ScoreResponse {
  score: number;
  raw: number;
  recognized_rank: number | null;
}

export interface SketchixConfig {
  styles: SketchixStyle[];
  ai_styles: SketchixStyle[];
  modes: SketchixMode[];
}
