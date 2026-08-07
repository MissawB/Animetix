import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { TranslateMode } from './TranslateMode';
import { translatePage, TranslationUnavailableError } from '../../translate/translatePage';
import { useReaderStore } from '../../stores/useReaderStore';

vi.mock('../../translate/translatePage', async () => {
  const actual = await vi.importActual<typeof import('../../translate/translatePage')>(
    '../../translate/translatePage',
  );
  return { ...actual, translatePage: vi.fn() };
});

beforeEach(() => {
  vi.clearAllMocks();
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
});
