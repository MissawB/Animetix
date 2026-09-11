import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import CompilerLabPage from '../CompilerLabPage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

/**
 * Audit du 2026-09-10. Le backend n'accepte que trois noyaux, et le champ de
 * cette page etait pre-rempli avec `semantic_cosine_opt`, qui n'en fait pas
 * partie. Le parcours par defaut -- ouvrir, cliquer -- rendait donc 400, et le
 * debit ayant lieu AVANT la liste blanche, il coutait 20 Bx (corrige cote vue,
 * cf. `tests/api/labs/test_compiler_lab_billing.py`).
 *
 * Les trois noms n'apparaissaient que dans le texte du guide, en bas de page :
 * une saisie libre dont les seules valeurs valides sont ecrites ailleurs est
 * une invitation a l'echec. Le contrat teste ici est donc : ce que la page
 * peut soumettre est toujours un noyau que le backend connait.
 */
const NOYAUX_SERVIS = ['cosine_similarity', 'euclidean_distance', 'vector_norm'];

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <CompilerLabPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

const lancer = async () => {
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: /optimisation|optimization/i }));
  return user;
};

describe('CompilerLabPage — le noyau soumis est toujours servi', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApiClient.mockResolvedValue({ status: 'success', message: 'ok' });
  });

  it('soumet un noyau valide sans que le visiteur ait rien saisi', async () => {
    renderPage();

    await lancer();

    await waitFor(() => expect(mockedApiClient).toHaveBeenCalled());
    const corps = JSON.parse(mockedApiClient.mock.calls[0][1]?.body as string);
    expect(NOYAUX_SERVIS).toContain(corps.function_name);
  });

  it('ne propose que des noyaux que le backend accepte', async () => {
    renderPage();

    const choix = screen.getByLabelText(/fonction cible|target function/i);
    const proposes = Array.from(choix.querySelectorAll('option')).map((o) => o.value);

    expect(proposes.length).toBeGreaterThan(0);
    expect(proposes.every((v) => NOYAUX_SERVIS.includes(v))).toBe(true);
  });
});
