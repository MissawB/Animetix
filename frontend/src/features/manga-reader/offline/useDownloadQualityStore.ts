// frontend/src/features/manga-reader/offline/useDownloadQualityStore.ts
import { create } from 'zustand';
import { isQualityPreset, type QualityPreset } from './qualityPresets';

const STORAGE_KEY = 'offline_download_quality';

/** Le défaut est `original` : personne ne subit une perte de qualité sans
 *  l'avoir demandée. Une valeur inconnue — clé écrite par une version future,
 *  ou bricolée à la main — retombe dessus plutôt que d'atteindre le
 *  ré-encodage. */
function readStored(): QualityPreset {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return isQualityPreset(raw) ? raw : 'original';
  } catch {
    // `localStorage` jette en navigation privée sur certains navigateurs :
    // ce n'est pas une raison pour empêcher la page de se monter.
    return 'original';
  }
}

interface DownloadQualityState {
  quality: QualityPreset;
  setQuality: (quality: QualityPreset) => void;
}

export const useDownloadQualityStore = create<DownloadQualityState>((set) => ({
  quality: readStored(),
  setQuality: (quality) => {
    try {
      localStorage.setItem(STORAGE_KEY, quality);
    } catch {
      // Préférence non persistée (quota, navigation privée) : on l'applique
      // quand même pour la session en cours plutôt que d'ignorer le clic.
    }
    set({ quality });
  },
}));
