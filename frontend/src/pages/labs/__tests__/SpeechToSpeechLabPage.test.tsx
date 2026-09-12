import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

// Unauthenticated → connectWebSocket() hits the auth gate and returns before
// ever constructing a WebSocket, so the render test never touches the (jsdom-
// absent) WebSocket / getUserMedia APIs. `getState` est un `vi.fn()` : les
// tests de la section « websocket vs disponibilité » l'écrasent pour rendre
// l'utilisateur authentifié, seule façon d'isoler le nouveau garde-fou de
// disponibilité de l'ancien garde-fou d'authentification.
vi.mock('../../../store/authStore', () => ({
  useAuthStore: { getState: vi.fn(() => ({ isAuthenticated: false })) },
}));
vi.mock('../../../utils/firebase', () => ({ auth: { currentUser: null } }));

const profile = {
  id: 7,
  name: 'Kana Hanazawa',
  language: 'japanese',
  roles: 'Nadeko',
  definition: 'Iconic seiyuu.',
};

import SpeechToSpeechLabPage from '../SpeechToSpeechLabPage';
import { useAuthStore } from '../../../store/authStore';

const renderPage = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <SpeechToSpeechLabPage />
    </QueryClientProvider>,
  );
};

describe('SpeechToSpeechLabPage', () => {
  beforeEach(() => {
    global.fetch = vi.fn(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve({ results: [profile] }) }),
    ) as unknown as typeof fetch;
  });

  it('renders the casting sidebar, live console and guide', async () => {
    renderPage();

    // Header
    expect(screen.getByText(/SPEECH-TO-SPEECH/i)).toBeInTheDocument();
    // Casting sidebar
    expect(screen.getByText('Casting Persona')).toBeInTheDocument();
    expect(screen.getByText('Gemini Native Voice')).toBeInTheDocument();
    // Live console
    expect(screen.getByText(/Transcription en Direct/i)).toBeInTheDocument();
    // Guide
    expect(screen.getByText(/Guide du Live/i)).toBeInTheDocument();
    // A fetched profile shows up in the casting list
    expect(await screen.findByText('Kana Hanazawa')).toBeInTheDocument();
  });
});

/** `fetch` par URL : la disponibilité et le catalogue seiyuu répondent
 *  différemment, comme sur le vrai backend. */
const repondreSelon = (reponses: Record<string, unknown>) => {
  global.fetch = vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    const cle = Object.keys(reponses).find((prefixe) => url.startsWith(prefixe));
    if (!cle) return Promise.reject(new Error(`appel inattendu : ${url}`));
    return Promise.resolve({ ok: true, json: () => Promise.resolve(reponses[cle]) });
  }) as unknown as typeof fetch;
};

const URL_DISPONIBILITE = '/api/v1/labs/availability/';
const URL_SEIYUU = '/api/v1/labs/audio/seiyuu/';

describe('SpeechToSpeechLabPage — disponibilité du moteur', () => {
  it("dit la raison et retire le bouton d'enregistrement quand le moteur est indisponible", async () => {
    repondreSelon({
      [URL_DISPONIBILITE]: {
        'speech-to-speech': { available: false, reason: 'aucun moteur configure pour clone_voice' },
      },
      [URL_SEIYUU]: { results: [profile] },
    });
    renderPage();

    await screen.findByText(/aucun moteur configure pour clone_voice/);
    expect(screen.queryByRole('button', { name: /parler au micro/i })).not.toBeInTheDocument();
  });

  it('garde la liaison live et son bouton quand le moteur est explicitement disponible', async () => {
    repondreSelon({
      [URL_DISPONIBILITE]: { 'speech-to-speech': { available: true, reason: null } },
      [URL_SEIYUU]: { results: [profile] },
    });
    renderPage();

    expect(await screen.findByRole('button', { name: /parler au micro/i })).toBeInTheDocument();
  });
});

/**
 * Un `speech-to-speech` indisponible ne doit pas seulement cacher le bouton :
 * la page ne doit PAS ouvrir de socket (ni aller chercher un jeton Firebase)
 * contre un moteur que l'API vient de déclarer absent. On authentifie
 * l'utilisateur dans ces deux tests pour isoler ce garde-fou de l'ancien
 * garde-fou d'authentification (sinon un utilisateur non connecté masquerait
 * la régression : le socket ne s'ouvrirait de toute façon jamais).
 */
describe('SpeechToSpeechLabPage — le socket suit la disponibilité', () => {
  let WebSocketSpy: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.mocked(useAuthStore.getState).mockReturnValue({ isAuthenticated: true } as ReturnType<
      typeof useAuthStore.getState
    >);
    // Fonction classique (pas une flèche) : `new WebSocket(...)` doit rester
    // constructible, ce qu'une arrow function ne permet jamais.
    WebSocketSpy = vi.fn(function MockWebSocket() {
      return { close: vi.fn(), send: vi.fn() };
    });
    vi.stubGlobal('WebSocket', WebSocketSpy);
  });

  it("n'ouvre jamais de socket quand le moteur est indisponible", async () => {
    repondreSelon({
      [URL_DISPONIBILITE]: {
        'speech-to-speech': { available: false, reason: 'aucun moteur configure pour clone_voice' },
      },
      [URL_SEIYUU]: { results: [profile] },
    });
    renderPage();

    await screen.findByText(/aucun moteur configure pour clone_voice/);
    // Laisse le setTimeout(100ms) du montage s'écouler s'il devait, à tort, se déclencher.
    await new Promise((resolve) => setTimeout(resolve, 150));
    expect(WebSocketSpy).not.toHaveBeenCalled();
  });

  it('ouvre le socket une fois quand le moteur est explicitement disponible', async () => {
    repondreSelon({
      [URL_DISPONIBILITE]: { 'speech-to-speech': { available: true, reason: null } },
      [URL_SEIYUU]: { results: [profile] },
    });
    renderPage();

    await screen.findByRole('button', { name: /parler au micro/i });
    await new Promise((resolve) => setTimeout(resolve, 150));
    expect(WebSocketSpy).toHaveBeenCalledTimes(1);
  });
});
