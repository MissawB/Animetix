import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { TranslateMode } from './TranslateMode';
import {
  translatePage,
  TranslationUnavailableError,
  InsufficientBalanceError,
} from '../../translate/translatePage';
import { useReaderStore } from '../../stores/useReaderStore';

vi.mock('../../translate/translatePage', async () => {
  const actual = await vi.importActual<typeof import('../../translate/translatePage')>(
    '../../translate/translatePage',
  );
  return { ...actual, translatePage: vi.fn() };
});

// La garde d'authentification (I2, revue finale) : `TranslateMode` lit
// `useAuthStore` lui-même, comme `LibraryBackupPanel` (même motif, même
// mock). Défaut « authentifié, résolu » pour ne pas affecter les tests
// existants -- seuls les tests de garde le font varier.
let mockIsAuthenticated = true;
let mockIsAuthLoading = false;
let mockWalletBalance = 100;
const mockRefetchUser = vi.fn();
vi.mock('../../../../store/authStore', () => {
  const state = () => ({
    isAuthenticated: mockIsAuthenticated,
    isLoading: mockIsAuthLoading,
    user: { wallet_balance: mockWalletBalance },
    refetchUser: mockRefetchUser,
  });
  const useAuthStore = Object.assign(
    (
      selector: (s: {
        isAuthenticated: boolean;
        isLoading: boolean;
        user: { wallet_balance: number };
        refetchUser: () => void;
      }) => unknown,
    ) => selector(state()),
    { getState: state },
  );
  return { useAuthStore };
});

beforeEach(() => {
  vi.clearAllMocks();
  mockIsAuthenticated = true;
  mockIsAuthLoading = false;
  mockWalletBalance = 100;
  useReaderStore.getState().setPages([{ url: 'blob:page-1', index: 0 }]);
});

describe('TranslateMode', () => {
  it('affiche la traduction à la place de l’originale, et sait revenir', async () => {
    vi.mocked(translatePage).mockResolvedValue('data:image/png;base64,QUJD');
    const user = userEvent.setup();
    render(<TranslateMode />);

    await user.click(screen.getByRole('button', { name: /traduire/i }));

    const img = await screen.findByRole('img');
    expect(img).toHaveAttribute('src', 'data:image/png;base64,QUJD');

    await user.click(screen.getByRole('button', { name: /originale/i }));
    expect(screen.getByRole('img')).toHaveAttribute('src', 'blob:page-1');
  });

  it('dit que la traduction est indisponible plutôt qu’une erreur quelconque', async () => {
    /* La capacité n’est servie que par le brain GPU : c’est l’état normal en
       développement. Un message générique laisserait croire à un problème de
       page ou de réseau. */
    vi.mocked(translatePage).mockRejectedValue(new TranslationUnavailableError());
    const user = userEvent.setup();
    render(<TranslateMode />);

    await user.click(screen.getByRole('button', { name: /traduire/i }));

    expect(await screen.findByText(/indisponible/i)).toBeInTheDocument();
    expect(screen.getByRole('img')).toHaveAttribute('src', 'blob:page-1');
  });

  it('n’affiche jamais la traduction d’une page sur une autre', async () => {
    /* L’appel dure ; si l’utilisateur tourne la page entre-temps, poser
       l’image reçue afficherait le texte d’une page sur le dessin d’une
       autre — faux sans que rien ne le signale. */
    let resolve: (value: string) => void = () => {};
    vi.mocked(translatePage).mockReturnValue(
      new Promise<string>((r) => {
        resolve = r;
      }),
    );
    const user = userEvent.setup();
    render(<TranslateMode />);

    await user.click(screen.getByRole('button', { name: /traduire/i }));

    // La page change PENDANT l’appel.
    useReaderStore.getState().setPages([{ url: 'blob:page-2', index: 0 }]);
    resolve('data:image/png;base64,QUJD');

    expect(await screen.findByRole('img')).toHaveAttribute('src', 'blob:page-2');
  });

  it('ne promet rien que le backend ne fasse', () => {
    render(<TranslateMode />);
    expect(screen.queryByText(/temps réel/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/segment/i)).not.toBeInTheDocument();
  });

  it('annonce le coût avant le clic', () => {
    // Le coût ne doit jamais être découvert APRÈS coup -- il est visible dès
    // le premier rendu, avant tout appel à `runTranslation`.
    render(<TranslateMode />);
    expect(screen.getByText(/20 Bx/)).toBeInTheDocument();
    expect(translatePage).not.toHaveBeenCalled();
  });

  it('n’affiche pas l’action pour un visiteur anonyme confirmé', () => {
    // La route est `IsAuthenticated` côté backend : la conception demande
    // que l'action n'apparaisse pas plutôt qu'un bouton qui échouerait
    // toujours à 403.
    mockIsAuthenticated = false;
    mockIsAuthLoading = false;
    render(<TranslateMode />);

    expect(screen.queryByRole('button', { name: /traduire/i })).not.toBeInTheDocument();
    expect(screen.getByText(/connexion requise/i)).toBeInTheDocument();
  });

  it('affiche encore l’action pendant la résolution de l’authentification', () => {
    // `isAuthenticated` seul ferait apparaître le bouton APRÈS COUP, une
    // fois Firebase tranché -- même piège documenté sur `LibraryBackupPanel`.
    mockIsAuthenticated = false;
    mockIsAuthLoading = true;
    render(<TranslateMode />);

    expect(screen.getByRole('button', { name: /traduire/i })).toBeInTheDocument();
  });

  it('distingue un solde insuffisant d’un échec quelconque', async () => {
    // `ensure_berrix` refuse en 402 avant tout travail : ni une panne, ni
    // une indisponibilité -- le lecteur doit annoncer le vrai motif plutôt
    // que « la traduction a échoué ».
    vi.mocked(translatePage).mockRejectedValue(new InsufficientBalanceError());
    const user = userEvent.setup();
    render(<TranslateMode />);

    await user.click(screen.getByRole('button', { name: /traduire/i }));

    expect(await screen.findByText(/solde.*insuffisant/i)).toBeInTheDocument();
    expect(screen.queryByText(/a échoué/i)).not.toBeInTheDocument();
  });
});

// --- Le solde affiche doit suivre le debit ---------------------------------
//
// Asymetrie mesuree le 2026-09-09 : les chemins qui CREDITENT des Bx
// (`PassiveAdMiner`, `PowerStationPage`, `PricingPage`) appellent tous
// `refetchUser()`. Ceux qui en DEBITENT ne l'appelaient nulle part.
//
// Ici c'est particulierement visible : ce composant AFFICHE le solde et le
// compare au cout de la traduction. Sans rafraichissement, il annonce encore
// l'ancien montant apres un paiement -- et peut donc laisser croire qu'une
// nouvelle traduction est payable alors qu'elle ne l'est plus.

describe('TranslateMode — le solde suit le débit', () => {
  it('rafraîchit le profil après une traduction réussie', async () => {
    vi.mocked(translatePage).mockResolvedValue('data:image/png;base64,QUJD');
    render(<TranslateMode />);

    await userEvent.click(screen.getByRole('button', { name: /traduire|translate/i }));

    expect(mockRefetchUser).toHaveBeenCalled();
  });

  it('ne rafraîchit PAS quand la traduction a échoué', async () => {
    // Rien n'a ete debite : un appel inutile au profil a chaque echec
    // ajouterait une requete pour rien, et masquerait l'intention du premier
    // test (« on rafraichit PARCE QU'on a paye »).
    vi.mocked(translatePage).mockRejectedValue(new TranslationUnavailableError());
    render(<TranslateMode />);

    await userEvent.click(screen.getByRole('button', { name: /traduire|translate/i }));

    expect(mockRefetchUser).not.toHaveBeenCalled();
  });
});

describe('TranslateMode — un clic non authentifié', () => {
  it('propose de se connecter plutôt qu’un échec générique', async () => {
    // Fenetre reelle : pendant la resolution Firebase le bouton EST affiche,
    // pour ne pas clignoter chez les connectes. Un clic anonyme dans cet
    // intervalle -- ou apres expiration de session -- partait en 401/403 et
    // tombait dans « quelque chose s'est mal passe ». La cause est pourtant
    // connue, et l'action a proposer aussi.
    const { AuthenticationRequiredError } = await import('../../translate/translatePage');
    vi.mocked(translatePage).mockRejectedValue(new AuthenticationRequiredError());
    render(<TranslateMode />);

    await userEvent.click(screen.getByRole('button', { name: /traduire|translate/i }));

    expect(await screen.findByText(/connexion requise|log in|sign in/i)).toBeTruthy();
  });
});

// --- Pendant l'attente, l'ecran doit dire quelque chose ---------------------
//
// Le backend enchaine UNE generation LLM PAR BULLE, en serie, dans une requete
// synchrone : l'attente se compte en dizaines de secondes. Or le seul retour
// etait le bouton grise (`disabled`, opacite reduite). L'utilisateur clique et
// plus rien ne bouge.
//
// Ces tests ne couvrent PAS une barre de progression -- la requete etant
// synchrone, le client ne peut rien savoir de l'avancement, et l'exposer
// demanderait de la streamer. Ils couvrent le retour d'ETAT : dire que ca
// travaille, et pourquoi c'est long.

describe('TranslateMode — retour pendant le travail', () => {
  it('annonce que la traduction est en cours', async () => {
    // Promesse jamais resolue : on observe l'etat intermediaire.
    vi.mocked(translatePage).mockReturnValue(new Promise<string>(() => {}));
    render(<TranslateMode />);

    await userEvent.click(screen.getByRole('button', { name: /traduire|translate/i }));

    expect(await screen.findByText(/en cours|in progress/i)).toBeTruthy();
  });

  it('explique pourquoi l’attente est longue', async () => {
    vi.mocked(translatePage).mockReturnValue(new Promise<string>(() => {}));
    render(<TranslateMode />);

    await userEvent.click(screen.getByRole('button', { name: /traduire|translate/i }));

    expect(await screen.findByText(/bulle|bubble/i)).toBeTruthy();
  });

  it('ne montre plus ce message une fois la traduction rendue', async () => {
    // Garde de direction : sans lui, un message affiche en permanence
    // satisferait les deux tests ci-dessus.
    vi.mocked(translatePage).mockResolvedValue('data:image/jpeg;base64,/9j/4AAQ');
    render(<TranslateMode />);

    await userEvent.click(screen.getByRole('button', { name: /traduire|translate/i }));
    await screen.findByRole('img');

    // Les DEUX retours doivent disparaitre : le libelle du bouton ET
    // l'explication. Ne verifier que le premier laissait passer une
    // explication affichee en permanence -- mutation faite, elle ne mordait
    // pas.
    expect(screen.queryByText(/en cours|in progress/i)).toBeNull();
    expect(screen.queryByText(/bulle|bubble/i)).toBeNull();
  });
});
