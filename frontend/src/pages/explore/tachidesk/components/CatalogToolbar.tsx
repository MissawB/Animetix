import React from 'react';
import { Search, Loader2 } from 'lucide-react';
import { isSearchButtonDisabled } from '../globalSearch/searchSubmitGuard';
import type { Source } from '../types';

interface CatalogToolbarProps {
  sources: Source[];
  selectedSource: string;
  searchQuery: string;
  loadingSources: boolean;
  loadingMangas: boolean;
  /** Nombre de feuilles actives dans la sélection appliquée (Task 9). */
  activeFilterCount: number;
  /** `true` quand `/filters/` est injoignable : le bouton se désactive au lieu
   *  d'ouvrir une modale sur un arbre qu'on sait déjà absent. */
  filtersUnavailable: boolean;
  /** Recherche multi-source (une extension par extension distincte) plutôt
   *  que sur la seule source sélectionnée. */
  globalSearch: boolean;
  onSourceChange: (value: string) => void;
  onSearchQueryChange: (value: string) => void;
  onSubmit: (e?: React.FormEvent) => void;
  onOpenFilters: () => void;
  onToggleGlobalSearch: (next: boolean) => void;
}

const LABEL = 'text-[10px] font-black uppercase tracking-[0.2em] text-[#8F94A5]';
const FIELD =
  'w-full rounded-xl border border-[#F4F1E8]/15 bg-[#0B0C10] px-4 py-3 text-sm font-medium text-[#F4F1E8] outline-none transition-colors placeholder:text-[#8F94A5]/60 focus:border-[#FDB913]';

const CatalogToolbarComponent: React.FC<CatalogToolbarProps> = ({
  sources,
  selectedSource,
  searchQuery,
  loadingSources,
  loadingMangas,
  activeFilterCount,
  filtersUnavailable,
  globalSearch,
  onSourceChange,
  onSearchQueryChange,
  onSubmit,
  onOpenFilters,
  onToggleGlobalSearch,
}) => {
  return (
    <div className="flex flex-col items-stretch gap-4 rounded-2xl border border-[#F4F1E8]/10 bg-[#0F1016] p-6 md:flex-row md:items-end">
      <div className="flex w-full flex-col gap-1.5 md:w-1/3">
        <label htmlFor="tachidesk-source-select" className={LABEL}>
          Source Suwayomi
        </label>
        <select
          id="tachidesk-source-select"
          value={selectedSource}
          onChange={(e) => onSourceChange(e.target.value)}
          disabled={globalSearch}
          className={`${FIELD} disabled:cursor-not-allowed disabled:opacity-50`}
        >
          {sources.length === 0 && !loadingSources ? (
            <option value="">Aucune source installée</option>
          ) : (
            sources.map((src) => (
              <option key={src.id} value={src.id} className="bg-[#0F1016] text-[#F4F1E8]">
                {src.name} ({src.lang.toUpperCase()})
              </option>
            ))
          )}
        </select>
      </div>

      {/* Bascule mono-source / multi-source : le sélecteur ci-dessus et le
          bouton Filtres n'ont pas de sens une fois qu'on interroge toutes les
          extensions distinctes à la fois, donc ils se désactivent avec elle. */}
      <label className="flex shrink-0 items-center gap-2 text-[10px] font-black uppercase tracking-[0.2em] text-[#8F94A5]">
        <input
          type="checkbox"
          aria-label="Toutes les sources"
          checked={globalSearch}
          onChange={(e) => onToggleGlobalSearch(e.target.checked)}
          className="h-4 w-4 accent-[#E8442B]"
        />
        Toutes les sources
      </label>

      <form onSubmit={onSubmit} className="flex w-full flex-col gap-1.5 md:flex-1">
        <label htmlFor="tachidesk-search-input" className={LABEL}>
          Rechercher
        </label>
        <div className="relative">
          <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8F94A5]/60" />
          <input
            id="tachidesk-search-input"
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchQueryChange(e.target.value)}
            aria-label="Rechercher un manga"
            placeholder="Rechercher un manga (ex : Solo Leveling)…"
            className={`${FIELD} pl-11`}
          />
        </div>
      </form>

      <button
        type="button"
        onClick={() => onSubmit()}
        // Le bouton et la soumission clavier partagent la règle MULTI-source
        // (voir `searchSubmitGuard`) mais pas la règle mono-source : le
        // bouton reste gardé par `loadingMangas` (spinner honnête), la
        // soumission clavier ne l'est plus depuis la régression corrigée ici.
        disabled={isSearchButtonDisabled({
          globalSearch,
          loadingSources,
          sourceCount: sources.length,
          loadingMangas,
        })}
        className="inline-flex w-full items-center justify-center gap-2 rounded-xl border-none bg-[#E8442B] px-8 py-3 font-manga text-base font-black uppercase italic text-[#F4F1E8] transition-colors hover:bg-[#c93a24] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FDB913] disabled:cursor-not-allowed disabled:opacity-50 md:w-auto"
      >
        {/* Le spinner ne parle que du catalogue mono-source : l'afficher en
            multi-source annoncerait une recherche en cours pendant que la zone
            de résultats, elle, invite encore à en lancer une. */}
        {!globalSearch && loadingMangas ? <Loader2 className="h-5 w-5 animate-spin" /> : 'Scanner'}
      </button>

      <button
        type="button"
        onClick={onOpenFilters}
        disabled={filtersUnavailable || globalSearch}
        title={filtersUnavailable ? 'Source injoignable : filtres indisponibles' : undefined}
        className="rounded-xl border border-[#F4F1E8]/15 px-4 py-3 text-xs font-black uppercase tracking-wider text-[#8F94A5] transition-colors hover:border-[#FDB913] hover:text-[#F4F1E8] disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:border-[#F4F1E8]/15 disabled:hover:text-[#8F94A5]"
      >
        {activeFilterCount > 0 ? `Filtres (${activeFilterCount})` : 'Filtres'}
      </button>
    </div>
  );
};

export const CatalogToolbar = React.memo(CatalogToolbarComponent);
