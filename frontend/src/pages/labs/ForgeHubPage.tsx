import React, { useState, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { motion } from 'framer-motion';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { RelicItem } from '../../features/labs/components/RelicItem';
import { LabListOverlay } from '../../features/labs/components/LabListOverlay';
import { Book, Frame, Headphones, FlaskConical as Flask } from 'lucide-react';
import { creativeLabs, type ForgeCategory } from './labHubData';
import {
  useLabsAvailability,
  isLabUnavailable,
} from '../../features/labs/hooks/useLabsAvailability';

interface ForgeLab {
  id: string;
  title: string;
  url: string;
  desc: string;
  glyph: string;
}

const CATEGORY_IDS: ForgeCategory[] = ['narrative', 'visual', 'audio', 'experimental'];

/** Destinations qui ne sont pas des labs du catalogue (jeux, autres hubs) et que
 *  les Creative Labs exposent en plus de `creativeLabs`. */
const extraLabs: Partial<Record<ForgeCategory, ForgeLab[]>> = {
  narrative: [
    {
      id: 'forge',
      title: 'Forge de Réalité',
      url: '/forge/',
      desc: 'Fusionnez univers et scénarios.',
      glyph: '鍛',
    },
    {
      id: 'vsbattle',
      title: 'Arena Ultimatum',
      url: '/game/vsbattle/',
      desc: "Duels trans-dimensionnels arbitrés par l'IA.",
      glyph: '闘',
    },
  ],
  experimental: [
    {
      id: 'singularity',
      title: 'Research Labs',
      url: '/lab/',
      desc: 'Accès aux modules de recherche Omega.',
      glyph: '特異',
    },
    {
      id: 'cognition',
      title: 'Insight Labs',
      url: '/lab/cognition-hub/',
      desc: 'Introspection cognitive et espaces latents.',
      glyph: '知',
    },
  ],
};

// Les rayons dérivent de `creativeLabs` : ajouter un lab créatif au catalogue
// suffit à le rendre accessible ici, le hub ne peut plus en oublier un.
const categoryLabs: Record<string, ForgeLab[]> = Object.fromEntries(
  CATEGORY_IDS.map((category) => [
    category,
    [
      ...creativeLabs
        .filter((lab) => lab.category === category)
        .map(({ id, title, url, desc, glyph }) => ({ id, title, url, desc, glyph })),
      ...(extraLabs[category] ?? []),
    ],
  ]),
);

const ForgeHubPage: React.FC = () => {
  const { t } = useTranslation();
  const { data: availability } = useLabsAvailability();
  const [selectedCategory, setSelectedCategory] = useState<string | null>(null);

  const categories = [
    {
      id: 'narrative',
      icon: Book,
      color: 'text-amber-500',
      glow: 'bg-amber-500',
      glyph: '物語',
      hex: '#F59E0B',
    },
    {
      id: 'visual',
      icon: Frame,
      color: 'text-blue-500',
      glow: 'bg-blue-500',
      glyph: '絵',
      hex: '#3B82F6',
    },
    {
      id: 'audio',
      icon: Headphones,
      color: 'text-emerald-500',
      glow: 'bg-emerald-500',
      glyph: '音',
      hex: '#10B981',
    },
    {
      id: 'experimental',
      icon: Flask,
      color: 'text-red-600',
      glow: 'bg-red-600',
      glyph: '実験',
      hex: '#DC2626',
    },
  ];

  const particleConfig = useMemo(
    () =>
      [...Array(20)].map((_, i) => ({
        left: (i * 7) % 100,
        top: (i * 13) % 100,
        duration: 10 + (i % 10),
        delay: i * 0.5,
      })),
    [],
  );

  const translatedCategoryLabs = useMemo(() => {
    if (!selectedCategory) return [];
    const labs = categoryLabs[selectedCategory] || [];
    return labs.map((lab) => ({
      ...lab,
      title: t(`forge_hub.labs.${lab.id}.title`, lab.title),
      desc: t(`forge_hub.labs.${lab.id}.desc`, lab.desc),
      unavailable: isLabUnavailable(availability, lab.id),
      unavailableReason: availability?.[lab.id]?.reason ?? null,
    }));
  }, [selectedCategory, t, availability]);

  return (
    <AnimatedPage>
      <div className="min-h-screen flex flex-col items-center justify-center px-6 py-20 relative overflow-hidden bg-surface-bg">
        {/* Particles */}
        <div className="fixed inset-0 pointer-events-none z-0">
          {particleConfig.map((p, i) => (
            <div
              key={i}
              className="absolute w-1 h-1 bg-surface-card rounded-full particle"
              style={{
                left: `${p.left}%`,
                top: `${p.top}%`,
                animationDuration: `${p.duration}s`,
                animationDelay: `${p.delay}s`,
              }}
            />
          ))}
        </div>
        {/* Ambient Glows */}
        <div className="fixed inset-0 pointer-events-none z-0 opacity-10">
          <div className="absolute top-1/4 left-1/4 w-[500px] h-[500px] bg-red-600/20 blur-[150px] rounded-full" />
          <div className="absolute bottom-1/4 right-1/4 w-[500px] h-[500px] bg-blue-600/20 blur-[150px] rounded-full" />
        </div>

        <header className="text-center mb-24 z-10">
          <h1 className="text-7xl font-black italic manga-font uppercase tracking-tighter text-surface-text">
            {t('forge_hub.title').split(' ')[0]}{' '}
            <span className="text-red-600 drop-shadow-[0_0_15px_rgba(220,38,38,0.5)]">
              {t('forge_hub.title').split(' ').slice(1).join(' ')}
            </span>
          </h1>
        </header>

        <div className="flex flex-wrap gap-12 justify-center items-center z-10 max-w-7xl">
          {categories.map((cat) => (
            <motion.div
              key={cat.id}
              animate={{ y: [0, -10, 0] }}
              transition={{ repeat: Infinity, duration: 4, ease: 'easeInOut' }}
            >
              <RelicItem
                id={cat.id}
                title={t(`forge_hub.categories.${cat.id}.title`)}
                sub={t(`forge_hub.categories.${cat.id}.sub`)}
                desc={t(`forge_hub.categories.${cat.id}.desc`)}
                color={cat.color}
                glowColor={cat.glow}
                glyph={cat.glyph}
                onClick={() => setSelectedCategory(cat.id)}
              >
                <cat.icon className="w-full h-full stroke-[0.5]" />
              </RelicItem>
            </motion.div>
          ))}
        </div>

        <footer className="mt-24 opacity-20 text-center z-10">
          <p className="text-xs uppercase tracking-[0.4em] text-surface-text">
            {t('forge_hub.description')}
          </p>
        </footer>
      </div>

      <LabListOverlay
        categories={categories.map((cat) => ({
          id: cat.id,
          title: t(`forge_hub.categories.${cat.id}.title`),
          glyph: cat.glyph,
          hex: cat.hex,
        }))}
        selected={selectedCategory}
        labs={translatedCategoryLabs}
        onSelect={setSelectedCategory}
        onClose={() => setSelectedCategory(null)}
      />
    </AnimatedPage>
  );
};

export default ForgeHubPage;
