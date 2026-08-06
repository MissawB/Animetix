// Tout ce que les DEUX listes de chapitres (fiche œuvre et popup Tachidesk)
// doivent savoir de la file serveur : peut-on la proposer, pourquoi pas, et que
// faire du succès. La logique était dupliquée aux deux points de montage, avec
// deux divergences déjà constatées (retour utilisateur absent, invalidation
// oubliée) : la factoriser est ce qui garantit que les deux se comportent pareil.
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useToastStore } from '../../../store/toastStore';
import {
  enqueueOnServer,
  fetchServerQueue,
  isSuwayomiMediaId,
  serverQueueKey,
} from './serverDownloads';

export interface ServerEnqueue {
  /** L'action a-t-elle un sens ici ? Faux hors Suwayomi : on ne la propose pas. */
  canUse: boolean;
  disabled: boolean;
  /** Motif de l'indisponibilité. Rendu EN TEXTE VISIBLE par `ChapterSelection`,
   *  pas seulement en `title` : Chromium n'affiche aucun tooltip natif sur un
   *  contrôle désactivé. */
  title?: string;
  enqueue: (chapterNumbers: number[]) => void;
}

export const useServerEnqueue = (
  mediaId: string,
  options: { isAuthenticated: boolean; active?: boolean },
): ServerEnqueue => {
  const { isAuthenticated, active = true } = options;
  const queryClient = useQueryClient();
  const canUse = isSuwayomiMediaId(mediaId);

  // `enabled` porte DEUX conditions : `canUse` — sans lui, CHAQUE fiche manga
  // du catalogue, y compris celles qui ne viennent pas de Suwayomi, tirerait un
  // aller-retour vers `/downloads/` — et `active`, que la popup Tachidesk passe
  // à `isOpen` : elle reste montée en permanence sur la page explorer (seul
  // `Modal` conditionne le rendu DOM, pas les Hooks au-dessus). `staleTime`
  // évite de re-tirer le statut à chaque remontage dans la même minute.
  const status = useQuery({
    queryKey: serverQueueKey,
    queryFn: fetchServerQueue,
    enabled: canUse && active,
    staleTime: 60_000,
    retry: false,
  });

  // Deux causes d'indisponibilité, pas une : visiteur anonyme, et Suwayomi
  // injoignable. Sans les distinguer, l'un des deux messages serait faux.
  const disabled = !isAuthenticated || status.isError;
  const title = !isAuthenticated
    ? 'Connecte-toi pour préparer des chapitres sur le serveur.'
    : status.isError
      ? 'Suwayomi est injoignable.'
      : undefined;

  // La barre de sélection se referme immédiatement après le clic : sans retour
  // explicite, RIEN ne distingue « les 37 chapitres sont partis » de « le clic
  // n'a rien fait ». Le toast dit ce qui s'est passé ET où le vérifier ;
  // l'invalidation fait que la section de suivi montre déjà la file au moment
  // où l'utilisateur y arrive.
  const enqueue = (chapterNumbers: number[]) => {
    void enqueueOnServer(mediaId, chapterNumbers)
      .then(() => {
        useToastStore
          .getState()
          .addToast(
            `${chapterNumbers.length} chapitre(s) confiés au serveur — suivi sur la page Manga Hors-ligne.`,
            'success',
          );
        void queryClient.invalidateQueries({ queryKey: serverQueueKey });
      })
      .catch(() => {
        // `apiClient` a déjà émis le toast d'erreur (pas de `skipToast` sur cet
        // appel) : on avale ici pour ne pas laisser une promesse rejetée sans
        // gestionnaire, pas pour taire l'échec.
      });
  };

  return { canUse, disabled, title, enqueue };
};
