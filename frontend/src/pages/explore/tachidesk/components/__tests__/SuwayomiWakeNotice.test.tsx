import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import { SuwayomiWakeNotice } from '../SuwayomiWakeNotice';

describe('SuwayomiWakeNotice — registre transitoire', () => {
  it('annonce le démarrage en cours', () => {
    render(<SuwayomiWakeNotice state="starting" authenticated />);

    expect(screen.getByRole('status')).toHaveTextContent(/démarre/i);
  });

  it('invite un anonyme à se connecter', () => {
    render(<SuwayomiWakeNotice state="asleep" authenticated={false} />);

    expect(screen.getByRole('status')).toHaveTextContent(/connecte-toi/i);
  });

  it('laisse le panneau terminal traiter la pénurie', () => {
    // Deux rendus pour le même état afficheraient le message en double, une
    // fois en bandeau et une fois au centre.
    const { container } = render(<SuwayomiWakeNotice state="capacity_unavailable" authenticated />);

    expect(container).toBeEmptyDOMElement();
  });

  it('laisse le panneau terminal traiter l abandon des reprises', () => {
    const { container } = render(<SuwayomiWakeNotice state="starting" authenticated givenUp />);

    expect(container).toBeEmptyDOMElement();
  });

  it('laisse le panneau terminal traiter la panne', () => {
    const { container } = render(<SuwayomiWakeNotice state="unreachable" authenticated />);

    expect(container).toBeEmptyDOMElement();
  });
});
