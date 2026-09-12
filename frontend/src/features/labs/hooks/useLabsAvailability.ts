import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../../../utils/apiClient';

export type LabAvailability = Record<string, { available: boolean; reason: string | null }>;

/** Source unique, statique côté serveur : quelles capacités un moteur configuré
 *  porte. Même clé pour le hub et les pages : une requête pour tous. */
export function useLabsAvailability() {
  return useQuery<LabAvailability>({
    queryKey: ['labs-availability'],
    // skipToast : une panne du hub ne doit pas produire jusqu'a 4 toasts
    // (retries React Query) pour un signal que la page rend deja comme
    // "disponibilite inconnue" (M1 de la revue finale).
    queryFn: () => apiClient('/api/v1/labs/availability/', { skipToast: true }),
    staleTime: 5 * 60 * 1000,
  });
}

/** Vrai seulement sur un faux explicite : drapeau absent (chargement, erreur)
 *  = la page garde son formulaire, l'API garde son 503. */
export function isLabUnavailable(data: LabAvailability | undefined, id: string): boolean {
  return data?.[id]?.available === false;
}
