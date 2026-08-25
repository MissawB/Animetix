import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Server, StopCircle } from 'lucide-react';
import { useAuthStore } from '../../../store/authStore';
import {
  fetchServerQueue,
  serverQueueKey,
  stopServerQueue,
  type ServerQueueItem,
} from './serverDownloads';

// 5 s, pas 3 : une file de téléchargement n'avance pas au dixième de seconde,
// et chaque poll est une requête DRF comptée dans les plafonds globaux
// (`user 1000/day`). À 3 s c'était 20 req/min ; la route est désormais exemptée
// côté serveur (voir `SuwayomiDownloadsView.get_throttles`), mais le sondage
// reste du trafic réel : autant ne pas le gaspiller.
const POLL_MS = 5000;

const stateLabel: Record<ServerQueueItem['state'], string> = {
  QUEUED: 'En attente',
  DOWNLOADING: 'En cours',
  // PAS « Terminé » : sur une page intitulée « Manga Hors-ligne », à côté de la
  // grille des chapitres réellement lisibles sans réseau, « Terminé » ferait
  // croire que le chapitre est disponible dans ce navigateur. Il ne l'est pas :
  // il est sur le disque du serveur.
  FINISHED: 'Prêt sur le serveur',
  ERROR: 'Échec',
};

/** Ce que Suwayomi télécharge sur SON disque. Distinct des sections au-dessus,
 *  qui décrivent ce qui est stocké dans ce navigateur. */
export const ServerQueueSection: React.FC = () => {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const queryClient = useQueryClient();

  const { data, isError } = useQuery({
    queryKey: serverQueueKey,
    queryFn: fetchServerQueue,
    retry: false,
    // Rafraîchir tant que le téléchargeur TOURNE, et pas simplement tant que
    // la file a des éléments : `stopDownloader` laisse la file pleine (mesuré
    // en réel — enqueue puis stop renvoie toujours `queue: [...]`), donc
    // indexer sur `queue.length` continuait de sonder pour toujours une liste
    // qui ne bougerait plus jamais. `state === 'STARTED'` est le seul signal
    // qui redevient faux quand plus rien ne progresse.
    refetchInterval: (query) => {
      // L'ERREUR arrête le sondage AVANT toute autre considération. React Query
      // CONSERVE `state.data` quand un fetch échoue (son reducer `error` ne
      // touche que `error` et `status`) : sans ce garde, un `STARTED` obtenu
      // avant que Suwayomi ne tombe faisait sonder toutes les POLL_MS pour
      // toujours, chaque poll rendant 503. Et `queryClient.ts` remonte chaque
      // échec de query à Sentry — `skipToast` tait le toast, pas Sentry.
      if (query.state.status === 'error') return false;
      return query.state.data?.state === 'STARTED' ? POLL_MS : false;
    },
  });

  const stop = useMutation({
    mutationFn: stopServerQueue,
    onSuccess: (status) => queryClient.setQueryData(serverQueueKey, status),
    onError: (error) => {
      // apiClient affiche déjà un toast global (pas de `skipToast` sur cet
      // appel), mais un toast disparaît ; ce message reste dans la section
      // tant que l'échec n'a pas été résolu par une nouvelle tentative.
      console.error("Échec de l'arrêt du téléchargeur serveur :", error);
    },
  });

  const queue = data?.queue ?? [];

  // Le backend AllowAny la lecture (n'importe qui peut voir ce que Suwayomi
  // télécharge) mais exige une session pour la modifier (arrêt) — même
  // convention que « Préparer sur le serveur » dans ChapterList : le bouton
  // reste visible et compréhensible, seul son action est verrouillée.
  // La file du serveur est PARTAGÉE : Suwayomi est mono-utilisateur, donc
  // l'arrêter arrête celui de tout le monde. Le backend refuse désormais un
  // compte ordinaire (403 `owner_required`).
  const isStaff = useAuthStore((s) => Boolean(s.user?.is_staff));
  const stopDisabled = stop.isPending || !isAuthenticated || !isStaff;
  const stopTitle = !isAuthenticated
    ? 'Connecte-toi pour arrêter le téléchargement du serveur.'
    : !isStaff
      ? 'La file du serveur est partagée : seul un compte administrateur peut l’arrêter.'
      : undefined;

  return (
    <section className="mb-8 rounded-3xl border border-surface-text/5 bg-surface-text/5 p-6 backdrop-blur-xl">
      <div className="mb-4 flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="flex items-center gap-2 text-[10px] font-black uppercase tracking-wider text-surface-muted">
            <Server className="h-4 w-4" /> Sur le serveur ({queue.length})
          </p>
          {/* La distinction centrale de la conception était écrite trois fois
              en commentaire de code et zéro fois à l'écran. Sur une page
              intitulée « Manga Hors-ligne », juste à côté de la grille des
              chapitres réellement téléchargés dans ce navigateur, ne rien dire
              revenait à affirmer le contraire de ce que la fonctionnalité
              fait. */}
          <p className="mt-1.5 max-w-prose text-xs leading-relaxed text-surface-muted">
            Ces chapitres sont préparés sur le disque de Suwayomi :{' '}
            <strong className="font-bold text-amber-300/90">
              ils ne sont pas disponibles hors connexion
            </strong>
            . Ils évitent seulement de re-scraper la source au prochain téléchargement. Seule la
            file du navigateur, ci-dessus, rend les chapitres lisibles sans réseau.
          </p>
        </div>
        {data?.state === 'STARTED' && (
          <button
            type="button"
            onClick={() => stop.mutate()}
            disabled={stopDisabled}
            title={stopTitle}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-surface-text/10 px-3 py-1.5 text-[10px] font-black uppercase tracking-wider text-surface-muted transition-colors hover:border-surface-text/30 hover:text-surface-text/80 disabled:opacity-40"
          >
            <StopCircle className="h-3.5 w-3.5" /> Arrêter
          </button>
        )}
      </div>

      {stop.isError && (
        <p className="mb-3 text-xs font-semibold text-red-400">
          Impossible d'arrêter le téléchargement : réessaie.
        </p>
      )}

      {isError ? (
        <p className="text-sm text-surface-muted">
          Suwayomi est injoignable : impossible de lire sa file de téléchargement.
        </p>
      ) : queue.length === 0 ? (
        <p className="text-xs italic text-surface-muted">Rien à télécharger sur le serveur.</p>
      ) : (
        <>
          {data?.state !== 'STARTED' && (
            <p className="mb-3 text-xs text-amber-300/80">
              Le téléchargeur est arrêté : ces éléments resteront en file jusqu'à ce que tu relances
              un téléchargement depuis une fiche.
            </p>
          )}
          <ul className="space-y-2">
            {queue.map((item) => (
              <li
                key={item.chapter.id}
                className="flex items-center justify-between gap-4 rounded-xl bg-black/20 px-4 py-2.5 text-sm"
              >
                <span className="min-w-0 truncate text-surface-text/80">
                  {item.manga.title} · {item.chapter.name}
                </span>
                <span className="shrink-0 text-xs font-black uppercase tracking-wider text-surface-muted">
                  {item.state === 'DOWNLOADING'
                    ? `${Math.round(item.progress * 100)} %`
                    : item.state === 'ERROR'
                      ? `${stateLabel.ERROR} (${item.tries})`
                      : stateLabel[item.state]}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
};
