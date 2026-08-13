import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import PricingPage from '../PricingPage';
import { useAuthStore } from '../../../store/authStore';
import { socialService } from '../../../features/social/services/socialService';
import { apiClient } from '../../../utils/apiClient';
import { useToastStore } from '../../../store/toastStore';

vi.mock('../../../store/authStore');
vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
vi.mock('../../../store/toastStore', () => {
  const addToast = vi.fn();
  const store = () => ({ addToast });
  store.getState = () => ({ addToast });
  return { useToastStore: store };
});
vi.mock('../../../features/social/services/socialService', () => ({
  socialService: {
    updateAccountSettings: vi.fn().mockResolvedValue({ status: 'updated' }),
  },
}));

const mockNavigate = vi.fn();
vi.mock('react-router-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-router-dom')>();
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

const renderWithQueryClient = (ui: React.ReactElement) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>{ui}</BrowserRouter>
    </QueryClientProvider>,
  );
};

describe('PricingPage (Espace Sponsors)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    // Defaut : tout appel reseau reussit. Sans cela, le mock rend `undefined`
    // et les composants qui enchainent sur la promesse plantent au montage.
    vi.mocked(apiClient).mockResolvedValue({} as never);
  });

  const mockGuest = () => {
    vi.mocked(useAuthStore).mockReturnValue({
      user: null,
      isAuthenticated: false,
      checkAuth: vi.fn(),
    } as unknown as ReturnType<typeof useAuthStore>);
  };

  const mockUser = () => {
    const checkAuth = vi.fn().mockResolvedValue(undefined);
    vi.mocked(useAuthStore).mockReturnValue({
      user: { tier: 'standard', unlocked_badges: [] },
      isAuthenticated: true,
      checkAuth,
      refetchUser: vi.fn().mockResolvedValue(undefined),
    } as unknown as ReturnType<typeof useAuthStore>);
    return { checkAuth };
  };

  it('renders correctly for guests', () => {
    mockGuest();

    renderWithQueryClient(<PricingPage />);

    expect(screen.getByText(/Sponsoring & Boost/i)).toBeInTheDocument();
    expect(screen.getByText(/Recharge Quota/i)).toBeInTheDocument();
    expect(screen.getByText(/Boost Cyber-Nexus/i)).toBeInTheDocument();
  });

  it('redirects to login when a guest tries to boost', () => {
    mockGuest();

    renderWithQueryClient(<PricingPage />);

    const boostButton = screen.getByText('ACTIVER LE BOOST');
    fireEvent.click(boostButton);

    expect(mockNavigate).toHaveBeenCalledWith('/login?redirect=/pricing/');
  });

  // Conformité AdSense : le boost est une action directe — aucune publicité
  // à visionner, aucune récompense conditionnée à une annonce.
  it('activates the boost directly for a logged-in user, without any ad gate', async () => {
    mockUser();

    renderWithQueryClient(<PricingPage />);

    fireEvent.click(screen.getByText('ACTIVER LE BOOST'));

    await waitFor(() => {
      expect(socialService.updateAccountSettings).toHaveBeenCalledWith({ tier: 'premium' });
    });
    expect(screen.queryByText(/Pub récompensée/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/VISIONNEZ LA PUB/i)).not.toBeInTheDocument();
  });

  // La recharge est limitée à une fois par 24 h côté backend, qui répond 429
  // avec un message explicite. `apiClient` affiche DÉJÀ ce message ; ajouter ici
  // un toast « Erreur » le double et le contredit — un délai n'est pas une
  // erreur.
  describe('recharge de quota refusée', () => {
    const erreur = (status: number, message: string) =>
      Object.assign(new Error(message), { status });

    /** Cible la route de recharge par son URL : d'autres composants de la page
     *  appellent aussi `apiClient`, donc un `mockRejectedValueOnce` serait
     *  consommé par le mauvais appel selon l'ordre de montage. */
    const refillRejette = (err: Error) =>
      vi
        .mocked(apiClient)
        .mockImplementation((url: string) =>
          url.includes('refill_quota')
            ? Promise.reject(err)
            : (Promise.resolve({}) as ReturnType<typeof apiClient>),
        );

    it('ne double pas le message quand le backend impose un délai (429)', async () => {
      mockUser();
      const { addToast } = useToastStore.getState();
      refillRejette(
        erreur(429, 'Recharge déjà utilisée. Prochain crédit possible le 14/08/2026 à 09:00 UTC.'),
      );

      renderWithQueryClient(<PricingPage />);
      fireEvent.click(screen.getByText('RECHARGER MON QUOTA'));

      await waitFor(() => expect(apiClient).toHaveBeenCalled());
      await waitFor(() =>
        expect(addToast).not.toHaveBeenCalledWith(
          expect.stringMatching(/Erreur lors de la recharge/i),
          'error',
        ),
      );
    });

    it('signale toujours les vraies erreurs', async () => {
      mockUser();
      const { addToast } = useToastStore.getState();
      refillRejette(erreur(500, 'Boom'));

      renderWithQueryClient(<PricingPage />);
      fireEvent.click(screen.getByText('RECHARGER MON QUOTA'));

      await waitFor(() =>
        expect(addToast).toHaveBeenCalledWith(
          expect.stringMatching(/Erreur lors de la recharge/i),
          'error',
        ),
      );
    });
  });
});
