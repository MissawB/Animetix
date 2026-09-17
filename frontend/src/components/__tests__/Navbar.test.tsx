import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import Navbar from '../Navbar';

// Mock the stores
vi.mock('../../store/uiStore', () => ({
  useUIStore: vi.fn((selector) => selector({ toggleSidebar: vi.fn() })),
}));

let user: Record<string, unknown> | null = null;
vi.mock('../../store/authStore', () => ({
  useAuthStore: vi.fn(() => ({
    user,
    logout: vi.fn(),
  })),
}));

vi.mock('../../store/notificationStore', () => ({
  useNotificationStore: vi.fn(() => ({
    unreadCount: 0,
    clearUnread: vi.fn(),
  })),
}));

// Mock react-i18next
vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe('Navbar', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    user = null;
  });

  it('le menu du compte mène à « Votre aura » et ne porte plus ni palier ni panneau', () => {
    user = { id: 1, username: 'otaku', tier: 'premium', wallet_balance: 12 };
    render(
      <MemoryRouter>
        <Navbar />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByLabelText('nav.account_menu'));
    expect(screen.getByRole('menuitem', { name: /nav\.nexus/ })).toHaveAttribute(
      'href',
      '/social/nexus/',
    );
    expect(screen.queryByText(/nav\.tier_|nav\.hyper_perso|nav\.perso_settings/)).toBeNull();
    expect(screen.queryByRole('menuitemcheckbox')).toBeNull();
  });

  it('renders the sidebar toggle button', () => {
    render(
      <MemoryRouter>
        <Navbar />
      </MemoryRouter>,
    );

    expect(screen.getByLabelText('nav.toggle_sidebar')).toBeInTheDocument();
  });

  it('shows auth links when logged out', () => {
    render(
      <MemoryRouter>
        <Navbar />
      </MemoryRouter>,
    );

    const registerLink = screen.getByText(/auth\.register/i).closest('a');
    expect(registerLink).toHaveAttribute('href', '/auth/register/');
  });
});
