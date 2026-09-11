import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { SuwayomiWakePanel } from '../SuwayomiWakePanel';

describe('SuwayomiWakePanel', () => {
  it('nomme l échec du démarrage sans annoncer une machine qui monte', () => {
    // Mesure du 2026-09-11 : le front affichait « le serveur démarre » pendant
    // que Compute refusait trois fois de suite. Le texte doit dire l'inverse.
    render(<SuwayomiWakePanel state="capacity_unavailable" />);

    expect(screen.getByRole('heading', { name: /n.a pas démarré/i })).toBeInTheDocument();
    expect(screen.getByText(/pas un problème de ton côté/i)).toBeInTheDocument();
    expect(screen.queryByText(/se recharge toute seule/i)).toBeNull();
  });

  it('propose de réessayer', () => {
    // Un état vide sans geste possible est une impasse. Côté serveur le
    // backoff rend ce clic instantané et sans coût pendant la pénurie.
    const onRetry = vi.fn();
    render(<SuwayomiWakePanel state="capacity_unavailable" onRetry={onRetry} />);

    fireEvent.click(screen.getByRole('button', { name: /réessayer/i }));

    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('distingue l abandon des reprises de la pénurie', () => {
    render(<SuwayomiWakePanel state="starting" givenUp />);

    expect(screen.getByRole('heading', { name: /trop de temps/i })).toBeInTheDocument();
  });

  it('ne rend rien quand il n y a rien à dire', () => {
    const { container } = render(<SuwayomiWakePanel state={null} />);

    expect(container).toBeEmptyDOMElement();
  });
});
