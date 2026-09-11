import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Footer from '../Footer';
import SidebarDrawer from '../SidebarDrawer';

vi.mock('../../../features/billing/components/AdSlot', () => ({
  AdSlot: () => null,
}));

/** Les trois hubs de labs. Chacun est la seule porte d'entrée vers ses labs :
 *  en oublier un dans la nav rend tout un pan de l'app injoignable au clic
 *  (c'était le cas des Insight Labs, orphelins alors que leur route existait).
 *  Le footer — plan du site — les lie tous ; le tiroir ne lie que le hub
 *  Creative, qui mène aux deux autres (voir ForgeHubPage.test). */
const LAB_HUBS = ['/lab/forge-hub/', '/lab/', '/lab/cognition-hub/'];

/** Pages qui n'étaient joignables QUE par le tiroir avant son allègement :
 *  elles doivent rester dans le plan du site. */
const FORMERLY_SIDEBAR_ONLY = ['/media/manga/offline/', '/social/sync/', '/social/friends/'];

const renderSidebar = (props: Partial<React.ComponentProps<typeof SidebarDrawer>> = {}) =>
  render(
    <MemoryRouter>
      <SidebarDrawer
        isSidebarOpen
        isAuthenticated={false}
        user={null}
        pathname="/"
        toggleSidebar={vi.fn()}
        {...props}
      />
    </MemoryRouter>,
  );

describe('site map (footer)', () => {
  it('links every lab hub', () => {
    const { container } = render(
      <MemoryRouter>
        <Footer />
      </MemoryRouter>,
    );
    for (const hub of LAB_HUBS) {
      expect(container.querySelector(`a[href="${hub}"]`)).toBeInTheDocument();
    }
  });

  it('keeps the pages the lighter sidebar no longer lists', () => {
    const { container } = render(
      <MemoryRouter>
        <Footer />
      </MemoryRouter>,
    );
    for (const path of FORMERLY_SIDEBAR_ONLY) {
      expect(container.querySelector(`a[href="${path}"]`)).toBeInTheDocument();
    }
  });
});

describe('sidebar drawer', () => {
  it('links the Creative hub, the single door to the labs', () => {
    const { container } = renderSidebar();
    expect(container.querySelector('a[href="/lab/forge-hub/"]')).toBeInTheDocument();
  });

  it('stays short: at most eight destinations for a signed-in member', () => {
    const { container } = renderSidebar({
      isAuthenticated: true,
      user: { id: 1, username: 'Kirito', email: '', is_authenticated: true, xp: 0 },
    });
    const nav = container.querySelector('nav');
    expect(nav).not.toBeNull();
    expect(nav!.querySelectorAll('a').length).toBeLessThanOrEqual(8);
  });

  it('lists Friends only when signed in', () => {
    const anon = renderSidebar();
    expect(anon.container.querySelector('a[href="/social/friends/"]')).toBeNull();
    anon.unmount();

    const { container } = renderSidebar({
      isAuthenticated: true,
      user: { id: 1, username: 'Kirito', email: '', is_authenticated: true, xp: 0 },
    });
    expect(container.querySelector('a[href="/social/friends/"]')).toBeInTheDocument();
  });

  it('shows the same level as the profile: one level per 500 XP, starting at 1', () => {
    // Le backend calcule `xp // 500 + 1` ; le tiroir affichait un niveau de moins.
    renderSidebar({
      isAuthenticated: true,
      user: { id: 1, username: 'Kirito', email: '', is_authenticated: true, xp: 1250 },
    });
    expect(screen.getByText(/Niv\. 3/)).toBeInTheDocument();
  });
});
