import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchMangaProgress, type ChapterProgress } from './progressService';

export const mangaProgressKey = (mediaId: string) => ['manga', mediaId, 'progress'];

/** Les compteurs de la bibliothèque (`read_count`, `total_chapters`,
 *  `has_started`) sont servis par la liste des favoris, pas par /progress/ :
 *  toute écriture de progression doit invalider les deux clés. */
export const mangaFavoritesKey = ['manga-favorites'];

/** Clé de l'appartenance d'UNE œuvre à la bibliothèque (le signet de la fiche
 *  œuvre). À ne pas confondre avec `mangaFavoritesKey` ci-dessus, qui porte la
 *  LISTE : les deux préfixes sont volontairement distincts (`manga-favorite` au
 *  singulier), donc invalider l'un n'atteint pas l'autre.
 *
 *  Nommée ici parce qu'elle était recopiée littéralement à trois endroits —
 *  dont le sélecteur de catégories, qui doit l'invalider pour que le signet ne
 *  reste pas sur « absente » après une affectation. Un renommage du littéral
 *  aurait cassé cette invalidation en silence. */
export const mangaFavoriteKey = (mediaId: string) => ['manga-favorite', mediaId];

/** `enabled` porte l'état de connexion : un visiteur anonyme n'émet aucun appel. */
export function useMangaProgress(mediaId: string | undefined, enabled: boolean) {
  // Instant du montage, figé pour la durée de vie du composant. `useState`
  // avec initialiseur paresseux plutôt qu'un `useRef` : `isFresh` se calcule
  // au rendu, et lire `ref.current` au rendu est interdit (react-hooks/refs).
  const [mountedAt] = useState(() => Date.now());

  const query = useQuery({
    queryKey: mangaProgressKey(mediaId ?? ''),
    queryFn: () => {
      // Guard: if mediaId is absent, return empty progress without network call
      // (protects explicit refetch() calls even when enabled is true)
      if (!mediaId) return null;
      return fetchMangaProgress(mediaId);
    },
    enabled: Boolean(mediaId) && enabled,
    // Ces deux options ne sont PAS redondantes avec les `defaultOptions` du
    // QueryClient : elles y sont répétées parce que la correction de la
    // reprise en dépend, et qu'un défaut global reste modifiable ailleurs.
    // Le cache de l'app est persisté 24 h en IndexedDB (utils/queryClient) ;
    // la progression, elle, est réécrite en continu par le lecteur : servir
    // la copie persistée sans la revalider rouvrait le lecteur à la position
    // d'une session précédente.
    staleTime: 0,
    refetchOnMount: 'always',
    // Corollaire du `staleTime: 0` ci-dessus : la donnée étant périmée en
    // permanence, le `refetchOnWindowFocus` actif par défaut relançait un GET
    // /progress/ à chaque retour sur l'onglet, sur les trois écrans qui
    // consomment cette requête. La fraîcheur voulue est celle du montage, pas
    // celle du focus — et toute écriture invalide déjà explicitement la clé.
    refetchOnWindowFocus: false,
  });

  const byChapter = useMemo(() => {
    const map = new Map<number, ChapterProgress>();
    query.data?.chapters?.forEach((chapter) => map.set(chapter.number, chapter));
    return map;
  }, [query.data]);

  // « Le serveur a répondu depuis que ce composant est monté ».
  //
  // `isFetched` ne répond PAS à cette question : il est déjà vrai au premier
  // rendu quand la donnée vient de la restauration IndexedDB (l'état persisté
  // embarque son `dataUpdateCount`). `isFetchedAfterMount` non plus : la
  // restauration de `persistQueryClient` est asynchrone et incrémente ce même
  // compteur APRÈS la création de l'observateur, ce qui le fait passer à vrai
  // sans le moindre appel réseau. On date donc la donnée : seule une réponse
  // horodatée après le montage fait autorité.
  //
  // `errorUpdatedAt` compte aussi : un /progress/ en échec est une réponse
  // (il n'y a plus rien à attendre), sinon la reprise resterait suspendue et
  // le lecteur n'écrirait plus jamais.
  //
  // Hors ligne, enfin, il n'y aura jamais NI réponse NI erreur : React Query
  // tourne en `networkMode: 'online'` par défaut, donc la requête part en
  // `fetchStatus: 'paused'` et n'émet rien tant que la connexion n'est pas
  // revenue. Sans ce troisième terme, `isFresh` restait faux pour toujours —
  // un chapitre pourtant téléchargé ne reprenait plus à la bonne page et
  // n'enregistrait plus rien, puisque l'écriture est conditionnée à la même
  // résolution. En pause, la copie persistée EST la meilleure vérité
  // disponible : c'est une réponse, pas une attente.
  const isFresh =
    query.dataUpdatedAt >= mountedAt ||
    query.errorUpdatedAt >= mountedAt ||
    query.fetchStatus === 'paused';

  return { ...query, byChapter, isFresh };
}
