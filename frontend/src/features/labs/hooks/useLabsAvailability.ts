import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../../../utils/apiClient';

export type LabAvailability = Record<string, { available: boolean; reason: string | null }>;

/** Source unique, statique côté serveur : quelles capacités un moteur configuré
 *  porte. Même clé pour le hub et les pages : une requête pour tous. */
export function useLabsAvailability() {
  return useQuery<LabAvailability>({
    queryKey: ['labs-availability'],
    queryFn: () => apiClient('/api/v1/labs/availability/'),
    staleTime: 5 * 60 * 1000,
  });
}

/** Vrai seulement sur un faux explicite : drapeau absent (chargement, erreur)
 *  = la page garde son formulaire, l'API garde son 503. */
export function isLabUnavailable(data: LabAvailability | undefined, id: string): boolean {
  return data?.[id]?.available === false;
}
