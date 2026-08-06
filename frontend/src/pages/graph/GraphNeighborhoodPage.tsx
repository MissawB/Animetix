import React from 'react';
import { useSearchParams } from 'react-router-dom';
import { GraphExplorer } from '../../features/graph/GraphExplorer';
import { SearchBar } from '../../components/SearchBar';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import type { SearchItem } from '../../types';
import { ArrowLeft, Info, Share2, Download } from 'lucide-react';

const GraphNeighborhoodPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const id = searchParams.get('id');
  const type = searchParams.get('type');

  const handleSelect = (item: SearchItem) => {
    if (item.id && item.type) {
      setSearchParams({ id: String(item.id), type: String(item.type) });
    }
  };

  return (
    <AnimatedPage>
      <div className="flex h-[calc(100vh-80px)] w-full flex-col bg-surface-bg text-surface-text">
        {!id || !type ? (
          <div className="relative flex flex-grow flex-col items-center justify-center overflow-hidden p-8">
            {/* Trame de fond */}
            <div
              className="explore-halftone pointer-events-none absolute inset-x-0 top-16 h-56"
              aria-hidden
            />

            <div className="relative z-10 text-center">
              <div className="mb-4 flex items-center justify-center gap-3">
                <span className="explore-stamp -rotate-2" aria-hidden>
                  隣
                </span>
                <span className="text-[10px] font-black uppercase italic tracking-[0.3em] text-accent-ink">
                  Visualiseur neuronal
                </span>
              </div>
              <h1 className="font-manga mb-6 text-5xl font-black uppercase italic leading-none tracking-tighter text-surface-text md:text-7xl">
                VOISINAGE <span className="text-accent-ink">PROFOND</span>
              </h1>
              <p className="mx-auto mb-12 max-w-xl text-sm font-medium leading-relaxed text-surface-muted">
                Explorez librement les relations complexes, les influences cachées et les connexions
                sémantiques profondes au sein du Knowledge Graph.
              </p>
              <div className="relative z-20 mx-auto w-full max-w-2xl">
                <SearchBar
                  onSelect={handleSelect}
                  placeholder="Sélectionnez un point d'origine..."
                />
              </div>
            </div>
          </div>
        ) : (
          <div className="flex h-full flex-col">
            {/* Panneau de contrôle */}
            <div className="z-10 flex items-center justify-between border-b border-surface-text/10 bg-surface-card p-4">
              <div className="flex items-center gap-6">
                <button
                  onClick={() => setSearchParams({})}
                  className="group rounded-full p-2 transition-colors hover:bg-surface-text/5"
                >
                  <ArrowLeft className="h-5 w-5 text-surface-muted group-hover:text-surface-text" />
                </button>
                <div className="hidden h-8 w-px bg-surface-text/10 md:block" />
                <div className="flex flex-col">
                  <span className="mb-1 text-[9px] font-black uppercase leading-none tracking-widest text-warning-ink">
                    Origine : {type}
                  </span>
                  <span className="max-w-[200px] truncate text-sm font-bold leading-none">
                    {id}
                  </span>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <div className="hidden items-center gap-2 rounded-xl border border-surface-text/10 px-4 py-2 lg:flex">
                  <Info className="h-4 w-4 text-warning-ink" />
                  <span className="text-[10px] font-bold uppercase tracking-wider text-surface-muted">
                    Exploration neuronale illimitée
                  </span>
                </div>
                <button className="rounded-xl p-2 text-surface-muted transition-colors hover:bg-surface-text/5 hover:text-surface-text">
                  <Share2 className="h-4 w-4" />
                </button>
                <button className="rounded-xl p-2 text-surface-muted transition-colors hover:bg-surface-text/5 hover:text-surface-text">
                  <Download className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Vue principale du graphe */}
            <div className="relative z-0 flex-grow">
              <GraphExplorer initialId={id} initialType={type} />
            </div>
          </div>
        )}
      </div>
    </AnimatedPage>
  );
};

export default GraphNeighborhoodPage;
