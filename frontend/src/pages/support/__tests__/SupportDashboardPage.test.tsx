import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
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
const mockCreateTicket = vi.fn();
const mockRateTicket = vi.fn();
vi.mock('../../../features/support/services/supportService', () => ({
  supportService: {
    getTickets: () => mockGetTickets(),
    createTicket: (...args: unknown[]) => mockCreateTicket(...args),
    rateTicket: (...args: unknown[]) => mockRateTicket(...args),
  },
}));

// L'API exige un compte : la page lit le store pour ne pas appeler l'API à
// vide et expliquer quoi faire. Par défaut, connecté.
let mockAuth = { isAuthenticated: true, isLoading: false };
vi.mock('../../../store/authStore', () => ({
  useAuthStore: (selector: (s: typeof mockAuth) => unknown) => selector(mockAuth),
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
  beforeEach(() => {
    vi.clearAllMocks();
    mockAuth = { isAuthenticated: true, isLoading: false };
  });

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

  it('sans compte : n’appelle pas l’API et dit quoi faire (connexion ou contact)', () => {
    mockAuth = { isAuthenticated: false, isLoading: false };
    renderPage();

    expect(mockGetTickets).not.toHaveBeenCalled();
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs).toEqual(expect.arrayContaining(['/auth/login/', '/contact/']));
  });

  it('après l’envoi, la nouvelle demande s’ouvre directement', async () => {
    mockGetTickets
      .mockResolvedValueOnce([])
      .mockResolvedValue([
        TICKET,
        { ...TICKET, id: 9, subject: 'Le lecteur ne charge pas', response: null },
      ]);
    mockCreateTicket.mockResolvedValue({ ...TICKET, id: 9, subject: 'Le lecteur ne charge pas' });
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: /écrire une demande/i }));
    fireEvent.change(screen.getByLabelText(/sujet/i), {
      target: { value: 'Le lecteur ne charge pas' },
    });
    fireEvent.change(screen.getByLabelText(/votre message/i), {
      target: { value: 'Page blanche sur le chapitre 3.' },
    });
    fireEvent.click(screen.getByRole('button', { name: /envoyer la demande/i }));

    await waitFor(() =>
      expect(mockCreateTicket).toHaveBeenCalledWith({
        subject: 'Le lecteur ne charge pas',
        query: 'Page blanche sur le chapitre 3.',
      }),
    );
    // Le détail de la demande créée est affiché (son sujet en titre), et le
    // formulaire a disparu.
    expect(
      await screen.findByRole('heading', { name: 'Le lecteur ne charge pas' }),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText(/votre message/i)).not.toBeInTheDocument();
  });

  it('note la réponse en mots : Oui envoie 1, Non envoie 0', async () => {
    mockGetTickets.mockResolvedValue([TICKET]);
    mockRateTicket.mockResolvedValue({ ...TICKET, feedback_score: 0 });
    renderPage();

    fireEvent.click(await screen.findByText('Mon solde est faux'));
    fireEvent.click(await screen.findByRole('button', { name: /^non$/i }));
    await waitFor(() => expect(mockRateTicket).toHaveBeenCalledWith(7, 0));
  });
});

/** `translationCompleteness` ne couvre pas `support` : même garde locale que
 *  pour les pages légales — chaque clé appelée existe en FR et en EN. */
describe('SupportDashboardPage translations', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../SupportDashboardPage.tsx'), 'utf-8');
  const used = [...source.matchAll(/'support\.([a-zA-Z_0-9.]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  const lookup = (lang: string, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8')).support,
      );

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(20);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const missing = used.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
