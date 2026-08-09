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
    // Le panneau est `bg-navy-900/95 dark:bg-[#0a0a14]` : sombre dans les DEUX
    // éditions. Sans cette déclaration, un enfant qui écrit `text-surface-text`
    // reçoit l'encre de l'édition COURANTE — en matin, #16150F sur #1a1a2e,
    // soit 1.07:1. Invisible. Douze composants rendent ici.
    render(
      <Modal isOpen onClose={vi.fn()} title="Test Dialog">
        <div>Modal Content</div>
      </Modal>,
    );

    expect(screen.getByRole('dialog')).toHaveAttribute('data-bs-theme', 'dark');
  });
});
