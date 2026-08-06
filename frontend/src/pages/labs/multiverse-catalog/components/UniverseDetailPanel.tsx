import React from 'react';
import { Link } from 'react-router-dom';
import { Sparkles, Users, Network, Orbit, BookOpen, Download } from 'lucide-react';
import { Modal } from '../../../../components/ui/Modal';
import { Badge } from '../../../../components/ui/Badge';
import { Button } from '../../../../components/ui/Button';
import { getGenreAccent, getGenreColor } from '../genre';
import { GenreIcon } from './GenreIcon';
import type { Universe } from '../types';

// ─── Detail Panel ────────────────────────────────────────────────────
const UniverseDetailPanel: React.FC<{ universe: Universe; onClose: () => void }> = ({
  universe,
  onClose,
}) => {
  const accent = getGenreAccent(universe.genre);
  const colorClasses = getGenreColor(universe.genre);

  return (
    <Modal
      isOpen={true}
      onClose={onClose}
      size="lg"
      showCloseButton={true}
      contentClassName={`bg-surface-card border ${colorClasses.split(' ').pop()} rounded-3xl shadow-2xl custom-scrollbar`}
    >
      {/* Header */}
      <div
        className={`p-10 -mx-6 -mt-6 bg-gradient-to-br ${colorClasses} relative overflow-hidden`}
      >
        <div className="absolute -top-10 -right-10 opacity-10">
          <GenreIcon genre={universe.genre} className="w-40 h-40" />
        </div>

        <div className="flex items-center gap-2 mb-4">
          <Badge
            variant="primary"
            className={`${accent} bg-black/30 border-surface-text/10 text-[9px]`}
          >
            {universe.genre}
          </Badge>
          <div className="flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-500/10 border border-emerald-500/20">
            <Sparkles className="w-2.5 h-2.5 text-emerald-400" />
            <span className="text-[8px] font-black text-emerald-400 uppercase">Généré par IA</span>
          </div>
        </div>

        <h2 className="text-4xl font-black italic manga-font uppercase tracking-tight text-surface-text leading-none relative z-10">
          {universe.name}
        </h2>
      </div>

      {/* Body */}
      <div className="p-4 pt-8 space-y-8">
        {/* Description */}
        {universe.description && (
          <section>
            <h3 className="text-[10px] font-black uppercase tracking-[0.2em] opacity-30 mb-3 flex items-center gap-2">
              <BookOpen className="w-3.5 h-3.5" /> Synopsis
            </h3>
            <p className="text-sm font-bold leading-relaxed text-surface-muted italic">
              {universe.description}
            </p>
          </section>
        )}

        {/* Cosmology */}
        {universe.cosmology && (
          <section>
            <h3 className="text-[10px] font-black uppercase tracking-[0.2em] opacity-30 mb-3 flex items-center gap-2">
              <Orbit className="w-3.5 h-3.5" /> Cosmologie
            </h3>
            <div className="p-6 rounded-2xl bg-white/[0.03] border border-surface-text/5">
              <p className="text-sm font-bold leading-relaxed text-surface-muted">
                {universe.cosmology}
              </p>
            </div>
          </section>
        )}

        {/* Characters */}
        {universe.characters.length > 0 && (
          <section>
            <h3 className="text-[10px] font-black uppercase tracking-[0.2em] opacity-30 mb-4 flex items-center gap-2">
              <Users className="w-3.5 h-3.5" /> Entités du Nexus ({universe.character_count})
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {universe.characters.map((c, i) => (
                <div
                  key={i}
                  className="flex items-center gap-4 p-4 rounded-xl bg-white/[0.03] border border-surface-text/5 hover:bg-white/[0.05] transition-colors"
                >
                  <div
                    className={`w-10 h-10 rounded-full bg-surface-text/10 border border-surface-text/20 flex items-center justify-center text-sm font-black ${accent}`}
                  >
                    {c.name.charAt(0)}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-xs font-black uppercase text-surface-text/80 truncate">
                      {c.name}
                    </p>
                    <p className="text-[9px] font-bold opacity-30 truncate">{c.role}</p>
                  </div>
                  {c.power_level > 0 && (
                    <div className="shrink-0 text-right">
                      <p className="text-[8px] font-black uppercase opacity-20">PWR</p>
                      <p className={`text-sm font-black italic ${accent}`}>
                        {c.power_level.toLocaleString()}
                      </p>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>
        )}

        {/* CTA */}
        <div className="pt-6 border-t border-surface-text/5 flex gap-4">
          <Link to="/lab/multiverse/" className="flex-1">
            <Button className="w-full bg-cyan-600 hover:bg-cyan-500 text-white py-4 rounded-xl font-black italic uppercase shadow-lg shadow-cyan-900/20">
              <Network className="w-4 h-4 mr-2" /> Explorer dans le Nexus
            </Button>
          </Link>
          <Button
            onClick={() => {
              window.open(
                `/api/v1/multiverse/${encodeURIComponent(universe.name)}/export-pdf/`,
                '_blank',
              );
            }}
            className="bg-surface-text/5 hover:bg-surface-text/10 text-surface-text border border-surface-text/10 py-4 px-6 rounded-xl font-black italic uppercase shrink-0 flex items-center justify-center"
          >
            <Download className="w-4 h-4 mr-2" /> Exporter PDF
          </Button>
        </div>
      </div>
    </Modal>
  );
};

export default React.memo(UniverseDetailPanel);
