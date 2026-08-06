import React from 'react';
import { Search, LayoutGrid, LayoutList, X, ArrowUpDown, Filter } from 'lucide-react';
import type { SortOption, ViewMode } from '../types';

interface CatalogControlsProps {
  search: string;
  sort: string;
  viewMode: ViewMode;
  showFilters: boolean;
  hasActiveFilters: boolean;
  sortOptions: SortOption[];
  onSearchChange: (value: string) => void;
  onClearSearch: () => void;
  onSortChange: (value: string) => void;
  onToggleFilters: () => void;
  onViewModeChange: (mode: ViewMode) => void;
  onClearFilters: () => void;
}

// ─── Controls Bar ────────────────────────────────────────────────────
const CatalogControls: React.FC<CatalogControlsProps> = ({
  search,
  sort,
  viewMode,
  showFilters,
  hasActiveFilters,
  sortOptions,
  onSearchChange,
  onClearSearch,
  onSortChange,
  onToggleFilters,
  onViewModeChange,
  onClearFilters,
}) => {
  return (
    <div className="sticky top-0 z-30 border-b border-surface-text/10 bg-surface-bg/90 backdrop-blur-xl">
      <div className="mx-auto max-w-7xl px-4 py-4 sm:px-6">
        <div className="flex flex-col md:flex-row gap-4 items-stretch md:items-center">
          {/* Search */}
          <div className="relative flex-1 max-w-lg">
            <Search className="absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-surface-muted" />
            <input
              id="catalog-search"
              aria-label="Rechercher un univers ou une cosmologie"
              type="text"
              value={search}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Rechercher un univers, une cosmologie..."
              className="w-full rounded-xl border border-surface-text/15 bg-surface-card py-3 pl-11 pr-10 text-sm font-medium text-surface-text outline-none transition-colors placeholder:text-surface-muted/60 focus:border-warning-ink"
            />
            {search && (
              <button
                onClick={onClearSearch}
                className="absolute right-3 top-1/2 -translate-y-1/2 cursor-pointer rounded-full border-none bg-transparent p-1 text-surface-muted transition-colors hover:text-surface-text"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>

          {/* Sort */}
          <div className="flex items-center gap-2">
            <ArrowUpDown className="h-3.5 w-3.5 shrink-0 text-surface-muted" />
            <select
              id="catalog-sort"
              value={sort}
              onChange={(e) => onSortChange(e.target.value)}
              className="cursor-pointer appearance-none rounded-xl border border-surface-text/15 bg-surface-card px-4 py-3 text-[10px] font-black uppercase tracking-widest text-surface-text outline-none transition-colors focus:border-warning-ink"
            >
              {sortOptions.map((opt) => (
                <option key={opt.value} value={opt.value} className="bg-surface-card">
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {/* Filter toggle (mobile) */}
          <button
            onClick={onToggleFilters}
            className={`md:hidden flex cursor-pointer items-center gap-2 rounded-xl border bg-surface-card px-4 py-3 text-[10px] font-black uppercase tracking-widest transition-colors ${
              showFilters
                ? 'border-warning-ink/60 text-warning-ink'
                : 'border-surface-text/15 text-surface-muted'
            }`}
          >
            <Filter className="h-3.5 w-3.5" /> Filtres
          </button>

          {/* View toggle */}
          <div className="flex shrink-0 overflow-hidden rounded-xl border border-surface-text/15 bg-surface-card">
            <button
              id="view-grid"
              onClick={() => onViewModeChange('grid')}
              className={`cursor-pointer border-none bg-transparent p-3 transition-colors ${
                viewMode === 'grid'
                  ? 'bg-[#FDB913]/15 text-warning-ink'
                  : 'text-surface-muted hover:text-surface-text'
              }`}
            >
              <LayoutGrid className="h-4 w-4" />
            </button>
            <button
              id="view-list"
              onClick={() => onViewModeChange('list')}
              className={`cursor-pointer border-none bg-transparent p-3 transition-colors ${
                viewMode === 'list'
                  ? 'bg-[#FDB913]/15 text-warning-ink'
                  : 'text-surface-muted hover:text-surface-text'
              }`}
            >
              <LayoutList className="h-4 w-4" />
            </button>
          </div>

          {/* Clear filters */}
          {hasActiveFilters && (
            <button
              onClick={onClearFilters}
              className="flex cursor-pointer items-center gap-1.5 rounded-lg border-none bg-transparent px-3 py-2 text-[9px] font-black uppercase tracking-widest text-accent-ink transition-colors hover:bg-shu/10"
            >
              <X className="h-3 w-3" /> Réinitialiser
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

export default React.memo(CatalogControls);
