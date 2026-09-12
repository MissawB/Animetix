import { useEffect, useState } from 'react';
import { sketchixService } from '../../../features/games/services/sketchixService';
import type { SketchixConfig } from '../components/sketchix/sketchixTypes';

/**
 * Ce que le serveur sert tant qu'on ne l'a pas entendu — ou s'il ne répond
 * pas : seul « Personnage » est calibré pour la note IA (spec §5), les deux
 * autres styles passent en gratuit. Un serveur muet ne peut donc pas ouvrir
 * la note IA sur un style non calibré, seulement la fermer de trop.
 */
export const DEFAULT_SKETCHIX_CONFIG: SketchixConfig = {
  styles: ['character', 'manga', 'poster'],
  ai_styles: ['character'],
  modes: ['ai', 'free'],
};

/**
 * `GET /game/sketchix/config/`, une fois par montage, partagé par la page
 * d'avant-partie et le salon : les deux grisent « IA » sur les mêmes styles.
 * Pas de React Query ici — la réponse ne change qu'au déploiement et un
 * cache persisté 24 h la rendrait fausse plus longtemps qu'un simple effet.
 */
export function useSketchixConfig(): SketchixConfig {
  const [config, setConfig] = useState<SketchixConfig>(DEFAULT_SKETCHIX_CONFIG);
  useEffect(() => {
    let alive = true;
    sketchixService
      .config()
      .then((c) => {
        if (alive && c && Array.isArray(c.ai_styles)) setConfig(c);
      })
      .catch(() => {
        /* défaut conservé */
      });
    return () => {
      alive = false;
    };
  }, []);
  return config;
}
