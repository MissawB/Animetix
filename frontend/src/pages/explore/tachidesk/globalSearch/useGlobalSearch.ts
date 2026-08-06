import { useCallback, useRef, useState } from 'react';
import { apiClient } from '../../../../utils/apiClient';
import { suwayomiErrorMessage } from '../hooks/suwayomiErrorMessage';
import { groupSourcesByExtension } from './sourceGrouping';
import type { Manga, Source } from '../types';

export interface GlobalSearchSection {
  source: Source;
  status: 'loading' | 'done' | 'error';
  mangas: Manga[];
  error?: string;
}

/** Lance une recherche par extension distincte, en parallèle, sur l'endpoint de
 *  recherche mono-source existant.
 *
 *  L'éventail vit ici et non côté serveur pour trois raisons : chaque section
 *  s'affiche dès qu'elle arrive (MangaDex met ~3,4 s, les autres moins d'une
 *  seconde), une source en panne n'entraîne pas les autres, et aucun code de
 *  concurrence n'est à écrire ni à tester côté backend. */
export function useGlobalSearch(sources: Source[], appLang: string) {
  const [sections, setSections] = useState<GlobalSearchSection[]>([]);
  // Chaque recherche porte un numéro : les réponses d'une recherche abandonnée
  // arrivent parfois après celles de la suivante, et écraseraient ses résultats.
  const runId = useRef(0);

  const run = useCallback(
    (query: string) => {
      const representatives = groupSourcesByExtension(sources, appLang);
      const currentRun = ++runId.current;

      setSections(representatives.map((source) => ({ source, status: 'loading', mangas: [] })));

      representatives.forEach((source) => {
        apiClient(
          `/api/v1/explore/suwayomi/search/?source_id=${source.id}&q=${encodeURIComponent(query)}&page=1`,
          { skipToast: true },
        )
          .then((data: { mangas?: Manga[] }) => {
            if (runId.current !== currentRun) return;
            setSections((previous) =>
              previous.map((section) =>
                section.source.id === source.id
                  ? { ...section, status: 'done', mangas: data?.mangas ?? [] }
                  : section,
              ),
            );
          })
          .catch((err) => {
            if (runId.current !== currentRun) return;
            setSections((previous) =>
              previous.map((section) =>
                section.source.id === source.id
                  ? {
                      ...section,
                      status: 'error',
                      error: suwayomiErrorMessage(err, 'La recherche a échoué'),
                    }
                  : section,
              ),
            );
          });
      });
    },
    [sources, appLang],
  );

  // Oublie l'éventail précédent. Le numéro de recherche est incrémenté avec :
  // sans ça, les réponses encore en vol de la recherche abandonnée
  // repeupleraient les sections juste après les avoir vidées.
  const reset = useCallback(() => {
    runId.current += 1;
    setSections([]);
  }, []);

  return { sections, run, reset };
}
