import React from 'react';
import { MangaGrid } from '../components/MangaGrid';
import type { GlobalSearchSection } from './useGlobalSearch';
import type { Manga } from '../types';

export interface GlobalSearchResultsProps {
  sections: GlobalSearchSection[];
  /** La source de la SECTION accompagne le manga : sans elle, l'aval
   *  reconstruirait l'identité depuis la source du sélecteur, qui n'a aucune
   *  raison d'être celle de la carte cliquée. */
  onSelectManga: (manga: Manga, sourceId: string) => void;
  getProxiedImageUrl: (url: string) => string;
  /** Repasse en mono-source sur cette source, requête conservée. */
  onSeeAll: (sourceId: string) => void;
}

const TITLE = 'font-manga text-sm font-black uppercase italic text-surface-text';

export const GlobalSearchResults: React.FC<GlobalSearchResultsProps> = ({
  sections,
  onSelectManga,
  getProxiedImageUrl,
  onSeeAll,
}) => {
  // Avant le premier lancement (case cochée mais rien encore cherché), ou tant
  // que les sources ne sont pas chargées (voir CatalogToolbar, qui bloque
  // « Scanner » dans ce cas), l'éventail est vide : sans cette invite, la zone
  // resterait blanche et sans la moindre issue pour l'utilisateur.
  if (sections.length === 0) {
    return (
      <p className="text-sm text-surface-muted">
        Lance une recherche pour interroger toutes les sources installées.
      </p>
    );
  }

  // Un message unique vaut mieux que N sections vides : l'utilisateur veut
  // savoir « rien nulle part », pas relire trois fois « rien ici ».
  const allEmpty = sections.every((s) => s.status === 'done' && s.mangas.length === 0);

  if (allEmpty) {
    return <p className="text-sm text-surface-muted">Aucun résultat dans aucune des sources.</p>;
  }

  return (
    <div className="space-y-8">
      {sections.map((section) => (
        <section key={section.source.id} className="space-y-3">
          <div className="flex items-center justify-between gap-4">
            <h3 className={TITLE}>
              {section.source.name}
              {section.status === 'done' && (
                <span className="ml-2 text-surface-muted">({section.mangas.length})</span>
              )}
            </h3>
            {section.status === 'done' && section.mangas.length > 0 && (
              <button
                type="button"
                onClick={() => onSeeAll(section.source.id)}
                className="rounded-xl border border-surface-text/15 px-3 py-1.5 text-[10px] font-black uppercase tracking-[0.2em] text-surface-muted transition-colors hover:border-warning-ink hover:text-surface-text"
              >
                Tout voir dans {section.source.name}
              </button>
            )}
          </div>

          {section.status === 'error' ? (
            <p className="text-sm text-accent-ink">{section.error}</p>
          ) : section.status === 'done' && section.mangas.length === 0 ? (
            <p className="text-xs italic text-surface-muted/70">Aucun résultat ici.</p>
          ) : (
            <MangaGrid
              mangas={section.mangas}
              selectedManga={null}
              loadingMangas={section.status === 'loading'}
              onSelectManga={(manga) => onSelectManga(manga, section.source.id)}
              getProxiedImageUrl={getProxiedImageUrl}
            />
          )}
        </section>
      ))}
    </div>
  );
};
