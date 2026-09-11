import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

// Unauthenticated → connectWebSocket() hits the auth gate and returns before
// ever constructing a WebSocket, so the render test never touches the (jsdom-
// absent) WebSocket / getUserMedia APIs.
vi.mock('../../../store/authStore', () => ({
  useAuthStore: { getState: () => ({ isAuthenticated: false }) },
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
