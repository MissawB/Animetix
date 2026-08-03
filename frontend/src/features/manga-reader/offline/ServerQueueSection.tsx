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

const POLL_MS = 3000;

const stateLabel: Record<ServerQueueItem['state'], string> = {
  QUEUED: 'En attente',
  DOWNLOADING: 'En cours',
  FINISHED: 'Terminé',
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
    refetchInterval: (query) => (query.state.data?.state === 'STARTED' ? POLL_MS : false),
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
  const stopDisabled = stop.isPending || !isAuthenticated;
  const stopTitle = !isAuthenticated
    ? 'Connecte-toi pour arrêter le téléchargement du serveur.'
    : undefined;

  return (
    <section className="mb-8 rounded-3xl border border-white/5 bg-white/5 p-6 backdrop-blur-xl">
      <div className="mb-4 flex items-center justify-between gap-4">
        <p className="flex items-center gap-2 text-[10px] font-black uppercase tracking-wider text-white/40">
          <Server className="h-4 w-4" /> Sur le serveur ({queue.length})
        </p>
        {data?.state === 'STARTED' && (
          <button
            type="button"
            onClick={() => stop.mutate()}
            disabled={stopDisabled}
            title={stopTitle}
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 px-3 py-1.5 text-[10px] font-black uppercase tracking-wider text-white/50 transition-colors hover:border-white/30 hover:text-white/80 disabled:opacity-40"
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
        <p className="text-sm text-white/50">
          Suwayomi est injoignable : impossible de lire sa file de téléchargement.
        </p>
      ) : queue.length === 0 ? (
        <p className="text-xs italic text-white/30">Rien à télécharger sur le serveur.</p>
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
                <span className="min-w-0 truncate text-white/80">
                  {item.manga.title} · {item.chapter.name}
                </span>
                <span className="shrink-0 text-xs font-black uppercase tracking-wider text-white/40">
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
