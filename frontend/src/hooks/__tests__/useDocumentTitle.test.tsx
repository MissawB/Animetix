import { renderHook } from '@testing-library/react';
import { describe, it, expect, beforeEach } from 'vitest';
import { useDocumentTitle } from '../useDocumentTitle';

describe('useDocumentTitle', () => {
  beforeEach(() => {
    document.title = 'Explorateur — Animetix';
  });

  it('pose le titre de l onglet', () => {
    renderHook(() => useDocumentTitle('Berserk — Chapitre 12 — Animetix'));
    expect(document.title).toBe('Berserk — Chapitre 12 — Animetix');
  });

  it('restaure le titre précédent au démontage', () => {
    // Sans restauration, quitter le lecteur laisserait « Berserk — Chapitre 12 »
    // sur l'explorateur : le titre serveur de la page suivante n'est jamais
    // rejoué en navigation client.
    const { unmount } = renderHook(() => useDocumentTitle('Berserk — Chapitre 12 — Animetix'));
    unmount();
    expect(document.title).toBe('Explorateur — Animetix');
  });

  it('laisse le titre en place tant que le titre demandé est null', () => {
    // Données pas encore chargées : mieux vaut le titre serveur (déjà juste au
    // chargement direct) qu'un « Chargement… » qui clignote dans l'onglet.
    renderHook(() => useDocumentTitle(null));
    expect(document.title).toBe('Explorateur — Animetix');
  });

  it('suit les changements de titre sans empiler les restaurations', () => {
    const { rerender, unmount } = renderHook(({ title }) => useDocumentTitle(title), {
      initialProps: { title: 'Berserk — Chapitre 12 — Animetix' },
    });
    rerender({ title: 'Berserk — Chapitre 13 — Animetix' });
    expect(document.title).toBe('Berserk — Chapitre 13 — Animetix');
    unmount();
    // Le titre d'AVANT le lecteur, pas celui du chapitre 12.
    expect(document.title).toBe('Explorateur — Animetix');
  });
});
