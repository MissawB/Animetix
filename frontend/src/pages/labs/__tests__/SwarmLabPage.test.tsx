import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import SwarmLabPage from '../SwarmLabPage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({
  apiClient: vi.fn(),
}));

const renderPage = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <SwarmLabPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

/** Réponse type de `get_paxos_diagnostics` : acceptation à marge fine (0,7372
 * pour un seuil de 0,70), soit exactement la tranche où le sentinel s'éveille. */
const baseResult = (sentinel: Record<string, unknown> | undefined) => ({
  consensus_score: 0.7372,
  is_recorded: true,
  votes: { 'Expert Lore': 0.2, 'Expert Visuel': 0.95, 'Avocat du Diable': 0.9 },
  weights: { 'Expert Lore': 0.6, 'Expert Visuel': 0.28, 'Avocat du Diable': 0.15 },
  phases: {
    prepare: { proposal_id: 'px-1', promises_received: ['Expert Lore'] },
    accept: { quorum_required: 2, threshold: 0.6 },
    learn: { paxos_state: 'DECIDED', message: 'Fact integrated to Knowledge Graph' },
  },
  ...(sentinel ? { sentinel } : {}),
});

const submit = async (payload: unknown) => {
  vi.mocked(apiClient).mockResolvedValue(payload);
  renderPage();
  fireEvent.click(screen.getByRole('button', { name: /Router & voter/i }));
  // On attend un élément du RÉSULTAT, pas l'appel du mock : `waitFor` réussit
  // dès le premier essai synchrone, donc attendre l'appel ferait tourner toutes
  // les assertions suivantes sur le rendu d'AVANT la réponse.
  await waitFor(() => {
    expect(screen.getByText(/Agrégation pondérée/i)).toBeInTheDocument();
  });
};

describe('SwarmLabPage — bloc sentinel', () => {
  beforeEach(() => vi.mocked(apiClient).mockReset());

  it('annonce le renversement quand le back a réellement inversé le verdict', async () => {
    await submit(
      baseResult({
        triggered: true,
        flipped: true,
        would_flip: true,
        mode: 'active',
        fingerprint: {
          margin: 0.0372,
          minority_size: 1,
          conformity: 0.0,
          top_dissent_relevance: 0.6,
        },
      }),
    );

    expect(screen.getByTestId('sentinel-panel')).toBeInTheDocument();
    expect(screen.getByTestId('sentinel-verdict')).toHaveTextContent(/renversé/i);
    // Sans ça, la page affiche « Fait rejeté » à côté d'un consensus de 73,7 %
    // annoncé au-dessus d'un seuil de 70 % : une contradiction sans explication.
    expect(screen.getByTestId('sentinel-panel')).toHaveTextContent(/dissidence/i);
  });

  it("dit que le renversement n'a PAS été appliqué en mode shadow", async () => {
    await submit(
      baseResult({
        triggered: true,
        flipped: false,
        // Le décideur VOULAIT renverser ; seul le mode l'en a empêché.
        would_flip: true,
        mode: 'shadow',
        fingerprint: {
          margin: 0.0372,
          minority_size: 1,
          conformity: 0.0,
          top_dissent_relevance: 0.6,
        },
      }),
    );

    const verdict = screen.getByTestId('sentinel-verdict');
    expect(verdict).toHaveTextContent(/observation/i);
    // Mutation : le libellé du renversement effectif ne doit PAS apparaître —
    // c'est ce qui distingue ce test du précédent.
    expect(verdict).not.toHaveTextContent(/verdict renversé/i);
    expect(screen.getByTestId('sentinel-mode')).toHaveTextContent(/shadow/i);
  });

  it('dit que le verdict a été confirmé quand le sentinel ne veut pas renverser', async () => {
    await submit(
      baseResult({
        triggered: true,
        flipped: false,
        would_flip: false,
        mode: 'active',
        fingerprint: {
          margin: 0.0372,
          minority_size: 1,
          conformity: 1.0,
          top_dissent_relevance: 0.0,
        },
      }),
    );

    const verdict = screen.getByTestId('sentinel-verdict');
    expect(verdict).toHaveTextContent(/confirmé/i);
    expect(verdict).not.toHaveTextContent(/renversé/i);
    expect(verdict).not.toHaveTextContent(/observation/i);
  });

  it("n'affiche aucun panneau quand le sentinel ne s'est pas déclenché", async () => {
    await submit(
      baseResult({ triggered: false, flipped: false, would_flip: false, mode: 'shadow' }),
    );

    expect(screen.queryByTestId('sentinel-panel')).not.toBeInTheDocument();
  });

  it('ne casse pas quand le back ne renvoie aucun bloc sentinel', async () => {
    // Le bloc est garanti par le back, mais une réponse mise en cache ou une
    // version antérieure du serveur n'en a pas : la page doit rester debout.
    await submit(baseResult(undefined));

    expect(screen.queryByTestId('sentinel-panel')).not.toBeInTheDocument();
    expect(screen.getByText(/Agrégation pondérée/i)).toBeInTheDocument();
  });

  it("expose les chiffres de l'empreinte qui motivent la décision", async () => {
    await submit(
      baseResult({
        triggered: true,
        flipped: true,
        mode: 'active',
        fingerprint: {
          margin: 0.0372,
          minority_size: 1,
          conformity: 0.0,
          top_dissent_relevance: 0.6,
        },
      }),
    );

    const panel = screen.getByTestId('sentinel-panel');
    expect(panel).toHaveTextContent('3.7'); // marge en points de pourcentage
    expect(panel).toHaveTextContent('0.60'); // pertinence du dissident principal
  });
});
