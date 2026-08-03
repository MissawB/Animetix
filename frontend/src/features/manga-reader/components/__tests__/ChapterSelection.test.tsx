import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi } from 'vitest';
import { ChapterSelection, type SelectableChapter } from '../ChapterSelection';

const CHAPTERS: SelectableChapter[] = [1, 2, 3, 4, 5].map((n) => ({
  number: n,
  title: `Chapitre ${n}`,
}));

const renderList = (
  props: Partial<
    React.ComponentProps<typeof ChapterSelection> & { chapters?: SelectableChapter[] }
  > = {},
) => {
  const onConfirm = vi.fn();
  const chapters = props.chapters || CHAPTERS;
  render(
    <ChapterSelection chapters={chapters} onConfirm={onConfirm} {...props}>
      {({ isSelecting, isSelected, toggle }) => (
        <ul>
          {chapters.map((c: SelectableChapter) => (
            <li key={c.number}>
              {isSelecting && (
                <input
                  type="checkbox"
                  aria-label={`Sélectionner le chapitre ${c.number}`}
                  checked={isSelected(c.number)}
                  readOnly
                  onClick={(e) =>
                    toggle(c.number, (e.nativeEvent as MouseEvent).getModifierState('Shift'))
                  }
                />
              )}
              {c.title}
            </li>
          ))}
        </ul>
      )}
    </ChapterSelection>,
  );
  return onConfirm;
};

describe('ChapterSelection', () => {
  it('shows no checkbox until selection starts', () => {
    renderList();
    expect(screen.queryByRole('checkbox')).toBeNull();

    // Le mode sélection est explicite : la liste reste lisible par défaut.
    expect(screen.getByRole('button', { name: /Sélectionner/ })).toBeInTheDocument();
  });

  it('confirms exactly what was ticked', async () => {
    const onConfirm = renderList();
    await userEvent.click(screen.getByRole('button', { name: /Sélectionner/ }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 2' }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 4' }));

    await userEvent.click(screen.getByRole('button', { name: /Télécharger \(2\)/ }));
    expect(onConfirm).toHaveBeenCalledWith([2, 4]);
  });

  it('selects the whole range on a shift-click, bounds included', async () => {
    // Indispensable pour les 1 190 chapitres de One Piece : cocher un à un
    // n'est pas une option.
    // userEvent.setup() maintient une session unique — sinon chaque appel
    // (click, keyboard) ouvre sa propre session et l'état du modificateur est perdu.
    const user = userEvent.setup();
    const onConfirm = renderList();

    await user.click(screen.getByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 2' }));
    await user.keyboard('{Shift>}');
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 5' }));
    await user.keyboard('{/Shift}');

    await user.click(screen.getByRole('button', { name: /Télécharger \(4\)/ }));
    expect(onConfirm).toHaveBeenCalledWith([2, 3, 4, 5]);
  });

  it('selects only the unread chapters', async () => {
    const onConfirm = renderList({ isReadByNumber: (n) => n <= 3 });
    await userEvent.click(screen.getByRole('button', { name: /Sélectionner/ }));
    await userEvent.click(screen.getByRole('button', { name: /Non lus/ }));

    await userEvent.click(screen.getByRole('button', { name: /Télécharger \(2\)/ }));
    expect(onConfirm).toHaveBeenCalledWith([4, 5]);
  });

  it('offers no unread shortcut when read state is unknown', async () => {
    // Visiteur anonyme : `useMangaProgress` n'émet aucun appel sans session.
    // Proposer « Non lus » sélectionnerait tout en prétendant que rien n'est lu.
    renderList({ isReadByNumber: undefined });
    await userEvent.click(screen.getByRole('button', { name: /Sélectionner/ }));
    expect(screen.queryByRole('button', { name: /Non lus/ })).toBeNull();
    expect(screen.getByRole('button', { name: /Tous/ })).toBeInTheDocument();
  });

  it('leaves selection mode and clears the ticks on cancel', async () => {
    renderList();
    await userEvent.click(screen.getByRole('button', { name: /Sélectionner/ }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 2' }));
    await userEvent.click(screen.getByRole('button', { name: /Annuler/ }));

    expect(screen.queryByRole('checkbox')).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: /Sélectionner/ }));
    expect(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 2' })).not.toBeChecked();
  });

  it('keeps the confirm button out of reach while nothing is ticked', async () => {
    renderList();
    await userEvent.click(screen.getByRole('button', { name: /Sélectionner/ }));
    expect(screen.getByRole('button', { name: /Télécharger/ })).toBeDisabled();
  });

  it('follows the displayed order, not the numeric one', async () => {
    // Une liste triée décroissant doit sélectionner ce que l'utilisateur VOIT
    // entre ses deux clics.
    // userEvent.setup() maintient une session unique pour shift-click.
    const user = userEvent.setup();
    const descending: SelectableChapter[] = [5, 4, 3, 2, 1].map((n) => ({
      number: n,
      title: `Chapitre ${n}`,
    }));
    const onConfirm = renderList({ chapters: descending });

    await user.click(screen.getByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 5' }));
    await user.keyboard('{Shift>}');
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 3' }));
    await user.keyboard('{/Shift}');

    await user.click(screen.getByRole('button', { name: /Télécharger \(3\)/ }));
    // Ordre d'affichage : 5, 4, 3 — et c'est cet ordre qui est remonté.
    expect(onConfirm).toHaveBeenCalledWith([5, 4, 3]);
  });

  it('narrows a range when the user shift-clicks back toward the anchor', async () => {
    // Le geste doit être réversible : se raviser ne doit pas obliger à
    // décocher un par un — sur 1 190 chapitres ce serait rédhibitoire.
    const user = userEvent.setup();
    const onConfirm = renderList();

    await user.click(screen.getByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 2' }));
    await user.keyboard('{Shift>}');
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 5' }));
    // Trop large : on se ravise sans relâcher Maj.
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 3' }));
    await user.keyboard('{/Shift}');

    await user.click(screen.getByRole('button', { name: /Télécharger \(2\)/ }));
    expect(onConfirm).toHaveBeenCalledWith([2, 3]);
  });

  // Les deux points de montage existants ne passent pas cette prop : leur rendu
  // ne doit pas bouger d'un pixel.
  it('renders no secondary button when the prop is absent', async () => {
    renderList();
    await userEvent.click(screen.getByRole('button', { name: /Sélectionner/ }));

    expect(screen.queryByRole('button', { name: /serveur/i })).not.toBeInTheDocument();
  });

  it('gives the secondary action the same numbers as the primary one', async () => {
    const user = userEvent.setup();
    const onServer = vi.fn();
    renderList({ secondaryAction: { label: 'Sur le serveur', onConfirm: onServer } });

    await user.click(screen.getByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 1' }));
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 2' }));

    await user.click(screen.getByRole('button', { name: /Sur le serveur \(2\)/i }));
    expect(onServer).toHaveBeenCalledWith([1, 2]);
  });

  it('disables the secondary action and explains why', async () => {
    const user = userEvent.setup();
    const onServer = vi.fn();
    renderList({
      secondaryAction: {
        label: 'Sur le serveur',
        onConfirm: onServer,
        disabled: true,
        title: 'Suwayomi est injoignable',
      },
    });

    await user.click(screen.getByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 1' }));

    const button = screen.getByRole('button', { name: /Sur le serveur/i });
    expect(button).toBeDisabled();
    // Le motif doit être VISIBLE, pas seulement dans `title` : Chromium ne
    // déclenche pas le tooltip natif sur un contrôle désactivé, et un
    // `<button disabled>` n'est ni focusable ni annoncé par un lecteur
    // d'écran. Un test qui ne lisait que l'attribut restait vert sur une
    // interface où le message n'existait pas.
    expect(screen.getByRole('status')).toHaveTextContent('Suwayomi est injoignable');
    expect(button).toHaveAttribute('title', 'Suwayomi est injoignable');
    await user.click(button);
    expect(onServer).not.toHaveBeenCalled();
  });

  // Même piège que « follows the displayed order, not the numeric one », mais
  // pour l'action secondaire : cliquer d'abord au MILIEU de la plage (3) puis
  // l'étendre par maj-clic vers le haut (5) fait diverger l'ordre d'INSERTION
  // dans `selected` ([3, 5, 4]) de l'ordre d'AFFICHAGE ([5, 4, 3]). Si le
  // composant remontait `selected` au lieu de `ordered`, ce test rougirait.
  it('gives the secondary action the displayed order, not the click order', async () => {
    const user = userEvent.setup();
    const onServer = vi.fn();
    const descending: SelectableChapter[] = [5, 4, 3, 2, 1].map((n) => ({
      number: n,
      title: `Chapitre ${n}`,
    }));
    renderList({
      chapters: descending,
      secondaryAction: { label: 'Sur le serveur', onConfirm: onServer },
    });

    await user.click(screen.getByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 3' }));
    await user.keyboard('{Shift>}');
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 5' }));
    await user.keyboard('{/Shift}');

    await user.click(screen.getByRole('button', { name: /Sur le serveur \(3\)/i }));
    expect(onServer).toHaveBeenCalledWith([5, 4, 3]);
  });

  // Deuxième cause du disabled : sans `disabled` explicite, une sélection vide
  // doit quand même désactiver le bouton secondaire — sinon il resterait
  // cliquable dès le passage en mode sélection, avant tout clic.
  it('disables the secondary action when nothing is selected, even without an explicit disabled', async () => {
    renderList({ secondaryAction: { label: 'Sur le serveur', onConfirm: vi.fn() } });

    await userEvent.click(screen.getByRole('button', { name: /Sélectionner/ }));

    expect(screen.getByRole('button', { name: /Sur le serveur/i })).toBeDisabled();
    // ... mais SANS message : une sélection vide n'a pas de motif à expliquer,
    // le compteur « (0) » le dit déjà. Afficher un texte ici brouillerait le
    // seul cas où il compte.
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  // Sortir du mode sélection après l'action secondaire aussi : sinon la barre
  // reste ouverte sur une sélection déjà partie, et l'utilisateur la renvoie.
  it('leaves selection mode after the secondary action', async () => {
    const user = userEvent.setup();
    renderList({ secondaryAction: { label: 'Sur le serveur', onConfirm: vi.fn() } });

    await user.click(screen.getByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: 'Sélectionner le chapitre 1' }));
    await user.click(screen.getByRole('button', { name: /Sur le serveur/i }));

    expect(screen.getByRole('button', { name: /^Sélectionner$/i })).toBeInTheDocument();
  });
});
