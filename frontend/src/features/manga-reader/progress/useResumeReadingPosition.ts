import { useEffect, useRef } from 'react';
import { useMangaProgress } from './useMangaProgress';

interface Options {
  mediaId: string | undefined;
  chapterId: string | undefined;
  isAuthenticated: boolean;
  isAuthLoading: boolean;
  readerPagesLength: number;
  setCurrentPageIndex: (index: number) => void;
}

/** Reprend la lecture à la page enregistrée pour ce chapitre — une seule
 *  fois par chapitre. La garde ne doit se consommer QUE lorsqu'on sait
 *  vraiment ce qu'il y a (ou pas) à reprendre : `byChapter` vient d'une
 *  requête React Query indépendante de celle qui charge les pages. Si les
 *  pages arrivent avant la réponse de /progress/ (Suwayomi répond avant
 *  Django), figer la garde sur un `byChapter` encore vide ferait échouer la
 *  reprise pour de bon — l'effet se relancerait bien quand la progression
 *  arrive, mais sortirait aussitôt au premier `if`. On distingue donc
 *  « pas encore chargé » (on attend, la garde reste ouverte) de « chargé,
 *  rien à reprendre » (on consomme la garde, sans reprise).
 *
 *  Renvoie `isResolved` : la question « où reprendre ? » est tranchée pour ce
 *  chapitre. Tant qu'elle ne l'est pas, `currentPageIndex` vaut 0 par défaut
 *  et ne reflète PAS la position réelle du lecteur — écrire cette valeur
 *  effacerait la progression. C'est la condition d'activation de
 *  `useReadingProgress`. */
export function useResumeReadingPosition({
  mediaId,
  chapterId,
  isAuthenticated,
  isAuthLoading,
  readerPagesLength,
  setCurrentPageIndex,
}: Options) {
  // `isFresh`, pas `isFetched` : le cache est persisté 24 h en IndexedDB, donc
  // `isFetched` est déjà vrai au premier rendu avec la position d'une session
  // précédente. Consommer la garde là-dessus rouvrait le lecteur page 1 (ou
  // pire, à une position périmée) alors que la vraie réponse arrivait 200 ms
  // plus tard — et l'effet ressortait aussitôt au premier `if`.
  const { byChapter, isFresh: progressFetched } = useMangaProgress(mediaId, isAuthenticated);
  const resumedRef = useRef<string | null>(null);

  // Derived at render time from the very conditions the effect below waits on,
  // rather than tracked in state: `resumedRef` is a ref (mutating it wouldn't
  // re-render, so a consumer would never learn the answer landed) and setting
  // state inside the effect would just add a cascading render. Turns back to
  // false on its own when a chapter change empties the reader.
  const isResolved =
    readerPagesLength > 0 && !isAuthLoading && (!isAuthenticated || progressFetched);

  // Remonté au rendu — et non plus calculé dans l'effet — parce que l'écriture
  // en a besoin : c'est la position que le serveur détient déjà, donc celle
  // qu'il est inutile de lui renvoyer. Référence stable tant que la réponse
  // de /progress/ ne change pas (`byChapter` est mémoïsé sur `query.data`).
  const savedPosition = chapterId ? byChapter.get(Number(chapterId)) : undefined;

  useEffect(() => {
    const key = `${mediaId}:${chapterId}`;
    if (resumedRef.current === key || readerPagesLength === 0) return;
    // Auth is a transient state, not a settled fact: authStore starts every
    // app load as { isAuthenticated: false, isLoading: true } and Firebase
    // (onAuthStateChanged / getRedirectResult) resolves asynchronously, never
    // in the same tick. A deep-link render can see isAuthenticated===false
    // purely because auth hasn't been checked yet — treating that as "known
    // anonymous, nothing to resume" would burn the guard before the real
    // (logged-in) progress data ever gets a chance to load.
    if (isAuthLoading) return;
    // Anonymous visitors never run the /progress/ query (see useMangaProgress),
    // so it would never "settle" — nothing to wait for in that case.
    if (isAuthenticated && !progressFetched) return;

    resumedRef.current = key;
    if (savedPosition && !savedPosition.is_read && savedPosition.last_page_read > 0) {
      setCurrentPageIndex(Math.min(savedPosition.last_page_read, readerPagesLength - 1));
    }
  }, [
    mediaId,
    chapterId,
    savedPosition,
    readerPagesLength,
    setCurrentPageIndex,
    isAuthenticated,
    isAuthLoading,
    progressFetched,
  ]);

  return { isResolved, savedPosition };
}
