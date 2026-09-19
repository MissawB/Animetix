import React from 'react';
import { render, screen, act } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import ExpertNexusPanel from '../ExpertNexusPanel';
import type { SSEEvent, UseSSEOptions } from '../../../../hooks/useSSE';

// Vu en prod le 2026-09-19 : quand le serveur rédige une seconde fois (Librarian
// après une basse confiance, ou correction demandée par le Juge), il repart de
// `ctx.full_answer = ""` — mais le panneau concaténait tous les jetons, et le
// visiteur lisait deux réponses collées (1 892 caractères, la seconde commençant
// sans espace après le point de la première). Le serveur émet désormais un
// événement `reset` avant chaque rédaction ; le panneau efface.

let capturedOnEvent: ((e: SSEEvent) => void | 'close') | null = null;
vi.mock('../../../../hooks/useSSE', () => ({
  useSSE: (opts: UseSSEOptions) => {
    capturedOnEvent = opts.onEvent;
    return { start: vi.fn(), stop: vi.fn(), isStreaming: true, error: null, errorKind: null };
  },
}));
vi.mock('react-force-graph-2d', () => ({
  default: () => <div data-testid="force-graph-mock" />,
}));
vi.mock('../../../../components/LazyForceGraph2D', () => ({
  default: () => <div data-testid="force-graph-mock" />,
}));

const emit = (e: SSEEvent) => act(() => void capturedOnEvent?.(e));

describe('ExpertNexusPanel', () => {
  beforeEach(() => {
    capturedOnEvent = null;
    render(
      <MemoryRouter>
        <ExpertNexusPanel query="Qui a réalisé Perfect Blue ?" onStreamingChange={() => {}} />
      </MemoryRouter>,
    );
  });

  it('accumulates the tokens of one synthesis', () => {
    emit({ type: 'token', content: 'Satoshi ' });
    emit({ type: 'token', content: 'Kon.' });
    expect(screen.getByText('Satoshi Kon.')).toBeInTheDocument();
  });

  it('a reset event replaces the first synthesis instead of gluing the second to it', () => {
    emit({ type: 'token', content: 'Première rédaction, incertaine.' });
    emit({
      type: 'thought',
      content: '[Uncertainty] Basse confiance. Déclenchement du Librarian...',
    });
    emit({ type: 'reset', content: null });
    emit({ type: 'token', content: 'Seconde rédaction, ' });
    emit({ type: 'token', content: 'la seule à lire.' });

    expect(screen.getByText('Seconde rédaction, la seule à lire.')).toBeInTheDocument();
    expect(screen.queryByText(/Première rédaction/)).not.toBeInTheDocument();
  });

  it("an error event shows the server's reason, not « Berrix insuffisants »", () => {
    // Vu en prod : brain froid, aucune réponse — le panneau affichait « Berrix
    // insuffisants » à un visiteur qui avait du solde. Le serveur dit désormais
    // pourquoi, et qu'il n'a rien débité.
    emit({
      type: 'error',
      content: "Aucune réponse : le brain charge encore son modèle. Rien n'a été débité.",
    });
    expect(screen.getByText(/le brain charge encore son modèle/)).toBeInTheDocument();
    expect(screen.queryByText(/Berrix insuffisants/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Recharger des Berrix/)).not.toBeInTheDocument();
  });
});
