import React from 'react';
import { render, screen } from '@testing-library/react';
import { fireEvent } from '@testing-library/dom';
import { describe, it, expect } from 'vitest';
import { ExtensionIcon } from '../ExtensionIcon';

const img = (c: HTMLElement) => c.querySelector('img');

describe('ExtensionIcon', () => {
  it('sert le logo depuis NOTRE cache, jamais depuis Suwayomi', () => {
    // Le chemin d'icônes de Suwayomi réveillerait la VM à chaque fiche.
    const { container } = render(
      <ExtensionIcon pkg="eu.kanade.tachiyomi.extension.fr.animesama" name="AnimeSama" />,
    );

    expect(img(container)).toHaveAttribute(
      'src',
      '/api/v1/manga/extensions/eu.kanade.tachiyomi.extension.fr.animesama/icon/',
    );
  });

  it('dégrade en initiales quand le logo manque', () => {
    // Une extension découverte avant la mise en cache n'a pas d'icône : mieux
    // vaut deux lettres qu'une image cassée.
    const { container } = render(<ExtensionIcon pkg="pkg.absent" name="Scan Reader" />);

    fireEvent.error(img(container) as HTMLElement);

    expect(screen.getByText('SR')).toBeInTheDocument();
    expect(img(container)).toBeNull();
  });

  it('re-tente pour une AUTRE extension après un échec', () => {
    // React recycle les lignes d'une liste : sans remise à zéro, l'échec de la
    // précédente masquerait le logo de la suivante.
    const { container, rerender } = render(<ExtensionIcon pkg="pkg.absent" name="Scan Reader" />);
    fireEvent.error(img(container) as HTMLElement);
    expect(img(container)).toBeNull();

    rerender(<ExtensionIcon pkg="pkg.present" name="MangaDex" />);

    expect(img(container)).toHaveAttribute('src', '/api/v1/manga/extensions/pkg.present/icon/');
  });

  it('rend des initiales lisibles pour un nom composé', () => {
    const { container } = render(<ExtensionIcon pkg="" name="Mangas-Origines.fr" />);

    expect(img(container)).toBeNull();
    expect(screen.getByText('MO')).toBeInTheDocument();
  });

  it("n'annonce rien aux lecteurs d'écran : le nom de la source est à côté", () => {
    const { container } = render(<ExtensionIcon pkg="pkg.md" name="MangaDex" />);

    expect(img(container)).toHaveAttribute('aria-hidden', 'true');
    expect(img(container)).toHaveAttribute('alt', '');
  });
});
