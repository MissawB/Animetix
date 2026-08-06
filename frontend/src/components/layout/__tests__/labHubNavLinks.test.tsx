import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Footer from '../Footer';
import SidebarDrawer from '../SidebarDrawer';

vi.mock('../../../features/billing/components/AdSlot', () => ({
  AdSlot: () => null,
}));

/** Les trois hubs de labs. Chacun est la seule porte d'entrée vers ses labs :
 *  en oublier un dans la nav rend tout un pan de l'app injoignable au clic
 *  (c'était le cas des Insight Labs, orphelins alors que leur route existait). */
const LAB_HUBS = ['/lab/forge-hub/', '/lab/', '/lab/cognition-hub/'];

describe('lab hub navigation links', () => {
  it('links every lab hub from the footer', () => {
    const { container } = render(
      <MemoryRouter>
        <Footer />
      </MemoryRouter>,
    );
    for (const hub of LAB_HUBS) {
      expect(container.querySelector(`a[href="${hub}"]`)).toBeInTheDocument();
    }
  });

  it('links every lab hub from the sidebar', () => {
    const { container } = render(
      <MemoryRouter>
        <SidebarDrawer
          isSidebarOpen
          isAuthenticated={false}
          user={null}
          pathname="/"
          toggleSidebar={vi.fn()}
        />
      </MemoryRouter>,
    );
    for (const hub of LAB_HUBS) {
      expect(container.querySelector(`a[href="${hub}"]`)).toBeInTheDocument();
    }
  });
});
