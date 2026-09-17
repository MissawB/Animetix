import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import CoveOraclePage from '../CoveOraclePage';

/** La trace de vérification : ce que le graphe a dit, et quand il s'est tu. */

const mockApi = vi.fn();
vi.mock('../../../utils/apiClient', () => ({
  apiClient: (...args: unknown[]) => mockApi(...args),
}));

const trace = (over: Record<string, unknown> = {}) => ({
  baseline: 'Eiichiro Oda a créé One Piece, publié par Shueisha.',
  verification_plan: ['Qui a créé One Piece ?', 'Qui publie One Piece ?'],
  verifications: [
    {
      query: 'Qui a créé One Piece ?',
      entities: ['Eiichiro Oda', 'One Piece'],
      context_found: true,
      result: 'Réseau de Eiichiro Oda : Toei Animation (1 œuvre).',
    },
    {
      query: 'Qui publie One Piece ?',
      entities: ['Shueisha'],
      context_found: false,
      result: 'Shueisha, dans le Weekly Shōnen Jump.',
    },
  ],
  final_response: 'One Piece est écrit par Eiichiro Oda et publié par Shueisha.',
  ...over,
});

const ask = async () => {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter>
        <CoveOraclePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  fireEvent.change(screen.getByLabelText('Question sur le lore'), {
    target: { value: 'Qui a créé One Piece ?' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Vérifier les faits' }));
  await screen.findByText(/Réseau de Eiichiro Oda/);
};

describe('CoveOraclePage', () => {
  beforeEach(() => vi.clearAllMocks());

  it('marque « Le graphe a répondu » sur la seule sous-question qui a eu du contexte', async () => {
    mockApi.mockResolvedValue(trace());
    await ask();
    expect(mockApi).toHaveBeenCalledWith('/api/v1/cognition/cove-oracle/', {
      method: 'POST',
      body: JSON.stringify({ question: 'Qui a créé One Piece ?', media_type: 'anime' }),
    });
    expect(screen.getAllByText('Le graphe a répondu')).toHaveLength(1);
    expect(screen.getByText('le modèle, plus le graphe des œuvres')).toBeInTheDocument();
    expect(screen.queryByRole('status')).toBeNull();
  });

  it('quand le graphe n’a pas répondu, le dit en tête des sous-questions', async () => {
    mockApi.mockResolvedValue(
      trace({
        graph_degraded: true,
        verifications: trace().verifications.map((v) => ({ ...v, context_found: false })),
      }),
    );
    await ask();
    expect(screen.getByRole('status')).toHaveTextContent(/n’a pas répondu/);
    expect(screen.getByText('le graphe n’a pas répondu')).toBeInTheDocument();
    expect(screen.queryByText('Le graphe a répondu')).toBeNull();
  });
});
