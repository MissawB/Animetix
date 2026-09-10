import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import SupportDashboardPage from '../SupportDashboardPage';

/**
 * La page annonçait « Réponse du Protocole Cyber » sous une icône de cerveau, et
 * lisait un champ nommé `ai_response`. Personne n'a jamais généré quoi que ce
 * soit : le backend des tickets n'existait pas (mesuré le 2026-09-10), et
 * l'arbitrage du même jour a été de répondre **à la main**.
 *
 * Ces tests tiennent les deux moitiés de cet arbitrage :
 *
 * - l'écran ne doit pas attribuer à une IA ce qu'une personne a écrit ;
 * - la liste doit survivre à la pagination DRF (`{count, results}`), qui est
 *   globale dans `settings.REST_FRAMEWORK` alors que la page attend un tableau.
 *   C'est le motif déjà commenté dans `ClubDiscoveryPage`.
 */

const mockGetTickets = vi.fn();
vi.mock('../../../features/support/services/supportService', () => ({
  supportService: {
    getTickets: () => mockGetTickets(),
    createTicket: vi.fn(),
    rateTicket: vi.fn(),
  },
}));

const TICKET = {
  id: 7,
  subject: 'Mon solde est faux',
  query: 'J’ai payé 200 Bx et rien reçu.',
  response: 'Vos 200 Bx ont été recrédités, le workflow avait échoué.',
  status: 'open' as const,
  feedback_score: null,
  created_at: '2026-09-10T10:00:00Z',
};

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <SupportDashboardPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('SupportDashboardPage', () => {
  beforeEach(() => vi.clearAllMocks());

  it('affiche les tickets rendus sous forme de tableau', async () => {
    mockGetTickets.mockResolvedValue([TICKET]);
    renderPage();

    await waitFor(() => expect(screen.getByText('Mon solde est faux')).toBeInTheDocument());
  });

  it('affiche les tickets même quand la réponse est paginée par DRF', async () => {
    // `PageNumberPagination` est activée globalement : la liste arrive dans
    // `results`. Sans la normalisation, `tickets?.find` échouerait et la page
    // resterait vide sans rien dire.
    mockGetTickets.mockResolvedValue({ count: 1, next: null, previous: null, results: [TICKET] });
    renderPage();

    await waitFor(() => expect(screen.getByText('Mon solde est faux')).toBeInTheDocument());
  });

  it('n’attribue pas à une IA une réponse écrite à la main', async () => {
    // Garde de la décision du 2026-09-10. « Protocole Cyber » et l'icône de
    // cerveau annonçaient un générateur qui n'a jamais existé.
    //
    // IL FAUT CLIQUER : le bloc de réponse ne s'affiche qu'une fois un ticket
    // sélectionné (`selectedTicketId` démarre à `null`). Sans ce clic, le test
    // assertait l'absence d'un texte jamais rendu — vert quoi qu'il arrive.
    // Trouvé par mutation : remettre « Protocole Cyber » ne le faisait pas
    // rougir.
    mockGetTickets.mockResolvedValue([TICKET]);
    renderPage();

    await waitFor(() => expect(screen.getByText('Mon solde est faux')).toBeInTheDocument());
    fireEvent.click(screen.getByText('Mon solde est faux'));

    // Le bloc EST rendu — sinon l'assertion suivante ne mesurerait rien.
    expect(await screen.findByText(TICKET.response)).toBeInTheDocument();
    expect(screen.getByText(/réponse de l’équipe/i)).toBeInTheDocument();
    expect(screen.queryByText(/protocole cyber/i)).not.toBeInTheDocument();
  });
});
