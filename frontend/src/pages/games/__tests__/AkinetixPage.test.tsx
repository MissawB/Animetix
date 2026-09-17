import '@testing-library/jest-dom';
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import fs from 'node:fs';
import path from 'node:path';
import AkinetixPage from '../AkinetixPage';
import { useAkinetixStore } from '../../../features/games/stores/akinetixStore';

/**
 * L'interrogatoire : la question sur sa carte, deux sceaux oui / non, trois
 * nuances en mots, le registre des réponses et la jauge réelle du moteur.
 */

const mockService = {
  getState: vi.fn(),
  startGame: vi.fn(),
  submitAnswer: vi.fn(),
  submitConfirmation: vi.fn(),
  rejectGuess: vi.fn(),
};
vi.mock('../../../features/games/services/akinetixService', () => ({
  akinetixService: {
    getState: (...a: unknown[]) => mockService.getState(...a),
    startGame: (...a: unknown[]) => mockService.startGame(...a),
    submitAnswer: (...a: unknown[]) => mockService.submitAnswer(...a),
    submitConfirmation: (...a: unknown[]) => mockService.submitConfirmation(...a),
    rejectGuess: (...a: unknown[]) => mockService.rejectGuess(...a),
  },
}));

const state = (over: Partial<Record<string, unknown>> = {}) => ({
  currentQuestion: 'Est-ce un personnage masculin ?',
  history: [],
  aiGuess: null,
  confidence: 0.25,
  rejectedGuesses: [],
  guessesLeft: null,
  gameOver: false,
  ...over,
});

const renderPage = (
  route: { pathname: string; state?: unknown } = { pathname: '/akinetix/play/' },
) =>
  render(
    <MemoryRouter initialEntries={[route]}>
      <AkinetixPage />
    </MemoryRouter>,
  );

describe('AkinetixPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAkinetixStore.setState({ gameState: null, isLoading: true, error: null });
    mockService.getState.mockResolvedValue(state());
  });

  it('pose la question, montre la jauge réelle, et une réponse oui enchaîne la suivante', async () => {
    mockService.submitAnswer.mockResolvedValue(
      state({
        history: [{ q: 'Est-ce un personnage masculin ?', a: 'OUI' }],
        currentQuestion: 'A-t-il les cheveux blonds ?',
        confidence: 0.5,
      }),
    );
    renderPage();
    expect(await screen.findByText(/Est-ce un personnage masculin/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Question 1');
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '25');
    expect(screen.getByText('Rien encore.')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Oui/ }));
    await waitFor(() => expect(mockService.submitAnswer).toHaveBeenCalledWith('OUI'));
    expect(await screen.findByText(/A-t-il les cheveux blonds/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Question 2');
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '50');
    // le registre garde la question et la réponse en mots
    expect(screen.getByRole('list')).toHaveTextContent(/Est-ce un personnage masculin \?.*Oui/);
  });

  it('les nuances envoient les trois réponses du moteur', async () => {
    mockService.submitAnswer.mockResolvedValue(state());
    renderPage();
    await screen.findByText(/Est-ce un personnage masculin/);
    fireEvent.click(screen.getByRole('button', { name: 'Plutôt oui' }));
    fireEvent.click(screen.getByRole('button', { name: 'Plutôt non' }));
    fireEvent.click(screen.getByRole('button', { name: 'Je ne sais pas' }));
    await waitFor(() => expect(mockService.submitAnswer).toHaveBeenCalledTimes(3));
    expect(mockService.submitAnswer.mock.calls.map((c) => c[0])).toEqual([
      'PROBABLEMENT',
      'PROBABLEMENT PAS',
      'JE NE SAIS PAS',
    ]);
  });

  it('à la fin, l’IA tranche ; refuser sans budget demande le titre, qui est noté', async () => {
    mockService.getState.mockResolvedValue(
      state({ gameOver: true, aiGuess: 'Berserk', confidence: 1, rejectedGuesses: ['Claymore'] }),
    );
    mockService.rejectGuess.mockRejectedValue(new Error('400'));
    mockService.submitConfirmation.mockResolvedValue(undefined);
    mockService.startGame.mockResolvedValue(state());
    renderPage();
    expect(await screen.findByText('Berserk')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/L’IA tranche/);
    fireEvent.click(screen.getByRole('button', { name: /l’IA se trompe/ }));
    const input = await screen.findByPlaceholderText(/titre ou le nom exact/);
    fireEvent.change(input, { target: { value: 'Vinland Saga' } });
    fireEvent.click(screen.getByRole('button', { name: 'Je le note' }));
    await waitFor(() =>
      expect(mockService.submitConfirmation).toHaveBeenCalledWith(false, 'Vinland Saga'),
    );
  });

  it('dit « écarté » avec le compte restant, et n’a plus ni journal d’analyse ni noyau', async () => {
    mockService.getState.mockResolvedValue(
      state({ rejectedGuesses: ['Claymore', 'Berserk'], guessesLeft: 1 }),
    );
    renderPage();
    await screen.findByText(/Est-ce un personnage masculin/);
    expect(screen.getByText(/Écarté/)).toHaveTextContent('Claymore, Berserk');
    expect(screen.getByText(/1 proposition restante/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/Journal|Analyse|Noyau|Anomalie/);
  });

  it('quand la partie ne démarre pas, le dit en clair et propose de recommencer', async () => {
    mockService.getState.mockRejectedValue(new Error('no game'));
    mockService.startGame.mockRejectedValue(new Error('Serveur injoignable'));
    renderPage();
    expect(await screen.findByText(/n’a pas pu démarrer/)).toBeInTheDocument();
    expect(screen.getByText('Serveur injoignable')).toBeInTheDocument();
    mockService.startGame.mockResolvedValue(state());
    fireEvent.click(screen.getByRole('button', { name: 'Recommencer' }));
    expect(await screen.findByText(/Est-ce un personnage masculin/)).toBeInTheDocument();
  });
});

describe('Akinetix translations', () => {
  const files = [
    path.resolve(__dirname, '../AkinetixPage.tsx'),
    path.resolve(__dirname, '../AkinetixLobbyPage.tsx'),
  ];
  const source = files.map((f) => fs.readFileSync(f, 'utf-8')).join('\n');
  const used = [...source.matchAll(/'games\.akinetix\.([a-zA-Z_0-9.]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  const lookup = (lang: string, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8')).games
          ?.akinetix,
      );

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(25);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const missing = used.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
