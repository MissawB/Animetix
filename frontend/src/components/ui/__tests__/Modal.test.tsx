import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { Modal } from '../Modal';

describe('Modal Component', () => {
  it('renders role="dialog" and aria-modal="true" when open', () => {
    render(
      <Modal isOpen={true} onClose={vi.fn()} title="Test Dialog">
        <div>Modal Content</div>
      </Modal>,
    );

    const dialog = screen.getByRole('dialog');
    expect(dialog).toBeInTheDocument();
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(screen.getByText('Test Dialog')).toBeInTheDocument();
    expect(screen.getByText('Modal Content')).toBeInTheDocument();
  });

  it('does not render when isOpen is false', () => {
    render(
      <Modal isOpen={false} onClose={vi.fn()} title="Test Dialog">
        <div>Modal Content</div>
      </Modal>,
    );

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('calls onClose when close button is clicked', () => {
    const handleClose = vi.fn();
    render(
      <Modal isOpen={true} onClose={handleClose} title="Test Dialog">
        <div>Modal Content</div>
      </Modal>,
    );

    const closeButton = screen.getByRole('button', { name: /fermer/i });
    fireEvent.click(closeButton);
    expect(handleClose).toHaveBeenCalledTimes(1);
  });

  it('calls onClose when Escape key is pressed', () => {
    const handleClose = vi.fn();
    render(
      <Modal isOpen={true} onClose={handleClose} title="Test Dialog">
        <div>Modal Content</div>
      </Modal>,
    );

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(handleClose).toHaveBeenCalledTimes(1);
  });

  it('locks body scroll when open and restores it when unmounted', () => {
    const { unmount } = render(
      <Modal isOpen={true} onClose={vi.fn()} title="Test Dialog">
        <div>Modal Content</div>
      </Modal>,
    );

    expect(document.body.style.overflow).toBe('hidden');

    unmount();
    expect(document.body.style.overflow).toBe('');
  });

  it('déclare son panneau comme surface sombre', () => {
    // Le panneau est `bg-surface-card` sous `data-bs-theme="dark"` : sombre dans
    // les DEUX éditions, parce que le token lit sa valeur de nuit sous la
    // déclaration. Sans elle, les tokens du compilateur CSS ne changent pas. Sans `text-surface-text` SUR LE PANNEAU, un enfant sans sa
    // propre classe couleur hérite du parent (page light) — color est une valeur
    // CALCULÉE, pas un token. Cette pairing sur un nœud garantit que les douze
    // composants qui rendent ici héritent le bon texte (#f1f0e7, pas #16150F).
    // jsdom ne calcule pas la cascade, donc on teste le couplage de l'attribut
    // et de la classe sur ce nœud, pas le contraste final.
    render(
      <Modal isOpen onClose={vi.fn()} title="Test Dialog">
        <div>Modal Content</div>
      </Modal>,
    );

    const dialog = screen.getByRole('dialog');
    expect(dialog).toHaveAttribute('data-bs-theme', 'dark');
    expect(dialog).toHaveClass('text-surface-text');
  });
});
