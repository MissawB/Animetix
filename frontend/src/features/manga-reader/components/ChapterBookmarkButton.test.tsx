import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ChapterBookmarkButton } from './ChapterBookmarkButton';

describe('ChapterBookmarkButton', () => {
  it('announces that the chapter is not bookmarked yet', () => {
    render(<ChapterBookmarkButton isBookmarked={false} onToggle={vi.fn()} />);

    expect(screen.getByRole('button')).toHaveAttribute('aria-pressed', 'false');
  });

  it('announces that the chapter is bookmarked', () => {
    render(<ChapterBookmarkButton isBookmarked onToggle={vi.fn()} />);

    expect(screen.getByRole('button')).toHaveAttribute('aria-pressed', 'true');
  });

  // La valeur remontée est l'état VOULU, pas l'état courant : l'appelant ne
  // doit pas avoir à l'inverser lui-même.
  it('asks for the opposite of the current state', async () => {
    const onToggle = vi.fn();
    const user = userEvent.setup();
    render(<ChapterBookmarkButton isBookmarked onToggle={onToggle} />);

    await user.click(screen.getByRole('button'));

    expect(onToggle).toHaveBeenCalledWith(false);
  });

  it('does nothing when disabled', async () => {
    const onToggle = vi.fn();
    const user = userEvent.setup();
    render(<ChapterBookmarkButton isBookmarked={false} onToggle={onToggle} disabled />);

    await user.click(screen.getByRole('button'));

    expect(onToggle).not.toHaveBeenCalled();
  });
});
