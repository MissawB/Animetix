/**
 * Contrat front<->back des modes de jeu CPU — côté front.
 *
 * Rejoue les fixtures JSON commitées dans `tests/contracts/games/` (enregistrées
 * et vérifiées côté pytest par `tests/api/games/test_contract_fixtures.py`)
 * dans les services de jeux. Chaque fixture est un payload RÉEL produit par la
 * vue Django avec des mocks déterministes — pas un mock écrit à la main.
 *
 * Pourquoi : le bug blindtest du 2026-08-05 (`secret_title: null` rejeté par le
 * schéma zod, fixé en 7d4273e2) a vécu des semaines alors que pytest ET vitest
 * passaient, chacun contre ses propres mocks. Ici le front valide le VRAI fil.
 *
 * - blindtest : les fixtures traversent le vrai service (schéma zod + normalize).
 * - autres services : ils castent sans validation runtime ; les schémas miroirs
 *   ci-dessous matérialisent ce que les pages consomment. Si le back renomme ou
 *   retype un champ, la fixture ré-enregistrée fait échouer ce test ; si le
 *   front veut un champ que le back n'envoie pas, le miroir ne peut pas le
 *   déclarer requis sans casser ici.
 *
 * Après un changement de contrat voulu : ré-enregistrer côté pytest
 * (RECORD_CONTRACTS=1), relire le diff JSON, relancer cette suite, committer
 * les deux ensemble.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { z } from 'zod';
import { apiClient } from '../../../../utils/apiClient';
import { blindtestService } from '../blindtestService';

vi.mock('../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mocked = vi.mocked(apiClient);

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FIXTURES = path.resolve(HERE, '../../../../../../tests/contracts/games');

const fixture = (name: string): unknown =>
  JSON.parse(fs.readFileSync(path.join(FIXTURES, `${name}.json`), 'utf-8'));

/** Noms de fixtures exercés ici — comparé au contenu réel du répertoire. */
const covered = new Set<string>();
const load = (name: string): unknown => {
  covered.add(name);
  return fixture(name);
};

// --------------------------------------------------------------------------- //
// Blindtest — validé par le vrai service (zod + normalize)
// --------------------------------------------------------------------------- //

describe('contrat blindtest (via le vrai service)', () => {
  beforeEach(() => vi.clearAllMocks());

  it('startGame accepte le payload réel de /start/', async () => {
    mocked.mockResolvedValue(load('blindtest_start'));
    const state = await blindtestService.startGame({ type: 'OP' });
    expect(state.gameOver).toBe(false);
    expect(state.maxAttempts).toBe(4);
    expect(state.video_url).toBe('http://video.mp4');
  });

  it('getState accepte une manche en cours (secret_title null)', async () => {
    mocked.mockResolvedValue(load('blindtest_state_running'));
    const state = await blindtestService.getState();
    expect(state.gameOver).toBe(false);
    expect(state.secret_title).toBeUndefined();
    expect(state.guesses).toHaveLength(1);
  });

  it('submitGuess accepte un essai FAUX — le scénario de la régression 7d4273e2', async () => {
    mocked.mockResolvedValue(load('blindtest_guess_wrong'));
    const result = await blindtestService.submitGuess('Bleach');
    expect(result.gameOver).toBe(false);
    expect(result.won).toBe(false);
    expect(result.secret_title).toBeUndefined();
    expect(result.attemptsLeft).toBe(3);
  });

  it('submitGuess accepte un essai gagnant (secret révélé)', async () => {
    mocked.mockResolvedValue(load('blindtest_guess_win'));
    const result = await blindtestService.submitGuess('Naruto');
    expect(result.gameOver).toBe(true);
    expect(result.won).toBe(true);
    expect(result.secret_title).toBe('Naruto');
  });
});

// --------------------------------------------------------------------------- //
// Schémas miroirs — les champs que les pages consomment réellement.
// Non stricts : un champ back en PLUS est inoffensif ; un champ consommé
// manquant ou retypé échoue.
// --------------------------------------------------------------------------- //

const ClassicHint = z.object({
  label: z.string(),
  unlocks_at: z.number(),
  can_reveal: z.boolean(),
  revealed: z.boolean(),
  value: z.string().nullable(),
});

const ClassicGuess = z.object({
  title: z.string(),
  title_english: z.string().nullable().optional(),
  title_native: z.string().nullable().optional(),
  image: z.string().nullable().optional(),
  score: z.number().optional(),
  color: z.string().optional(),
  is_correct: z.boolean(),
  reasons: z
    .array(z.object({ kind: z.string(), label: z.string(), detail: z.array(z.string()) }))
    .optional(),
});

const ClassicState = z.object({
  media_type: z.string(),
  game_over: z.boolean(),
  difficulty: z.string().optional(),
  guess_count: z.number().optional(),
  guesses: z.array(ClassicGuess),
  hints: z.record(z.string(), ClassicHint).optional(),
  secret_title: z.string().nullable().optional(),
  secret_data: z.record(z.string(), z.unknown()).nullable().optional(),
});

const ClassicGuessResponse = ClassicState.extend({
  is_correct: z.boolean(),
  latest_guess: ClassicGuess,
});

const EmojiGuessRow = z.object({
  title: z.string(),
  title_en: z.string().nullable().optional(),
  image: z.string().nullable(),
  is_correct: z.boolean(),
});

const EmojiState = z.object({
  media_type: z.string(),
  difficulty: z.string().optional(),
  emojis: z.array(z.string()),
  total_emojis: z.number(),
  game_over: z.boolean(),
  secret_title: z.string().nullable().optional(),
  guesses: z.array(EmojiGuessRow),
});

const EmojiGuessResponse = EmojiState.omit({ media_type: true }).extend({
  media_type: z.string().optional(),
  is_correct: z.boolean(),
  guess_count: z.number(),
  latest_guess: EmojiGuessRow,
});

const CovertestGuessRow = z.object({
  title: z.string(),
  image: z.string().nullable().optional(),
  is_correct: z.boolean(),
});

const CovertestState = z.object({
  cover_url: z.string(),
  locale: z.string().nullable().optional(),
  volume: z.union([z.string(), z.number()]).nullable().optional(),
  author: z.string().nullable().optional(),
  game_over: z.boolean(),
  secret_title: z.string().nullable().optional(),
  guesses: z.array(CovertestGuessRow),
});

// Le payload de /guess/ ne renvoie PAS cover_url : la page conserve celle de
// l'état courant. Miroir séparé pour documenter cette réalité.
const CovertestGuessResponse = z.object({
  is_correct: z.boolean(),
  game_over: z.boolean(),
  secret_title: z.string().nullable().optional(),
  guesses: z.array(CovertestGuessRow),
});

const VisionState = z.object({
  image_url: z.string(),
  best_score: z.number(),
  game_over: z.boolean(),
  guesses: z.array(z.object({ text: z.string(), score: z.number() })),
});

const VisionGuessResponse = z.object({
  score: z.number(),
  best_score: z.number(),
  is_new_best: z.boolean(),
  is_correct: z.boolean(),
  game_over: z.boolean(),
  secret_title: z.string().nullable().optional(),
  guesses: z.array(z.object({ text: z.string(), score: z.number() })),
});

const QuizWhoStart = z.object({
  media_type: z.string(),
  board: z.array(z.object({ id: z.string(), title: z.string(), image: z.string().nullable() })),
  questions: z.array(z.object({ attr: z.string(), label: z.string() })),
  asked_count: z.number(),
  game_over: z.boolean(),
});

const QuizWhoAsk = z.object({
  answer: z.enum(['OUI', 'NON']),
  eliminated: z.array(z.string()),
  remaining_count: z.number(),
  asked_count: z.number(),
});

const QuizWhoGuess = z.object({
  correct: z.boolean(),
  game_over: z.boolean(),
  secret_title: z.string().optional(),
  eliminated: z.array(z.string()).optional(),
});

// --------------------------------------------------------------------------- //
// Rejeu des fixtures contre les miroirs
// --------------------------------------------------------------------------- //

const MIRROR_CASES: Array<[string, z.ZodTypeAny]> = [
  ['classic_start', ClassicState.extend({ status: z.literal('started') })],
  ['classic_state_running', ClassicState],
  ['classic_guess_wrong', ClassicGuessResponse],
  ['classic_guess_win', ClassicGuessResponse],
  ['emoji_start', EmojiState.extend({ status: z.literal('started') })],
  ['emoji_guess_wrong', EmojiGuessResponse],
  ['emoji_guess_win', EmojiGuessResponse],
  ['covertest_state_autostart', CovertestState],
  ['covertest_guess_wrong', CovertestGuessResponse],
  ['covertest_guess_win', CovertestGuessResponse],
  ['vision_start', VisionState],
  ['vision_guess_scored', VisionGuessResponse],
  ['vision_guess_win', VisionGuessResponse],
  ['quizwho_start', QuizWhoStart],
  ['quizwho_ask', QuizWhoAsk],
  ['quizwho_guess_wrong', QuizWhoGuess],
  ['quizwho_guess_win', QuizWhoGuess],
];

describe('contrat des services sans validation runtime (schémas miroirs)', () => {
  it.each(MIRROR_CASES)('%s correspond au contrat consommé par le front', (name, schema) => {
    const result = schema.safeParse(load(name));
    expect(result.success, result.success ? '' : JSON.stringify(result.error.issues, null, 2)).toBe(
      true,
    );
  });

  it('les secrets restent cachés tant que la partie tourne', () => {
    for (const name of [
      'classic_state_running',
      'classic_guess_wrong',
      'covertest_state_autostart',
      'covertest_guess_wrong',
      'emoji_guess_wrong',
      'vision_guess_scored',
    ]) {
      const payload = fixture(name) as { secret_title?: unknown };
      expect(payload.secret_title ?? null, name).toBeNull();
    }
  });

  it('les secrets sont révélés en fin de partie', () => {
    for (const name of ['classic_guess_win', 'covertest_guess_win', 'quizwho_guess_win']) {
      const payload = fixture(name) as { secret_title?: unknown };
      expect(typeof payload.secret_title, name).toBe('string');
    }
  });
});

// --------------------------------------------------------------------------- //
// Complétude : chaque fixture enregistrée côté pytest doit être rejouée ici.
// Une fixture ajoutée côté back sans miroir front échoue immédiatement.
// --------------------------------------------------------------------------- //

describe('complétude du contrat', () => {
  it('chaque fixture de tests/contracts/games est exercée par cette suite', () => {
    const onDisk = fs
      .readdirSync(FIXTURES)
      .filter((f) => f.endsWith('.json'))
      .map((f) => f.replace(/\.json$/, ''))
      .sort();
    expect(onDisk.length).toBeGreaterThan(0);
    expect([...covered].sort()).toEqual(onDisk);
  });
});
