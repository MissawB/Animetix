import React from 'react';
import { useTranslation } from 'react-i18next';
import { Loader2 } from 'lucide-react';
import type { GlobalSearchSection } from '../../../pages/explore/tachidesk/globalSearch/useGlobalSearch';
import type { Manga } from '../../../pages/explore/tachidesk/types';

/** Un candidat choisi porte l'id de SA propre section, capturé au clic — pas
 *  l'id d'un quelconque sélecteur global. Voir `onPick` ci-dessous. */
export interface PickedCandidate {
  sourceId: string;
  manga: Manga;
}

interface MigrationCandidateListProps {
  sections: GlobalSearchSection[];
  picked: PickedCandidate | null;
  onPick: (picked: PickedCandidate) => void;
}

const isPicked = (picked: PickedCandidate | null, sourceId: string, manga: Manga): boolean =>
  picked !== null && picked.sourceId === sourceId && picked.manga.id === manga.id;

/** Sorti de `MigrationDialog` (voir sa note de tête) : l'éventail par source,
 *  extrait pour que le dialogue reste lisible. Mêmes règles que
 *  `GlobalSearchResults` (l'explorateur), dont il reprend le motif de
 *  fermeture : `section` est capturée par la closure du clic, jamais relue
 *  depuis un état global qui pourrait avoir changé entre-temps. */
export const MigrationCandidateList: React.FC<MigrationCandidateListProps> = ({
  sections,
  picked,
  onPick,
}) => {
  const { t } = useTranslation();

  // Vide AVANT toute réponse : soit les sources installées ne sont pas
  // encore connues, soit la recherche automatique sur le titre est encore en
  // vol. Un spinner, pas un message : ce n'est pas encore « rien trouvé ».
  if (sections.length === 0) {
    return (
      <div className="flex justify-center py-8">
        <Loader2 className="h-5 w-5 animate-spin text-white/40" />
      </div>
    );
  }

  // Un message unique vaut mieux que N sections vides — même raisonnement que
  // GlobalSearchResults, qui a le même défaut à éviter.
  const allEmpty =
    sections.length > 0 && sections.every((s) => s.status === 'done' && s.mangas.length === 0);

  if (allEmpty) {
    return (
      <p className="text-xs italic text-white/40">
        {t('library.migration_search_empty', 'Aucun candidat trouvé.')}
      </p>
    );
  }

  return (
    <div className="space-y-4">
      {sections.map((section) => (
        <div key={section.source.id}>
          <h3 className="mb-2 text-[10px] font-black uppercase tracking-wider text-white/40">
            {section.source.name}
          </h3>

          {section.status === 'error' ? (
            <p className="text-xs text-red-400">{section.error}</p>
          ) : section.status === 'done' && section.mangas.length === 0 ? null : (
            <div className="flex flex-wrap gap-2">
              {section.mangas.map((manga) => (
                <button
                  key={manga.id}
                  type="button"
                  // La source vient de LA section de CE bouton (fermeture sur
                  // `section`), jamais d'un id « source courante » lu à
                  // l'extérieur de cette boucle — c'est exactement le défaut
                  // qui, ailleurs, aurait enregistré une œuvre AnimeSama comme
                  // venant de MangaDex.
                  onClick={() => onPick({ sourceId: section.source.id, manga })}
                  className={`rounded-xl border px-3 py-2 text-left text-xs text-white/80 transition-colors ${
                    isPicked(picked, section.source.id, manga)
                      ? 'border-[#E8442B] bg-[#E8442B]/10 text-white'
                      : 'border-white/10 hover:border-[#FDB913]/50'
                  }`}
                >
                  {manga.title}
                </button>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
};
