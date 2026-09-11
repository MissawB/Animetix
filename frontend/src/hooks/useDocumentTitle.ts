import { useEffect } from 'react';

/**
 * Pose le titre de l'onglet, et restaure le précédent au démontage.
 *
 * Premier point de l'app à toucher `document.title`. Le `<title>` est rendu
 * par le serveur selon la route (backend/api/animetix/seo), ce qui suffit au
 * chargement direct, au partage et aux robots — mais pas à la navigation
 * client, où l'onglet garde le titre de la première page servie. Mesuré le
 * 2026-09-11 : explorateur → manga → chapitre, l'onglet disait encore
 * « Explorateur ».
 *
 * `null` laisse le titre en place : tant que les données ne sont pas là, le
 * titre serveur (déjà juste au chargement direct) vaut mieux qu'un
 * « Chargement… » qui clignote dans l'onglet.
 */
export function useDocumentTitle(title: string | null): void {
  useEffect(() => {
    if (!title) return undefined;
    const previous = document.title;
    document.title = title;
    return () => {
      document.title = previous;
    };
  }, [title]);
}
